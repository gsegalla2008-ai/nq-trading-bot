from .market import MarketData


def signals(feed: MarketData):
    raise NotImplementedError("Signals unavailable. No strategy or market feed configured.")
