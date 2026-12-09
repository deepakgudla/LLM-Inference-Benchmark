import pytest
import requests

from qwen_benchmarks.benchmark.publisher import failure_reason


@pytest.mark.parametrize(
    ("error", "reason"),
    [
        (requests.Timeout(), "timeout"),
        (requests.ConnectionError(), "connection_error"),
        (requests.HTTPError(), "http_error"),
        (ValueError(), "invalid_response"),
        (RuntimeError(), "other"),
    ],
)
def test_failure_reason(error, reason):
    assert failure_reason(error) == reason
