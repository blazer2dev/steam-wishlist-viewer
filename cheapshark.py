from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from itertools import chain
import re
from threading import Lock
from time import monotonic
from urllib.parse import quote, unquote

import requests

from cheapshark_offer import Offer


API = "https://www.cheapshark.com/api/1.0"
HEADERS = {"User-Agent": "steam-wishlist-viewer/1.0 (Steam wishlist price comparison)"}
OFFER_TTL = 600
STORE_TTL = 86400
MAX_OFFERS = 5000
BATCH_SIZE = 50


def parse_offer(row, stores):
    store_id = str(row.get("storeID"))
    price = str(row.get("salePrice"))
    deal_id = row.get("dealID")
    if store_id not in stores or not re.fullmatch(r"[0-9]{1,10}(?:\.[0-9]{1,2})?", price):
        return None
    if not isinstance(deal_id, str) or not deal_id.strip():
        return None
    encoded = quote(unquote(deal_id.strip()), safe="")
    url = f"https://www.cheapshark.com/redirect?dealID={encoded}"
    return Offer(int(Decimal(price) * 100), store_id, stores[store_id], url)


class CheapShark:
    def __init__(self):
        self.lock = Lock()
        self.stores = {}
        self.stores_expire = 0
        self.offers = OrderedDict()
        self.retry_at = 0
        self.pages = ThreadPoolExecutor(max_workers=3)

    def request(self, endpoint, params=None):
        with self.lock:
            if monotonic() < self.retry_at:
                return None
        try:
            response = requests.get(f"{API}/{endpoint}", params=params, headers=HEADERS, timeout=(3, 8))
            if response.status_code == 429:
                delay = response.headers.get("Retry-After", "60")
                with self.lock:
                    self.retry_at = monotonic() + (int(delay) if delay.isdigit() else 60)
                return None
            response.raise_for_status()
            rows = response.json()
            if not isinstance(rows, list):
                return None
            return rows, int(response.headers.get("X-Total-Page-Count", 0))
        except (requests.RequestException, ValueError):
            return None

    def get_stores(self):
        with self.lock:
            if monotonic() < self.stores_expire:
                return self.stores
        result = self.request("stores")
        if result is None:
            return {}
        stores = {
            str(row["storeID"]): row["storeName"]
            for row in result[0]
            if isinstance(row, dict) and row.get("isActive") in (1, "1")
            and row.get("storeID") and isinstance(row.get("storeName"), str) and row["storeName"].strip()
        }
        if stores:
            with self.lock:
                self.stores = stores
                self.stores_expire = monotonic() + STORE_TTL
        return stores

    def fetch_batch(self, app_ids):
        requested = {str(app_id): app_id for app_id in app_ids}
        params = {"steamAppID": ",".join(requested), "pageSize": 60, "sortBy": "Price"}

        def fetch_page(number):
            return self.request("deals", dict(params, pageNumber=number))

        directory = self.pages.submit(self.get_stores)
        first = fetch_page(0)
        stores = directory.result()
        if first is None or not stores:
            return None
        pages = self.pages.map(fetch_page, range(1, first[1] + 1))
        best = {}
        for result in chain([first], pages):
            if result is None:
                return None
            for row in result[0]:
                if not isinstance(row, dict):
                    continue
                app_id = requested.get(str(row.get("steamAppID")))
                if app_id is None:
                    continue
                offer = parse_offer(row, stores)
                if offer is None:
                    continue
                current = best.get(app_id)
                if current is None or offer.rank < current.rank:
                    best[app_id] = offer
        return best

    def get_offers(self, app_ids):
        found = {}
        missing = []
        with self.lock:
            now = monotonic()
            for app_id in dict.fromkeys(app_ids):
                cached = self.offers.get(app_id)
                if cached and cached[0] > now:
                    if cached[1] is not None:
                        found[app_id] = cached[1]
                    self.offers.move_to_end(app_id)
                else:
                    missing.append(app_id)

        for start in range(0, len(missing), BATCH_SIZE):
            batch = missing[start:start + BATCH_SIZE]
            offers = self.fetch_batch(batch)
            if offers is None:
                break
            found.update(offers)
            self.cache_batch(batch, offers)
        return found

    def cache_batch(self, app_ids, offers):
        with self.lock:
            expires = monotonic() + OFFER_TTL
            for app_id in app_ids:
                self.offers[app_id] = (expires, offers.get(app_id))
                self.offers.move_to_end(app_id)
            while len(self.offers) > MAX_OFFERS:
                self.offers.popitem(last=False)
