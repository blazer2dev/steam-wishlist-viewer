from concurrent.futures import ThreadPoolExecutor
from datetime import date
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
bp.add_app_template_filter(format_usd, "usd")
fetch_service = FetchService()
cheapshark = CheapShark()
lookups = ThreadPoolExecutor(max_workers=4)


@bp.context_processor
def footer_context():
    return {"current_year": date.today().year}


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
        if cents is not None and cents > 0:
            savings[game.app_id] = cents
    return savings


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
            yield changed, batch, savings_for(changed, batch)

    return stream_template('index.html', game_datas=cards(), offers={}, savings={},
                           profile=profile.result() if profile.done() else None,
                           pending_profile=profile, updates=deals())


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
    card_savings = savings_for(game_datas, offers)
    positions = {app_id: index for index, app_id in enumerate(app_ids)}
    game_datas.sort(key=lambda game: card_savings.get(game.app_id, 0), reverse=True)
    return render_template('index.html', game_datas=game_datas, profile=profile.result(),
                           offers=offers, savings=card_savings, positions=positions)
