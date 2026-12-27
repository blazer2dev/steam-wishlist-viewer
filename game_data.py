from colorama import Fore, Style

class GameData:
    def __init__(self, app_id, game_name, steam_cents, img_url):
        self.app_id = app_id
        self.game_name = game_name
        self.keyshop_price = 0
        self.steam_cents = steam_cents
        self.url = f"https://store.steampowered.com/app/{app_id}/"
        self.img_url = img_url

    @property
    def official_price(self):
        if self.steam_cents is None:
            return "Coming Soon"
        if self.steam_cents == 0:
            return "Free"
        return f"${self.steam_cents // 100}.{self.steam_cents % 100:02d}"

    def __str__(self) -> str:
        return f'{self.game_name}  {Fore.RED}|||" {Fore.YELLOW}Keyshop: {self.keyshop_price} {Fore.GREEN}Official: {self.official_price}{Style.RESET_ALL}'
