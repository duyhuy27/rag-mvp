#!/usr/bin/env python3
"""
Demo script to show Phase 3.5 dashboard capabilities.
Simulates the dashboard output without interactive input.
"""

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from app.core.activity_logger import ActivityLogger
from app.core.state_manager import StateManager
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

console = Console()


def display_banner():
    """Display welcome banner."""
    banner = """
╔══════════════════════════════════════════════════════════════╗
║          🧠 TEAM BRAIN COMMAND CENTER v3.5                    ║
╚══════════════════════════════════════════════════════════════╝
    """
    console.print(banner, style="bold cyan")


def render_status_table():
    """Render repository status table with real data."""
    state_manager = StateManager()
    all_states = state_manager.get_all_states()

    table = Table(title="📊 Repository Status (DEMO - simulated remote check)")
    table.add_column("Project", style="cyan", no_wrap=True)
    table.add_column("Branch", style="yellow")
    table.add_column("Status", justify="center")
    table.add_column("Last Synced", style="dim")

    for repo_key, state in all_states.items():
        repo_name = state.repo_url.split("/")[-1].replace(".git", "")
        branch = state.branch
        last_synced = state.last_updated_at.strftime("%Y-%m-%d %H:%M")

        # Simulate status (in real dashboard, this uses git ls-remote)
        if "dev_phase" in branch:
            status = "✅ SYNCED"
        else:
            status = "✅ SYNCED"

        table.add_row(repo_name, branch, status, last_synced)

    console.print(table)


def render_history_panel():
    """Render recent activity panel."""
    activity_logger = ActivityLogger()
    recent_logs = activity_logger.get_recent_logs(count=5)

    if not recent_logs:
        content = "[dim]No activity logged yet.[/dim]"
    else:
        lines = []
        for log in recent_logs:
            timestamp = log.timestamp.strftime("%H:%M")
            action = log.action.value
            repo = log.repo_name
            branch = log.branch
            status = log.status.value
            duration_s = log.duration_ms / 1000.0

            line = f"• [{timestamp}] {action} {repo}/{branch} → {status} ({duration_s:.1f}s)"
            lines.append(line)

        content = "\n".join(lines)

    panel = Panel(
        content,
        title="📜 Recent Activity (Last 5 Actions)",
        border_style="dim",
    )
    console.print(panel)


def main():
    """Demo the dashboard UI."""
    display_banner()
    console.print()
    render_status_table()
    console.print()
    render_history_panel()
    console.print()

    console.print("[bold green]Dashboard Demo Complete![/bold green]")
    console.print()
    console.print("✨ [bold]Phase 3.5 Features Demonstrated:[/bold]")
    console.print("  ✓ Live repository status table")
    console.print("  ✓ Activity history panel (audit trail)")
    console.print("  ✓ Rich UI with colors and formatting")
    console.print()
    console.print("🚀 [bold]To use the full interactive dashboard:[/bold]")
    console.print("   ./brain.sh")
    console.print()


if __name__ == "__main__":
    main()
