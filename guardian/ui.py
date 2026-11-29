"""Terminal output, approval gates, and the decision timeline / report."""
import datetime as dt

from rich.console import Console
from rich.panel import Panel
from rich.prompt import Confirm
from rich.table import Table

from .config import config

console = Console()
timeline = []  # every decision: who made it, what, and why


def log(stage, actor, action, detail=""):
    """actor is 'agent' or 'human' — the report shows who decided what."""
    timeline.append({
        "time": dt.datetime.now().strftime("%H:%M:%S"),
        "stage": stage, "actor": actor, "action": action, "detail": detail,
    })
    colour = "cyan" if actor == "agent" else "magenta"
    console.print(f"[dim]{timeline[-1]['time']}[/] [{colour}]{actor:>5}[/] [bold]{stage}[/] · {action}"
                  + (f" [dim]— {detail}[/]" if detail else ""))


def explain(title, text, style="blue"):
    console.print(Panel(text, title=title, border_style=style))


def approve(stage, question):
    """A human approval gate. Returns True only on an explicit yes."""
    if config.auto_approve:
        log(stage, "human", f"APPROVED (auto): {question}")
        return True
    ok = Confirm.ask(f"[bold yellow]⏸  Approval needed:[/] {question}", default=False)
    log(stage, "human", ("APPROVED: " if ok else "DECLINED: ") + question)
    return ok


def write_report(path="guardian-report.md"):
    table = Table(title="Flag Guardian — decision timeline")
    for col in ("Time", "Stage", "Who", "Action", "Detail"):
        table.add_column(col)
    for e in timeline:
        table.add_row(e["time"], e["stage"], e["actor"], e["action"], e["detail"])
    console.print(table)

    agent = sum(1 for e in timeline if e["actor"] == "agent")
    human = sum(1 for e in timeline if e["actor"] == "human")
    lines = [
        f"# Flag Guardian report — `{config.flag}`", "",
        f"{agent} agent actions, {human} human decisions.", "",
        "| Time | Stage | Who | Action | Detail |", "|---|---|---|---|---|",
    ]
    lines += [f"| {e['time']} | {e['stage']} | {e['actor']} | {e['action']} | {e['detail']} |"
              for e in timeline]
    with open(path, "w") as f:
        f.write("\n".join(lines) + "\n")
    console.print(f"[green]Report saved to {path}[/]")
