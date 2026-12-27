from concurrent.futures import ThreadPoolExecutor
from itertools import chain
import os
from queue import Queue
import re

from flask import Blueprint, flash, render_template, request, stream_template
from cheapshark import CheapShark
from error_handling import WishlistError
from fetch_service import FetchService
from prices import format_usd
from dotenv import load_dotenv

bp = Blueprint('routes', __name__)
fetch_service = FetchService()
cheapshark = CheapShark()
lookups = ThreadPoolExecutor(max_workers=4)


def parse_profile(value):
    value = value.strip()
    if not value:
        raise WishlistError("Enter a Steam ID, profile name or Steam Community profile URL.")

    url = re.fullmatch(r"https?://steamcommunity\.com/(profiles|id)/([^/]+)/?", value, re.IGNORECASE)
    if url:
        kind, value = url.groups()
        kind = kind.lower()
    else:
        kind = None

    if kind != "id" and re.fullmatch(r"[0-9]{17}", value):
        return value, False
    allows_name = kind == "id" or (kind is None and not value.isdigit())
    if allows_name and re.fullmatch(r"[A-Za-z0-9_-]+", value):
        return value, True
    raise WishlistError("Enter a 17-digit Steam ID, profile name or Steam Community profile URL.")


@bp.route('/')
def index():
    return render_template('index.html')


def savings_for(games, offers):
    savings = {}
    for game in games:
        cents = game.savings_cents(offers.get(game.app_id))
        if cents is not None:
            savings[game.app_id] = cents

    total = format_usd(sum(savings.values())) if savings else None
    labels = {app_id: format_usd(cents) for app_id, cents in savings.items() if cents > 0}
    return labels, total


def stream_results(app_ids, profile):
    updates = Queue()
    offers = lookups.submit(cheapshark.get_offers, app_ids, updates.put)
    offers.add_done_callback(lambda future: updates.put(None))
    games = fetch_service.iter_games(app_ids)
    first = next(games, None)
    if first is None:
        raise WishlistError("Steam game details are unavailable. Please try again.")

    by_id = {}

    def cards():
        for game in chain([first], games):
            by_id[game.app_id] = game
            yield game

    def deals():
        for batch in iter(updates.get, None):
            changed = [by_id[app_id] for app_id in batch if app_id in by_id]
            labels, _ = savings_for(changed, batch)
            yield changed, batch, labels

    def total():
        return savings_for(by_id.values(), offers.result())[1]

    return stream_template('index.html', game_datas=cards(), offers={}, savings={},
                           profile=profile.result() if profile.done() else None,
                           pending_profile=profile, updates=deals(), final_total=total)


@bp.route('/submit', methods=['GET'])
def submit():

    load_dotenv()
    steam_api = os.getenv("STEAM_API") or os.getenv("STEAM_KEY")
    try:
        # grab profile_id from GET
        profile_id, is_vanity = parse_profile(request.args.get("id", ""))
        if is_vanity:
            profile_id = fetch_service.resolve_vanity_profile_id(profile_id, steam_api)
        profile = lookups.submit(fetch_service.fetch_steam_profile, profile_id, steam_api)
        app_ids = fetch_service.get_wishlist_app_ids(profile_id)
        if not app_ids:
            raise WishlistError("This wishlist is empty.")
        if "text/html" in request.accept_mimetypes.values() and not request.args.get("full"):
            return stream_results(app_ids, profile)
        offers = lookups.submit(cheapshark.get_offers, app_ids)
        game_datas = fetch_service.fetch_all_game_data(app_ids)
        if not game_datas:
            raise WishlistError("Steam game details are unavailable. Please try again.")
    except WishlistError as error:
        flash(str(error), "Error")
        return render_template('index.html')

    offers = offers.result()
    card_savings, total = savings_for(game_datas, offers)
    return render_template('index.html', game_datas=game_datas, profile=profile.result(),
                           offers=offers, savings=card_savings, total_savings=total)
