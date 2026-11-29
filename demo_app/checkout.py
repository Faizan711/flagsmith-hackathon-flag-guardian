"""A tiny 'checkout' using the one-page checkout flow."""
import os
import random

# BAD_NEW=1 makes the new checkout fail often, so you can demo an automatic rollback.
BAD_NEW = os.getenv("BAD_NEW", "0") == "1"


def new_checkout(cart):
    """New one-page checkout."""
    if random.random() < (0.12 if BAD_NEW else 0.01):
        raise RuntimeError("address validation crashed")
    return random.random() < 0.26


def checkout(flags, cart):
    return new_checkout(cart)
