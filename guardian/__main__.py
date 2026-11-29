"""Flag Guardian — one agent that takes a feature flag from launch to cleanup.

    python -m guardian preflight     # stage 1 only (read-only)
    python -m guardian rollout       # stage 2 only
    python -m guardian cleanup       # stage 3 only
    python -m guardian ship          # all three, in order
    python -m guardian reset         # production back to 0% + clear metrics (between demo runs)
"""
import argparse

from . import cleanup, preflight, rollout
from .config import config
from .flagsmith_tools import flagsmith
from .metrics import clear
from .ui import console, log, write_report


def reset():
    """Safe direction only: no new exposure, so no approval gate."""
    flagsmith.set_variant_weight(config.production_env, 0)
    log("reset", "agent", "production set to 0%", f"'{config.variant}' no longer served")
    log("reset", "agent", "cleared metrics", f"{clear()} events deleted from {config.metrics_db}")


def main():
    parser = argparse.ArgumentParser(prog="guardian", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["preflight", "rollout", "cleanup", "ship", "reset"])
    parser.add_argument("--dry-run", action="store_true", help="cleanup: commit locally, don't push or open a PR")
    args = parser.parse_args()

    console.rule(f"[bold]Flag Guardian[/] · {config.flag} · LLM={config.llm}"
                 + (" · MOCK" if config.mock else ""))
    try:
        if args.command == "preflight":
            preflight.run()
        elif args.command == "rollout":
            rollout.run()
        elif args.command == "cleanup":
            cleanup.run(dry_run=args.dry_run)
        elif args.command == "reset":
            reset()
        else:
            preflight.run() and rollout.run() and cleanup.run(dry_run=args.dry_run)
    except KeyboardInterrupt:
        console.print("\n[yellow]Interrupted — no further changes made.[/]")
    finally:
        write_report()


if __name__ == "__main__":
    main()
