"""A tiny 'checkout' with two code paths behind the `new-checkout` flag.

This is the file Flag Guardian's cleanup stage edits: once `new` wins,
the flag check and `old_checkout` should disappear.
"""
import os
import random

# BAD_NEW=1 makes the new checkout fail often, so you can demo an automatic rollback.
BAD_NEW = os.getenv("BAD_NEW", "0") == "1"


def old_checkout(cart):
    """Legacy multi-step checkout."""
    if random.random() < 0.01:
        raise RuntimeError("payment timeout")
    return random.random() < 0.20  # converted?


def new_checkout(cart):
    """New one-page checkout."""
    if random.random() < (0.12 if BAD_NEW else 0.01):
        raise RuntimeError("address validation crashed")
    return random.random() < 0.26


def checkout(flags, cart):
    if flags.get_feature_value("new-checkout") == "new":
        return new_checkout(cart)
    return old_checkout(cart)
