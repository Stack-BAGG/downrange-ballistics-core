import pytest

from agy_dispatch.cost import Pricing, Usage, estimate_cost

PRICE = Pricing(input_per_mtok=1.50, cached_input_per_mtok=0.075, output_per_mtok=7.50)


def test_cost_splits_cached_and_uncached_input():
    u = Usage(prompt=1_000_000, cached=400_000, output=100_000, thoughts=100_000)
    # 600k uncached * 1.50 + 400k cached * 0.075 + 200k out * 7.50
    assert estimate_cost(u, PRICE) == pytest.approx(0.9 + 0.03 + 1.5)


def test_usage_from_sdk_like_object_handles_none():
    class Meta:
        prompt_token_count = 10
        cached_content_token_count = None
        candidates_token_count = 5
        thoughts_token_count = None
        total_token_count = 15

    u = Usage.from_sdk(Meta())
    assert u == Usage(prompt=10, cached=0, output=5, thoughts=0)
    assert u.total == 15


def test_usage_from_none_is_zero():
    assert Usage.from_sdk(None) == Usage()


def test_usage_adds():
    assert Usage(1, 0, 2, 3) + Usage(1, 1, 1, 1) == Usage(2, 1, 3, 4)
