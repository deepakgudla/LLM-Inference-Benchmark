import pytest

from qwen_benchmarks.benchmark.stats import percentile


def test_percentile_of_empty_list_is_zero():
    assert percentile([], 50) == 0.0


def test_percentile_interpolates():
    assert percentile([3, 1, 2], 50) == 2
    assert percentile([0, 10], 95) == pytest.approx(9.5)
