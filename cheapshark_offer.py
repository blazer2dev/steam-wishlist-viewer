from typing import NamedTuple

from prices import format_usd


class Offer(NamedTuple):
    cents: int
    store_id: str
    store_name: str
    url: str

    @property
    def price(self):
        return format_usd(self.cents)

    @property
    def rank(self):
        return self.cents, self.store_id != "1"
