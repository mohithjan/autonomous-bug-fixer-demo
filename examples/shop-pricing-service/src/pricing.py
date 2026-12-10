from .discounts import discounted_subtotal


def checkout_total(subtotal, credits):
    net = discounted_subtotal(subtotal, credits)
    return net + 1.50
