from src.discounts import discounted_subtotal
from src.pricing import checkout_total


def test_no_credits():
    assert discounted_subtotal(10, []) == 10


def test_one_credit():
    assert discounted_subtotal(10, [2]) == 8


def test_positive_balance_pays_fee():
    assert checkout_total(10, [2]) == 9.50
