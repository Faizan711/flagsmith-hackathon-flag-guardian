"""Stage 3 — Decide and clean up: write the decision memo, then open a PR that
removes the flag check and the old code path.

The agent never deletes code on its own: a human approves the decision, then
reviews the actual diff before anything is pushed. The flag itself is not
deleted from Flagsmith; archiving it is left for after the PR is merged and deployed.
"""
import datetime as dt
import subprocess

from .config import config
from .flagsmith_tools import flagsmith, variant_weight
from .llm import ask, edit_code
from .metrics import stats_since
from .ui import approve, console, explain, log

STAGE = "cleanup"


def git(*args, check=True):
    proc = subprocess.run(["git", *args], cwd=config.cleanup_repo, capture_output=True, text=True)
    if check and proc.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)}: {proc.stderr.strip()}")
    return proc.stdout.strip()


def dirty_paths():
    """Tracked files with uncommitted changes, staged or not (untracked files are ignored)."""
    return set(git("diff", "--name-only", "HEAD").splitlines())


def abandon(base, branch, reason, action="stopped"):
    """Undo our cleanup edit, go back to the base branch and drop our branch."""
    git("checkout", "--", config.cleanup_path, check=False)
    git("checkout", base)
    git("branch", "-D", branch)
    log(STAGE, "agent", action, reason)
    return False


def run(dry_run=False):
    prod = flagsmith.get_flag(config.production_env)
    weight = variant_weight(prod)
    if not prod.get("enabled") or weight != 100:
        log(STAGE, "agent", "stopped", f"'{config.variant}' is at {weight}% in production — "
                                       "cleanup only runs after a full, healthy rollout")
        return False

    stats = stats_since(0)
    memo = ask(
        f"Feature flag '{config.flag}' now serves variant '{config.variant}' to 100% of production.\n"
        f"Lifetime metrics per variant: {stats}\n"
        "Write a short decision memo: the decision (keep the new variant, remove the flag), "
        "the evidence, and any caveats.",
        fallback=f"'{config.variant}' is at 100% in production. Metrics: {stats}",
    )
    explain("Decision memo", memo, "green")
    if not approve(STAGE, f"Remove flag '{config.flag}' from the code and keep the '{config.variant}' path?"):
        log(STAGE, "agent", "stopped", "flag stays in code")
        return False

    if git("status", "--porcelain", "--", config.cleanup_path):
        log(STAGE, "agent", "stopped", f"{config.cleanup_path} has uncommitted changes")
        return False
    base = git("rev-parse", "--abbrev-ref", "HEAD")
    branch = f"guardian/remove-{config.flag}"
    taken = git("branch", "--list", branch) or (
        not dry_run and git("ls-remote", "--heads", "origin", branch, check=False))
    if taken:  # left over from an earlier run (locally or on GitHub): don't touch it
        branch += dt.datetime.now().strftime("-%Y%m%d-%H%M%S")
    dirty_before = dirty_paths()
    git("checkout", "-b", branch)
    log(STAGE, "agent", "created branch", branch)

    try:
        summary = edit_code(
            f"In {config.cleanup_path}, the feature flag '{config.flag}' is fully rolled out "
            f"and the variant '{config.variant}' won. Remove every check of this flag, keep only "
            f"the '{config.variant}' code path, delete the now-dead old path and any helpers only it used. "
            "Keep behaviour otherwise identical. Edit only that file.",
            cwd=config.cleanup_repo,
        )
    except Exception as e:  # noqa: BLE001
        return abandon(base, branch, f"code edit failed: {e}")

    # Claude was told to edit only CLEANUP_PATH; revert anything else it touched
    # (only files that were clean before, so none of your own work is lost).
    strays = sorted(dirty_paths() - dirty_before - {config.cleanup_path})
    for path in strays:
        git("checkout", "--", path)
    if strays:
        log(STAGE, "agent", "reverted stray edits", ", ".join(strays))

    diff = git("diff", "--", config.cleanup_path)
    if not diff:
        return abandon(base, branch, "no changes were made")
    explain("What Claude changed", summary, "blue")
    console.print(diff)

    if not approve(STAGE, "Open a pull request with this diff?"):
        return abandon(base, branch, "human declined the diff", action="discarded changes")

    git("commit", "-m", f"Remove fully rolled-out flag {config.flag}", "--", config.cleanup_path)
    log(STAGE, "agent", "committed", branch)
    if dry_run:
        log(STAGE, "agent", "dry run", f"commit left on {branch}; nothing pushed")
        return True

    try:
        git("push", "-u", "origin", branch)
    except RuntimeError as e:
        log(STAGE, "agent", "push failed", f"commit is on local branch {branch}: {e}")
        return False
    body = (f"Flag Guardian rolled out `{config.flag}` to 100% and a human approved removing it.\n\n"
            f"## Decision memo\n{memo}\n\n## After merge and deploy\n"
            f"Archive the flag: `flagsmith feature update {config.flag} --archive`")
    pr = subprocess.run(["gh", "pr", "create", "--title", f"Remove flag {config.flag}",
                         "--body", body, "--base", base],
                        cwd=config.cleanup_repo, capture_output=True, text=True)
    if pr.returncode != 0:
        log(STAGE, "agent", "PR failed", pr.stderr.strip())
        return False
    log(STAGE, "agent", "opened PR", pr.stdout.strip())
    return True
