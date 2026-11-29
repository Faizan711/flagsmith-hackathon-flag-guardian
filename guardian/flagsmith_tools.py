"""The agent's hands: every Flagsmith read and write goes through here.

The real backend shells out to the Flagsmith CLI you already authenticated
(`flagsmith init` / `flagsmith login`), always with --json so the agent gets
machine-readable output. The mock backend keeps state in a local JSON file so
the whole flow can be tried without touching a real project.
"""
import json
import os
import subprocess

from .config import config


class FlagsmithError(RuntimeError):
    pass


# ---------------------------------------------------------------- real (CLI)
def _cli(*args, write=False):
    cmd = ["flagsmith", *args, "--json"]
    if write:
        # Our own approval gate already ran; don't let the CLI prompt again.
        cmd += ["--yes", "--no-input"]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise FlagsmithError(f"`{' '.join(cmd)}` failed: {proc.stderr.strip() or proc.stdout.strip()}")
    out = proc.stdout.strip()
    return json.loads(out) if out else {}


class CliBackend:
    def get_flag(self, env):
        """Flag state in one environment: enabled, value, variants + weights."""
        return _cli("flag", "get", config.flag, "-e", env)

    def set_variant_weight(self, env, pct):
        """Expose `pct`% of identities to the new variant; the rest get control."""
        return _cli("flag", "update", config.flag, "-e", env,
                    "--weight", f"{config.variant}={pct:g}", write=True)

    def set_enabled(self, env, enabled):
        return _cli("flag", "enable" if enabled else "disable", config.flag, "-e", env, write=True)


# ---------------------------------------------------------------- mock
DEFAULT_MOCK = {
    "staging": {"enabled": True, "value": "old", "weight": 100, "segment_overrides": 0},
    "production": {"enabled": True, "value": "old", "weight": 0, "segment_overrides": 0},
}


class MockBackend:
    @staticmethod
    def _name(env):
        """Accept the real env keys from .env as well as 'staging'/'production'."""
        return {config.staging_env: "staging", config.production_env: "production"}.get(env, env)

    def _load(self):
        if not os.path.exists(config.mock_state):
            self._save(DEFAULT_MOCK)
        with open(config.mock_state) as f:
            return json.load(f)

    def _save(self, state):
        with open(config.mock_state, "w") as f:
            json.dump(state, f, indent=2)

    def get_flag(self, env):
        s = self._load()[self._name(env)]
        return {
            "feature": config.flag, "type": "Multivariate", "enabled": s["enabled"],
            "value": s["value"], "segment_overrides": s["segment_overrides"],
            "identity_overrides": 0,
            "variants": [{"id": 1, "key": config.variant, "value": config.variant, "weight": s["weight"]}],
        }

    def set_variant_weight(self, env, pct):
        state = self._load()
        state[self._name(env)]["weight"] = pct
        self._save(state)
        return self.get_flag(env)

    def set_enabled(self, env, enabled):
        state = self._load()
        state[self._name(env)]["enabled"] = enabled
        self._save(state)
        return self.get_flag(env)


flagsmith = MockBackend() if config.mock else CliBackend()


def variant_weight(flag_state):
    """Current weight of our new variant in a `flag get --json` result."""
    for v in flag_state.get("variants") or []:
        if v.get("key") == config.variant or v.get("value") == config.variant:
            return float(v.get("weight") or 0)
    return None  # variant missing in this environment
