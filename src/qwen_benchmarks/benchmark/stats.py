"""Pure helper calculations."""

import math


def percentile(values, p):
    if not values:
        return 0.0

    ordered = sorted(values)
    index = (len(ordered) - 1) * p / 100
    lower = math.floor(index)
    upper = math.ceil(index)

    if lower == upper:
        return ordered[lower]

    return ordered[lower] * (upper - index) + ordered[upper] * (index - lower)
