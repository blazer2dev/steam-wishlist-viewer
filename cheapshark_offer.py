from typing import NamedTuple


class Offer(NamedTuple):
    cents: int
    store_id: str
    store_name: str
    url: str

    @property
    def price(self):
        return f"${self.cents // 100}.{self.cents % 100:02d}"

    @property
    def rank(self):
        return self.cents, self.store_id != "1"
