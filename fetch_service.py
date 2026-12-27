from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
import json
import re
from threading import Lock
from time import time

import requests
from colorama import init
from connections import get
from game_data import GameData
from Profile import Profile
from error_handling import WishlistError

WISHLIST_URL = "https://api.steampowered.com/IWishlistService/GetWishlist/v1/"
PRIVATE_WISHLIST = "Wishlist unavailable. Check the Steam ID and set Game details to Public."
STORE_URL = "https://api.steampowered.com/IStoreBrowseService/GetItems/v1/"
STORE_COUNTRY = "US"
BATCH_SIZE = 50
CACHE_SECONDS = 600
PROFILE_SECONDS = 15
CACHE_LIMIT = 5000


class FetchService:

    def __init__(self):
        # init colorama
        init(autoreset=True)
        self.cache = OrderedDict()
        self.cache_lock = Lock()
        self.store_workers = ThreadPoolExecutor(max_workers=6)

    def cached(self, key):
        with self.cache_lock:
            entry = self.cache.get(key)
            if entry and entry[0] > time():
                self.cache.move_to_end(key)
                return entry[1]
            self.cache.pop(key, None)

    def remember(self, key, value, expires):
        with self.cache_lock:
            self.cache[key] = (expires, value)
            self.cache.move_to_end(key)
            if len(self.cache) > CACHE_LIMIT:
                self.cache.popitem(last=False)

    def resolve_vanity_profile_id(self, profile_id: str, steam_api) -> str:
        if not steam_api:
            raise WishlistError("Use a 17-digit Steam ID or numeric profile URL. Profile names require a Steam API key.")

        key = ("vanity", profile_id)
        if steam_id := self.cached(key):
            return steam_id
        url = "https://api.steampowered.com/ISteamUser/ResolveVanityURL/v1/"
        data = self.fetch_json(url, params={"key": steam_api, "vanityurl": profile_id})
        response = data.get("response")
        if isinstance(response, dict) and response.get("success") == 1:
            steam_id = str(response.get("steamid"))
            if re.fullmatch(r"[0-9]{17}", steam_id):
                self.remember(key, steam_id, time() + PROFILE_SECONDS)
                return steam_id
        raise WishlistError("Steam could not resolve this profile name. Check the name or use a Steam ID.")

    def get_wishlist_app_ids(self, profile_id: str):
        key = ("wishlist", profile_id)
        if app_ids := self.cached(key):
            return list(app_ids)
        data = self.fetch_json(WISHLIST_URL, params={"steamid": profile_id})
        response = data.get("response")
        items = response.get("items") if isinstance(response, dict) else None
        if not isinstance(items, list):
            raise WishlistError(PRIVATE_WISHLIST)

        ranked = []
        for item in items:
            app_id = item.get("appid") if isinstance(item, dict) else None
            if type(app_id) is int and app_id > 0:
                priority = item.get("priority")
                rank = priority if type(priority) is int else float("inf")
                ranked.append((rank, app_id))
        if items and not ranked:
            raise WishlistError("Steam returned invalid wishlist items. Please try again.")

        # Stable sorting keeps Steam's response order for ties and unranked games.
        ranked.sort(key=lambda entry: entry[0])
        app_ids = list(dict.fromkeys(app_id for _, app_id in ranked))
        if app_ids:
            self.remember(key, app_ids, time() + PROFILE_SECONDS)
        return app_ids

    def fetch_all_game_data(self, app_ids):
        return list(self.iter_games(app_ids))

    def iter_games(self, app_ids):
        games = {}
        missing = []
        for app_id in dict.fromkeys(app_ids):
            game = self.cached((STORE_COUNTRY, app_id))
            if game:
                games[app_id] = game
            else:
                missing.append(app_id)

        batches = [missing[i:i + BATCH_SIZE] for i in range(0, len(missing), BATCH_SIZE)]
        # Wait only when the next card needs a new batch.
        futures = {batch[0]: self.store_workers.submit(self.fetch_store_batch, batch) for batch in batches}
        for app_id in app_ids:
            if app_id in futures:
                games.update(futures[app_id].result())
            if app_id in games:
                yield games[app_id]

    def fetch_store_batch(self, app_ids):
        query = {
            "ids": [{"appid": app_id} for app_id in app_ids],
            "context": {"language": "english", "country_code": STORE_COUNTRY, "steam_realm": 1},
            "data_request": {"include_assets": True, "include_purchase_options": True},
        }
        try:
            data = self.fetch_json(STORE_URL, params={"input_json": json.dumps(query)}, timeout=(3, 8))
            items = data["response"]["store_items"]
        except (WishlistError, KeyError, TypeError):
            return {}
        if not isinstance(items, list):
            return {}

        games = {}
        for item in items:
            if not isinstance(item, dict):
                continue
            app_id = item.get("appid")
            if type(app_id) is not int or app_id not in app_ids:
                continue
            name = item.get("name")
            if not isinstance(name, str) or not name.strip():
                continue
            option = item.get("best_purchase_option")
            if not isinstance(option, dict):
                option = {}
            price = str(option.get("final_price_in_cents"))
            cents = int(price) if re.fullmatch(r"[0-9]{1,19}", price) else None
            if item.get("is_free") is True:
                cents = 0
            game = GameData(app_id, name, cents, self.header_url(app_id, item.get("assets")))
            games[app_id] = game
            self.cache_game(game, option)
        return games

    @staticmethod
    def header_url(app_id, assets):
        if isinstance(assets, dict):
            path = assets.get("asset_url_format")
            header = assets.get("header")
            if isinstance(path, str) and "${FILENAME}" in path and isinstance(header, str) and header:
                base = "https://shared.cloudflare.steamstatic.com/store_item_assets/"
                return base + path.replace("${FILENAME}", header).lstrip("/")
        return f"https://cdn.cloudflare.steamstatic.com/steam/apps/{app_id}/header.jpg"

    def cache_game(self, game, option):
        now = time()
        expires = now + (CACHE_SECONDS if game.steam_cents is not None else PROFILE_SECONDS)
        discounts = option.get("active_discounts")
        if isinstance(discounts, list):
            for discount in discounts:
                end = discount.get("discount_end_date") if isinstance(discount, dict) else None
                if type(end) is int and end > 0:
                    expires = min(expires, end)
        if expires <= now:
            return
        self.remember((STORE_COUNTRY, game.app_id), game, expires)

    def fetch_steam_profile(self, profile_id, steam_api) -> Profile | None:
        if not steam_api:
            return None
        key = ("profile", profile_id)
        if profile := self.cached(key):
            return profile
        url = "https://api.steampowered.com/ISteamUser/GetPlayerSummaries/v0002/"
        try:
            data = self.fetch_json(url, params={"key": steam_api, "steamids": profile_id})
            player = data["response"]["players"][0]
            name = player["personaname"]
        except (WishlistError, KeyError, IndexError, TypeError):
            return None
        if not isinstance(name, str) or not name:
            return None
        profile = Profile()
        profile.name = name
        profile.img_url = player.get("avatarfull")
        profile.url = f"https://steamcommunity.com/profiles/{profile_id}/"
        self.remember(key, profile, time() + PROFILE_SECONDS)
        return profile

    def fetch_json(self, url, params=None, timeout=10):
        try:
            url_data = get(url, params=params, timeout=timeout)
            url_data.raise_for_status()
            data = url_data.json()
        except requests.Timeout:
            raise WishlistError("Steam timed out. Please try again.") from None
        except requests.RequestException as error:
            status = error.response.status_code if error.response is not None else None
            if url == WISHLIST_URL and status in (401, 403, 404):
                raise WishlistError(PRIVATE_WISHLIST) from None
            raise WishlistError("Steam is unavailable. Please try again.") from None
        except ValueError:
            raise WishlistError("Steam returned an invalid response. Please try again.") from None
        if not isinstance(data, dict):
            raise WishlistError("Steam returned an invalid response. Please try again.")
        return data
