from concurrent.futures import ThreadPoolExecutor
import re

import requests
from colorama import init
from game_data import GameData
from Profile import Profile
from error_handling import WishlistError

WISHLIST_URL = "https://api.steampowered.com/IWishlistService/GetWishlist/v1/"
PRIVATE_WISHLIST = "Wishlist unavailable. Check the Steam ID and set Game details to Public."


class FetchService:

    def __init__(self):
        # init colorama
        init(autoreset=True)

    def resolve_vanity_profile_id(self, profile_id: str, steam_api) -> str:
        if not steam_api:
            raise WishlistError("Use a 17-digit Steam ID or numeric profile URL. Profile names require a Steam API key.")

        url = "https://api.steampowered.com/ISteamUser/ResolveVanityURL/v1/"
        data = self.fetch_json(url, params={"key": steam_api, "vanityurl": profile_id})
        response = data.get("response")
        if isinstance(response, dict) and response.get("success") == 1:
            steam_id = str(response.get("steamid"))
            if re.fullmatch(r"[0-9]{17}", steam_id):
                return steam_id
        raise WishlistError("Steam could not resolve this profile name. Check the name or use a Steam ID.")

    def get_wishlist_app_ids(self, profile_id: str):
        data = self.fetch_json(WISHLIST_URL, params={"steamid": profile_id})
        response = data.get("response")
        items = response.get("items") if isinstance(response, dict) else None
        if not isinstance(items, list):
            raise WishlistError(PRIVATE_WISHLIST)

        app_ids = []
        for item in items:
            app_id = item.get("appid") if isinstance(item, dict) else None
            if type(app_id) is int and app_id > 0:
                app_ids.append(app_id)
        if items and not app_ids:
            raise WishlistError("Steam returned invalid wishlist items. Please try again.")
        return app_ids

    def fetch_game_data(self, app_id) -> GameData | None:
        fetch_details_url = f"https://store.steampowered.com/api/appdetails?appids={app_id}"

        try:
            data = self.fetch_json(fetch_details_url)
            game = data[str(app_id)]["data"]
            name = game["name"]
        except (WishlistError, KeyError, TypeError):
            return None
        if not isinstance(name, str) or not name.strip():
            return None

        overview = game.get("price_overview")
        cents = overview.get("final") if isinstance(overview, dict) else None
        price = cents / 100 if type(cents) is int and cents >= 0 else "---" # free2play or unreleased

        url = f'https://store.steampowered.com/app/{app_id}/'
        image_url = f"https://cdn.cloudflare.steamstatic.com/steam/apps/{app_id}/header.jpg"
        gd = GameData(name, 0, price, url, image_url)

        print(gd) # console
        return gd
    
    def fetch_all_game_data(self, app_ids):
        with ThreadPoolExecutor(max_workers=10) as executor:
            results = executor.map(self.fetch_game_data, app_ids)
            return [game for game in results if game is not None]

    def fetch_steam_profile(self, profile_id, steam_api) -> Profile | None:
        if not steam_api:
            return None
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
        return profile

    def fetch_json(self, url, params=None):
        try:
            url_data = requests.get(url, params=params, timeout=10)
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
