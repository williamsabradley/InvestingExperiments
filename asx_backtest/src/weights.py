from __future__ import annotations

import random
from functools import lru_cache
from itertools import product


@lru_cache(maxsize=32)
def enumerate_weight_vectors(
    stocks_per_trial: int = 5,
    min_weight: float = 0.10,
    max_weight: float = 0.40,
    step: float = 0.05,
) -> tuple[tuple[float, ...], ...]:
    total_units = round(1.0 / step)
    min_units = round(min_weight / step)
    max_units = round(max_weight / step)

    vectors: list[tuple[float, ...]] = []
    for units in product(range(min_units, max_units + 1), repeat=stocks_per_trial):
        if sum(units) == total_units:
            vectors.append(tuple(round(unit * step, 10) for unit in units))

    if not vectors:
        raise ValueError("No allocation vectors satisfy the requested constraints")
    return tuple(vectors)


def random_allocation_weights(
    rng: random.Random | None = None,
    stocks_per_trial: int = 5,
    min_weight: float = 0.10,
    max_weight: float = 0.40,
    step: float = 0.05,
) -> tuple[float, ...]:
    rng = rng or random.Random()
    vectors = enumerate_weight_vectors(stocks_per_trial, min_weight, max_weight, step)
    return rng.choice(vectors)
