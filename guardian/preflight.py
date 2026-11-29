"""Stage 1 — Pre-flight: is what we're about to ship to production what we tested in staging?

Read-only. The agent finds mismatches by itself; fixing them needs approval.
"""
import json

from .config import config
from .flagsmith_tools import flagsmith, variant_weight
from .llm import ask
from .ui import approve, explain, log

STAGE = "preflight"


def check():
    """Return (blocking issues, warnings, raw states) without changing anything."""
    staging = flagsmith.get_flag(config.staging_env)
    prod = flagsmith.get_flag(config.production_env)
    log(STAGE, "agent", "read flag state", "staging + production via `flagsmith flag get --json`")

    blocking, warnings = [], []
    s_weight, p_weight = variant_weight(staging), variant_weight(prod)

    if s_weight is None or p_weight is None:
        blocking.append(f"Variant '{config.variant}' is missing in "
                        f"{'staging' if s_weight is None else 'production'}.")
    if not staging.get("enabled"):
        blocking.append("Flag is disabled in staging, so the new variant was never tested there.")
    elif s_weight is not None and s_weight == 0:
        blocking.append(f"Staging serves '{config.variant}' to 0% of users — it was never exercised in staging.")
    if staging.get("value") != prod.get("value"):
        blocking.append(f"Control value differs: staging={staging.get('value')!r}, "
                        f"production={prod.get('value')!r}.")
    if p_weight:
        warnings.append(f"Production already serves '{config.variant}' to {p_weight:g}% of users.")
    if not prod.get("enabled"):
        warnings.append("Flag is disabled in production; it will be enabled at the first ramp step.")
    if prod.get("segment_overrides", 0) != staging.get("segment_overrides", 0):
        warnings.append(f"Segment overrides differ (staging={staging.get('segment_overrides', 0)}, "
                        f"production={prod.get('segment_overrides', 0)}); some users may bypass the ramp.")
    return blocking, warnings, {"staging": staging, "production": prod}


def run():
    blocking, warnings, states = check()
    for b in blocking:
        log(STAGE, "agent", "BLOCKING", b)
    for w in warnings:
        log(STAGE, "agent", "warning", w)

    if not blocking and not warnings:
        log(STAGE, "agent", "passed", "staging and production are consistent")
        return True

    explanation = ask(
        "Pre-flight check before a production rollout found these issues.\n"
        f"Blocking: {blocking}\nWarnings: {warnings}\n"
        f"Raw flag states: {json.dumps(states)}\n"
        "Explain to the release manager what this means for users and what to do next.",
        fallback="\n".join(blocking + warnings),
    )
    explain("Pre-flight findings", explanation, "yellow" if not blocking else "red")

    if not blocking:
        return approve(STAGE, "Only warnings found. Continue to the rollout?")

    # The one fix the agent can propose itself: actually exercise the variant in staging.
    untested = any("never" in b for b in blocking) and len(blocking) == 1
    if untested and approve(STAGE, f"Fix it: enable '{config.variant}' for 100% of staging, then re-check?"):
        flagsmith.set_enabled(config.staging_env, True)
        flagsmith.set_variant_weight(config.staging_env, 100)
        log(STAGE, "agent", "fixed staging", f"'{config.variant}' now 100% in staging")
        log(STAGE, "agent", "stopped", "test in staging, then run `guardian ship` again")
        return False

    log(STAGE, "agent", "stopped", "blocking issues must be fixed before production")
    return False
