from concurrent.futures import ThreadPoolExecutor
import os
import re

from flask import Blueprint, flash, render_template, request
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

@bp.route('/submit', methods=['GET'])
def submit():

    load_dotenv()
    steam_api = os.getenv("STEAM_API") or os.getenv("STEAM_KEY")
    try:
        # grab profile_id from GET
        profile_id, is_vanity = parse_profile(request.args.get("id", ""))
        if is_vanity:
            profile_id = fetch_service.resolve_vanity_profile_id(profile_id, steam_api)
        app_ids = fetch_service.get_wishlist_app_ids(profile_id)
        if not app_ids:
            raise WishlistError("This wishlist is empty.")
        offers = lookups.submit(cheapshark.get_offers, app_ids)
        profile = lookups.submit(fetch_service.fetch_steam_profile, profile_id, steam_api)
        game_datas = fetch_service.fetch_all_game_data(app_ids)
        if not game_datas:
            raise WishlistError("Steam game details are unavailable. Please try again.")
    except WishlistError as error:
        flash(str(error), "Error")
        return render_template('index.html')

    offers = offers.result()
    savings = {}
    for game in game_datas:
        cents = game.savings_cents(offers.get(game.app_id))
        if cents is not None:
            savings[game.app_id] = cents

    total = format_usd(sum(savings.values())) if savings else None
    card_savings = {app_id: format_usd(cents) for app_id, cents in savings.items() if cents > 0}
    return render_template('index.html', game_datas=game_datas, profile=profile.result(),
                           offers=offers, savings=card_savings, total_savings=total)
