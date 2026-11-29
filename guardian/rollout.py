"""Stage 2 — Guarded rollout: ramp the new variant up step by step in production.

Autonomy is asymmetric:
  * toward MORE exposure  -> the agent always asks a human first;
  * toward SAFETY (rollback) -> the agent acts on its own, then explains.
The health rule is plain code below, so an LLM can never talk its way past it.
"""
import json
import time

from .config import config
from .flagsmith_tools import flagsmith, variant_weight
from .llm import ask
from .metrics import stats_since
from .ui import approve, console, explain, log

STAGE = "rollout"
POLL_SECONDS = 5


def is_unhealthy(new, baseline_err):
    """Return a reason string if the new variant is unhealthy, else None."""
    if not new or new["samples"] < config.min_samples:
        return None
    if new["error_rate"] > config.max_error_rate:
        return (f"error rate {new['error_rate']:.1%} is above the {config.max_error_rate:.0%} limit")
    if baseline_err is not None and new["error_rate"] > baseline_err + config.error_margin:
        return (f"error rate {new['error_rate']:.1%} is more than {config.error_margin:.0%} "
                f"above control ({baseline_err:.1%})")
    return None


def watch(step_pct, baseline_err):
    """Watch one step. Returns (status, stats, reason, new baseline).

    status is 'healthy', 'unhealthy' (-> agent rolls back alone) or
    'inconclusive' (not enough data -> agent holds and hands back to a human).
    """
    started = time.time()
    with console.status(f"Watching {step_pct:g}% for {config.step_wait_seconds}s …"):
        while time.time() - started < config.step_wait_seconds:
            time.sleep(POLL_SECONDS)
            stats = stats_since(started)
            control = stats.get("control")
            if control and control["samples"] >= config.min_samples:
                baseline_err = control["error_rate"]
            reason = is_unhealthy(stats.get("new"), baseline_err)
            if reason:  # bail out early, don't wait for the window to end
                return "unhealthy", stats, reason, baseline_err
    stats = stats_since(started)
    new = stats.get("new")
    if not new or new["samples"] < config.min_samples:
        return "inconclusive", stats, (f"only {new['samples'] if new else 0} samples for "
                                       f"'{config.variant}' (need {config.min_samples}) — "
                                       "is the simulator running?"), baseline_err
    return "healthy", stats, None, baseline_err


def fmt(stats):
    return ", ".join(f"{v}: {s['samples']} users, {s['error_rate']:.1%} errors, "
                     f"{s['conversion_rate']:.1%} converted" for v, s in sorted(stats.items())) or "no data"


def rollback(reason, stats, step_pct):
    flagsmith.set_variant_weight(config.production_env, 0)
    log(STAGE, "agent", "ROLLED BACK to 0%", reason)
    explanation = ask(
        f"You just rolled back feature flag '{config.flag}' (variant '{config.variant}') "
        f"in production from {step_pct:g}% to 0%.\nReason: {reason}\nMetrics: {json.dumps(stats)}\n"
        "Write a short incident note: what happened, user impact, and what the team should check.",
        fallback=f"Rolled back from {step_pct:g}%: {reason}",
    )
    explain("Why I rolled back", explanation, "red")


def run():
    prod = flagsmith.get_flag(config.production_env)
    current = variant_weight(prod) or 0
    baseline_err = None
    log(STAGE, "agent", "starting", f"production currently at {current:g}%; plan {config.ramp_steps}")

    for step in config.ramp_steps:
        if step <= current:
            continue
        if not approve(STAGE, f"Raise '{config.variant}' in production from {current:g}% to {step:g}%?"):
            log(STAGE, "agent", "paused", f"holding at {current:g}% until a human says go")
            return False
        if not prod.get("enabled"):
            flagsmith.set_enabled(config.production_env, True)
            prod["enabled"] = True
            log(STAGE, "agent", "enabled flag", "production")
        flagsmith.set_variant_weight(config.production_env, step)
        log(STAGE, "agent", f"set weight {step:g}%", "`flagsmith flag update --weight`")

        status, stats, reason, baseline_err = watch(step, baseline_err)
        log(STAGE, "agent", "measured", fmt(stats))
        if status == "unhealthy":
            rollback(reason, stats, step)
            return False
        if status == "inconclusive":
            log(STAGE, "agent", f"holding at {step:g}%", reason)
            return False
        current = step

    log(STAGE, "agent", "complete", f"'{config.variant}' serving 100% of production and healthy")
    return True
