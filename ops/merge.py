#!/usr/bin/env python3
"""
Smart Git Merger - Enterprise GitLab MR Automation.

Replaces manual MR merge with API-driven workflow
to enforce Fast-forward merge (linear history).

Usage:
    python ops/merge.py <MR_ID>
    python ops/merge.py 42

Workflow:
    1. Get MR info from GitLab API
    2. Check diverged_commits_count
    3. If diverged > 0 → Trigger API rebase
    4. Poll until rebase completes
    5. Merge with merge_when_pipeline_succeeds
"""

import os
import sys
import time
from typing import Optional, Dict, Any
from urllib.parse import quote

import httpx
from dotenv import load_dotenv
from rich.console import Console
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, TextColumn

# Load environment variables
load_dotenv()

console = Console()

# Configuration
GITLAB_URL = os.getenv("GITLAB_URL", "https://gitlab.com")
GITLAB_TOKEN = os.getenv("GITLAB_TOKEN", "")
PROJECT_ID = os.getenv("GITLAB_PROJECT_ID", "rag8940751/memoria-rag-backend")

# Constants
REBASE_POLL_INTERVAL = 2  # seconds
REBASE_MAX_WAIT = 120  # seconds (2 minutes)


def get_encoded_project_id() -> str:
    """URL-encode project ID for API calls."""
    return quote(PROJECT_ID, safe="")


def api_request(
    method: str,
    endpoint: str,
    json_data: Optional[Dict] = None,
    timeout: int = 30,
) -> Optional[Dict[str, Any]]:
    """
    Make authenticated GitLab API request.

    Args:
        method: HTTP method (GET, PUT, POST)
        endpoint: API endpoint (after /api/v4/)
        json_data: Optional JSON body
        timeout: Request timeout

    Returns:
        Response JSON or None on error
    """
    url = f"{GITLAB_URL}/api/v4/{endpoint}"
    headers = {"PRIVATE-TOKEN": GITLAB_TOKEN}

    try:
        with httpx.Client(timeout=timeout) as client:
            if method == "GET":
                response = client.get(url, headers=headers)
            elif method == "PUT":
                response = client.put(url, headers=headers, json=json_data or {})
            elif method == "POST":
                response = client.post(url, headers=headers, json=json_data or {})
            else:
                console.print(f"[red]❌ Unsupported method: {method}[/red]")
                return None

            if response.status_code in (200, 201):
                return response.json()
            elif response.status_code == 202:
                # Accepted (async operation)
                return {"status": "accepted", "code": 202}
            else:
                console.print(f"[red]❌ API Error {response.status_code}[/red]")
                console.print(f"[dim]{response.text}[/dim]")
                return None

    except httpx.TimeoutException:
        console.print("[red]❌ Request timeout[/red]")
        return None
    except Exception as e:
        console.print(f"[red]❌ Network error: {e}[/red]")
        return None


def get_mr_info(mr_id: int) -> Optional[Dict]:
    """
    Fetch MR details from GitLab API.

    Args:
        mr_id: Merge Request ID (!123)

    Returns:
        MR info dict or None
    """
    project = get_encoded_project_id()
    endpoint = f"projects/{project}/merge_requests/{mr_id}"
    return api_request("GET", endpoint)


def trigger_rebase(mr_id: int) -> bool:
    """
    Trigger async rebase for MR via GitLab API.

    Args:
        mr_id: Merge Request ID

    Returns:
        True if rebase triggered successfully
    """
    project = get_encoded_project_id()
    endpoint = f"projects/{project}/merge_requests/{mr_id}/rebase"
    result = api_request("PUT", endpoint)
    return result is not None


def wait_for_rebase(mr_id: int) -> bool:
    """
    Poll MR until rebase completes.

    Args:
        mr_id: Merge Request ID

    Returns:
        True if rebase completed, False if timeout/error
    """
    start_time = time.time()

    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        console=console,
    ) as progress:
        task = progress.add_task("Waiting for rebase to complete...", total=None)

        while time.time() - start_time < REBASE_MAX_WAIT:
            mr_info = get_mr_info(mr_id)

            if not mr_info:
                progress.update(task, description="[red]Failed to fetch MR status[/red]")
                return False

            rebase_in_progress = mr_info.get("rebase_in_progress", False)
            has_conflicts = mr_info.get("has_conflicts", False)

            if has_conflicts:
                progress.update(task, description="[red]Rebase has conflicts![/red]")
                return False

            if not rebase_in_progress:
                progress.update(task, description="[green]Rebase complete![/green]")
                return True

            elapsed = int(time.time() - start_time)
            progress.update(
                task, description=f"Rebasing... ({elapsed}s elapsed)"
            )

            time.sleep(REBASE_POLL_INTERVAL)

    progress.update(task, description="[red]Rebase timeout![/red]")
    return False


def merge_mr(mr_id: int, wait_for_pipeline: bool = True) -> bool:
    """
    Merge MR via GitLab API.

    Args:
        mr_id: Merge Request ID
        wait_for_pipeline: Wait for pipeline to succeed before merge

    Returns:
        True if merge successful/scheduled
    """
    project = get_encoded_project_id()
    endpoint = f"projects/{project}/merge_requests/{mr_id}/merge"

    payload = {
        "merge_when_pipeline_succeeds": wait_for_pipeline,
        "should_remove_source_branch": True,
        "squash": False,  # Keep individual commits for traceability
    }

    result = api_request("PUT", endpoint, json_data=payload)
    return result is not None


def smart_merge(mr_id: int) -> bool:
    """
    Execute smart merge workflow.

    Args:
        mr_id: Merge Request ID

    Returns:
        True if successful
    """
    console.print(
        f"\n[bold blue]🔀 SMART MERGE[/bold blue] - MR !{mr_id}\n"
    )

    # Validate token
    if not GITLAB_TOKEN:
        console.print(
            Panel(
                "[red]GITLAB_TOKEN not configured[/red]\n\n"
                "Set in .env file:\n"
                "  GITLAB_TOKEN=glpat-xxxxxxxxxxxx",
                title="❌ Configuration Error",
                border_style="red",
            )
        )
        return False

    # Step 1: Get MR info
    console.print("[dim]Step 1/4:[/dim] Fetching MR info...")

    mr_info = get_mr_info(mr_id)

    if not mr_info:
        console.print("[red]❌ Failed to fetch MR info[/red]")
        console.print(f"[dim]   Project: {PROJECT_ID}[/dim]")
        console.print(f"[dim]   MR: !{mr_id}[/dim]")
        return False

    title = mr_info.get("title", "Unknown")
    state = mr_info.get("state", "unknown")
    source = mr_info.get("source_branch", "?")
    target = mr_info.get("target_branch", "?")
    diverged = mr_info.get("diverged_commits_count", 0)
    has_conflicts = mr_info.get("has_conflicts", False)
    web_url = mr_info.get("web_url", "")

    console.print(f"   [green]✓ Title:[/green] {title}")
    console.print(f"   [green]✓ Branch:[/green] {source} → {target}")
    console.print(f"   [green]✓ State:[/green] {state}")
    console.print(f"   [green]✓ Diverged:[/green] {diverged} commits")

    # Check if already merged
    if state == "merged":
        console.print("\n[yellow]⚠️  MR is already merged[/yellow]")
        return True

    # Check if closed
    if state == "closed":
        console.print("\n[red]❌ MR is closed[/red]")
        return False

    # Check for conflicts
    if has_conflicts:
        console.print(
            Panel(
                "[red bold]MR has merge conflicts[/red bold]\n\n"
                "Resolve conflicts locally first:\n"
                f"1. git checkout {source}\n"
                f"2. git rebase origin/{target}\n"
                "3. Resolve conflicts\n"
                f"4. python ops/push.py \"fix: resolve conflicts\"",
                title="❌ Conflicts Detected",
                border_style="red",
            )
        )
        return False

    # Step 2: Check if rebase needed
    console.print("\n[dim]Step 2/4:[/dim] Checking if rebase needed...")

    if diverged > 0:
        console.print(f"   [yellow]• Branch diverged {diverged} commits, triggering rebase...[/yellow]")

        # Step 3: Trigger rebase
        console.print("\n[dim]Step 3/4:[/dim] Triggering GitLab rebase...")

        if not trigger_rebase(mr_id):
            console.print("[red]❌ Failed to trigger rebase[/red]")
            return False

        console.print("   [green]✓ Rebase triggered[/green]")

        # Poll for completion
        if not wait_for_rebase(mr_id):
            console.print(
                Panel(
                    "[red bold]Rebase failed or timed out[/red bold]\n\n"
                    "Check GitLab for conflicts:\n"
                    f"{web_url}",
                    title="❌ Rebase Failed",
                    border_style="red",
                )
            )
            return False

        console.print("   [green bold]✓ Rebase completed![/green bold]")
    else:
        console.print("   [green]✓ Branch is up-to-date[/green]")
        console.print("\n[dim]Step 3/4:[/dim] [dim]Skipped (no rebase needed)[/dim]")

    # Step 4: Merge
    console.print("\n[dim]Step 4/4:[/dim] Merging when pipeline succeeds...")

    if not merge_mr(mr_id, wait_for_pipeline=True):
        console.print("[red]❌ Failed to merge[/red]")
        return False

    console.print(
        Panel(
            f"[green bold]✅ MERGE SCHEDULED![/green bold]\n\n"
            f"MR: [bold]!{mr_id}[/bold]\n"
            f"Title: {title}\n"
            f"Branch: {source} → {target}\n\n"
            f"[yellow]Merge will complete when pipeline succeeds.[/yellow]\n"
            f"Track at: {web_url}",
            title="🎉 Success",
            border_style="green",
        )
    )

    return True


def main() -> None:
    """Main entry point."""
    if len(sys.argv) < 2:
        console.print(
            Panel(
                "[bold]Smart Merge - GitLab API Integration[/bold]\n\n"
                "[yellow]Usage:[/yellow]\n"
                "  python ops/merge.py <MR_ID>\n\n"
                "[yellow]Examples:[/yellow]\n"
                "  python ops/merge.py 42\n"
                "  python ops/merge.py 123\n\n"
                "[yellow]Environment:[/yellow]\n"
                "  GITLAB_URL    - GitLab instance URL\n"
                "  GITLAB_TOKEN  - Personal Access Token\n"
                "  GITLAB_PROJECT_ID - Project namespace/name",
                title="📖 Help",
                border_style="blue",
            )
        )
        sys.exit(1)

    try:
        mr_id = int(sys.argv[1])
    except ValueError:
        console.print("[red]❌ Invalid MR ID. Must be an integer.[/red]")
        sys.exit(1)

    success = smart_merge(mr_id)
    sys.exit(0 if success else 1)


if __name__ == "__main__":
    main()
