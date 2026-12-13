from dataclasses import dataclass


@dataclass(frozen=True)
class Limits:
    contracts: int = 1
    entries: int = 3

    def __post_init__(self):
        for value in (self.contracts, self.entries):
            if type(value) is not int or not 1 <= value <= 2**31 - 1:
                raise ValueError("Limits must be positive 32-bit integers")

    def check(self, opened, today, quantity):
        if any(type(n) is not int or n < 0 for n in (opened, today)):
            raise ValueError("Invalid exposure counters")
        if type(quantity) is not int or quantity <= 0:
            raise ValueError("Invalid contract count")
        if opened + quantity > self.contracts or today >= self.entries:
            raise PermissionError("Simulation risk limit reached")
