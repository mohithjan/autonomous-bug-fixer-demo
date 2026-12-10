def discounted_subtotal(subtotal, credits):
    """Return the subtotal after applying fixed-dollar gift credits."""
    return subtotal - (credits[0] if credits else 0)
