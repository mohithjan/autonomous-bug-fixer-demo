from src.discounts import discounted_subtotal
from src.pricing import checkout_total


def test_stacked_credits():
    assert discounted_subtotal(10, [3, 4]) == 3


def test_negative_balance_clamped():
    assert discounted_subtotal(5, [8]) == 0


def test_zero_balance_waives_platform_fee():
    assert checkout_total(5, [5]) == 0
