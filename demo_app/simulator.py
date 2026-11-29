"""Simulated production traffic. Each fake user is evaluated by the Flagsmith SDK
(so they're bucketed into variants by Flagsmith itself), runs a checkout, and
the outcome goes into metrics.db for Flag Guardian to read.

    FLAGSMITH_SERVER_KEY=ser.xxx python demo_app/simulator.py           # healthy new checkout
    FLAGSMITH_SERVER_KEY=ser.xxx BAD_NEW=1 python demo_app/simulator.py # broken new checkout

Get a server-side key with:  flagsmith environment key create <production-client-key>
"""
import hashlib
import os
import random
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from demo_app.checkout import checkout  # noqa: E402
from guardian.config import config  # noqa: E402
from guardian.flagsmith_tools import MockBackend  # noqa: E402
from guardian.metrics import connect, record  # noqa: E402

USERS_PER_SECOND = int(os.getenv("USERS_PER_SECOND", "50"))


class MockFlags:
    """Stand-in for the SDK in MOCK=1 mode: same deterministic % bucketing idea."""

    def __init__(self, user, prod):
        bucket = int(hashlib.md5(f"{config.flag}:{user}".encode()).hexdigest(), 16) % 100
        self.value = config.variant if prod["enabled"] and bucket < prod["weight"] else prod["value"]

    def get_feature_value(self, _name):
        return self.value


def flags_for(user, client, mock_prod):
    if client is None:
        return MockFlags(user, mock_prod)
    return client.get_identity_flags(identifier=user)


def main():
    client = None
    if not config.mock:
        from flagsmith import Flagsmith

        key = os.environ.get("FLAGSMITH_SERVER_KEY")
        if not key:
            sys.exit("Set FLAGSMITH_SERVER_KEY (a server-side 'ser.' key for production).")
        # Local evaluation: flags are evaluated in-process from an environment
        # document refreshed every 5s, so weight changes show up quickly.
        client = Flagsmith(environment_key=key, enable_local_evaluation=True,
                           environment_refresh_interval_seconds=5)

    conn = connect()
    print(f"Simulating {USERS_PER_SECOND} users/s · BAD_NEW={os.getenv('BAD_NEW', '0')} · Ctrl-C to stop")
    while True:
        tick = time.time()
        counts = {"new": 0, "control": 0}
        # Mock mode: re-read the fake Flagsmith once per second (creates it if missing).
        mock_prod = MockBackend()._load()["production"] if client is None else None
        for _ in range(USERS_PER_SECOND):
            user = f"user-{random.randint(1, 50_000)}"
            flags = flags_for(user, client, mock_prod)
            variant = "new" if flags.get_feature_value(config.flag) == config.variant else "control"
            counts[variant] += 1
            try:
                outcome = "converted" if checkout(flags, cart={}) else "viewed"
            except RuntimeError:
                outcome = "error"
            record(conn, user, variant, outcome)
        conn.commit()
        print(f"\r  new={counts['new']:>3}  control={counts['control']:>3}", end="", flush=True)
        time.sleep(max(0, 1 - (time.time() - tick)))


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print()
