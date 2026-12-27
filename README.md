# steam-wishlist-viewer

See which games on your Steam wishlist cost less elsewhere. We compare Steam prices with offers from [CheapShark](https://www.cheapshark.com/) and show the best deals.

![Steam wishlist sorted by highest savings, with Steam prices and CheapShark offers](static/1.png)

## Run locally

You'll need Python 3.10 or newer. Clone the repo first.

```bash
git clone https://github.com/blazer2dev/steam-wishlist-viewer.git
cd steam-wishlist-viewer
python -m pip install -r requirements.txt
python __init__.py
```

Open [http://127.0.0.1:5000](http://127.0.0.1:5000) in your browser.

### Steam API key

A numeric Steam ID or a URL like `https://steamcommunity.com/profiles/00000000000000000/` works without a key. CheapShark lookups work out of the box too.

To use a custom profile name or a URL like `https://steamcommunity.com/id/yourname/`, add a [Steam Web API key](https://steamcommunity.com/dev/apikey) to a `.env` file in the project root. The key also lets the app show the player's name and avatar.

```dotenv
STEAM_API=your_key_here
```
