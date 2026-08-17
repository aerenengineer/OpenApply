"""Rich-based terminal dashboard."""
from __future__ import annotations

import sqlite3
from datetime import date

from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

SPONSORSHIP_ORDER = ["CONFIRMED", "LIKELY", "UNKNOWN", "UNLIKELY", "NO"]
SPONSORSHIP_COLORS = {
    "CONFIRMED": "green", "LIKELY": "cyan", "UNKNOWN": "yellow",
    "UNLIKELY": "orange3", "NO": "red",
}


def _count(conn: sqlite3.Connection, where: str = "1=1", params: tuple = ()) -> int:
    row = conn.execute(f"SELECT COUNT(*) AS c FROM jobs WHERE {where}", params).fetchone()
    return row["c"] if row else 0


def compute_stats(conn: sqlite3.Connection) -> dict:
    today = date.today().isoformat()
    stats = {
        "discovered_today": _count(conn, "date(date_found) = ?", (today,)),
        "new": _count(conn, "status = 'NEW'"),
        "rejected": _count(conn, "status = 'ARCHIVED'"),
        "shortlisted": _count(conn, "status = 'SHORTLISTED'"),
        "ready_to_apply": _count(conn, "status = 'READY_TO_APPLY'"),
        "applied": _count(conn, "status = 'APPLIED'"),
        "total": _count(conn),
    }
    avg_row = conn.execute("SELECT AVG(match_score) AS avg_score FROM jobs WHERE match_score IS NOT NULL").fetchone()
    stats["average_match"] = round(avg_row["avg_score"]) if avg_row and avg_row["avg_score"] is not None else None

    stats["sponsorship"] = {}
    for status in SPONSORSHIP_ORDER:
        stats["sponsorship"][status] = _count(conn, "sponsorship_status = ?", (status,))

    stats["top_jobs"] = conn.execute(
        """SELECT * FROM jobs WHERE match_score IS NOT NULL
           AND status NOT IN ('ARCHIVED', 'REJECTED')
           ORDER BY match_score DESC, date_found DESC LIMIT 10"""
    ).fetchall()

    return stats


def render_dashboard(conn: sqlite3.Connection, console: Console | None = None) -> None:
    console = console or Console()
    stats = compute_stats(conn)

    header = Text("OPENAPPLY", style="bold white on blue", justify="center")
    console.print(Panel(header, expand=True))

    summary = Table.grid(padding=(0, 3))
    summary.add_column(justify="left")
    summary.add_column(justify="left")
    summary.add_row(f"[bold]Jobs discovered today:[/bold] {stats['discovered_today']}",
                     f"[bold]Total in database:[/bold] {stats['total']}")
    summary.add_row(f"[bold]New:[/bold] {stats['new']}",
                     f"[bold]Rejected automatically:[/bold] {stats['rejected']}")
    summary.add_row(f"[bold]Shortlisted:[/bold] {stats['shortlisted']}",
                     f"[bold]Ready to apply:[/bold] {stats['ready_to_apply']}")
    summary.add_row(f"[bold]Applied:[/bold] {stats['applied']}",
                     f"[bold]Average match:[/bold] {stats['average_match']}%" if stats["average_match"] is not None else "[bold]Average match:[/bold] n/a")
    console.print(summary)
    console.print()

    spons_table = Table(title="Sponsorship", show_header=True, header_style="bold")
    spons_table.add_column("Status")
    spons_table.add_column("Count", justify="right")
    for status in SPONSORSHIP_ORDER:
        color = SPONSORSHIP_COLORS.get(status, "white")
        spons_table.add_row(f"[{color}]{status}[/{color}]", str(stats["sponsorship"][status]))
    console.print(spons_table)
    console.print()

    if stats["top_jobs"]:
        top_table = Table(title="Top Jobs", show_header=True, header_style="bold")
        top_table.add_column("#", width=3)
        top_table.add_column("Title")
        top_table.add_column("Company")
        top_table.add_column("Location")
        top_table.add_column("Match", justify="right")
        top_table.add_column("Sponsorship")
        top_table.add_column("Status")
        for i, job in enumerate(stats["top_jobs"], start=1):
            color = SPONSORSHIP_COLORS.get(job["sponsorship_status"], "white")
            top_table.add_row(
                str(i), job["title"], job["company"], job["location"] or "-",
                f"{job['match_score']}%" if job["match_score"] is not None else "-",
                f"[{color}]{job['sponsorship_status']}[/{color}]",
                job["status"],
            )
        console.print(top_table)
    else:
        console.print("[dim]No scored jobs yet. Run 'python main.py discover' then 'python main.py analyze'.[/dim]")
