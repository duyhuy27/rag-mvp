#!/usr/bin/env python3
"""
Team Brain Setup CLI Tool.

Interactive command-line interface for bulk GitLab repository ingestion.
Provides a guided workflow for:
1. Browsing GitLab group projects
2. Selecting repositories to ingest
3. Adding context descriptions for each project
4. Triggering batch ingestion

Usage:
    python scripts/setup_brain.py
"""

import asyncio
import logging
import sys
from typing import Dict, List, Optional

import httpx
import questionary
from rich.console import Console
from rich.progress import BarColumn, Progress, SpinnerColumn, TextColumn
from rich.table import Table

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger =logging.getLogger(__name__)

# Rich console for beautiful output
console = Console()

# API Configuration
API_BASE_URL = "http://localhost:8000"


class TeamBrainCLI:
    """Interactive CLI for Team Brain setup."""

    def __init__(self, api_base_url: str = API_BASE_URL):
        """
        Initialize the CLI tool.

        Args:
            api_base_url: Base URL of the Team Brain API.
        """
        self.api_base_url = api_base_url
        self.client: Optional[httpx.AsyncClient] = None

    async def __aenter__(self):
        """Async context manager entry."""
        self.client = httpx.AsyncClient(base_url=self.api_base_url, timeout=60.0)
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Async context manager exit."""
        if self.client:
            await self.client.aclose()

    async def fetch_gitlab_projects(self, group_id: int) -> List[Dict]:
        """
        Fetch projects from GitLab group via Team Brain API.

        Args:
            group_id: GitLab group ID.

        Returns:
            List of project dictionaries.

        Raises:
            Exception: If API call fails.
        """
        console.print(f"\n[cyan]Fetching projects from GitLab group {group_id}...[/cyan]")

        try:
            response = await self.client.get(f"/api/v1/gitlab/groups/{group_id}/projects")
            response.raise_for_status()

            data = response.json()
            projects = data.get("projects", [])

            console.print(f"[green]✓[/green] Found {len(projects)} projects")
            return projects

        except httpx.HTTPStatusError as e:
            console.print(f"[red]✗[/red] HTTP error: {e.response.status_code}")
            raise
        except Exception as e:
            console.print(f"[red]✗[/red] Failed to fetch projects: {e}")
            raise

    async def trigger_ingestion(
        self,
        repo_url: str,
        default_branch: str,
        context_description: str,
        gitlab_token: str,
    ) -> Dict:
        """
        Trigger Git ingestion via Team Brain API.

        Args:
            repo_url: Repository HTTP URL.
            default_branch: Default branch name.
            context_description: Context description for metadata.
            gitlab_token: GitLab access token.

        Returns:
            API response dictionary.

        Raises:
            Exception: If API call fails.
        """
        # Prepare authenticated clone URL
        # Format: https://oauth2:TOKEN@gitlab.com/path.git
        from urllib.parse import urlparse, urlunparse

        parsed = urlparse(repo_url)
        clone_netloc = f"oauth2:{gitlab_token}@{parsed.hostname}"
        if parsed.port:
            clone_netloc += f":{parsed.port}"

        clone_url = urlunparse((
            parsed.scheme,
            clone_netloc,
            parsed.path,
            parsed.params,
            parsed.query,
            parsed.fragment,
        ))

        payload = {
            "repo_url": repo_url,
            "branch": default_branch,
            "clone_url": clone_url,
            "context_description": context_description,
        }

        try:
            response = await self.client.post("/api/v1/ingest/git", json=payload)
            response.raise_for_status()
            return response.json()

        except httpx.HTTPStatusError as e:
            console.print(f"[red]✗[/red] HTTP error: {e.response.status_code}")
            raise
        except Exception as e:
            console.print(f"[red]✗[/red] Ingestion trigger failed: {e}")
            raise

    async def run_interactive_workflow(self):
        """Run the interactive ingestion workflow."""
        console.print("\n[bold cyan]🧠 Team Brain Setup - GitLab Batch Ingestion[/bold cyan]\n")

        # Step 1: Input GitLab Group ID
        group_id_str = await questionary.text(
            "Enter GitLab Group ID:",
            validate=lambda x: x.isdigit() or "Please enter a valid numeric ID",
        ).ask_async()

        if not group_id_str:
            console.print("[yellow]Cancelled by user[/yellow]")
            return

        group_id = int(group_id_str)

        # Step 2: Fetch projects
        try:
            projects = await self.fetch_gitlab_projects(group_id)
        except Exception:
            console.print("[red]Failed to fetch projects. Exiting.[/red]")
            return

        if not projects:
            console.print("[yellow]No projects found in this group[/yellow]")
            return

        # Display projects table
        table = Table(title=f"GitLab Group {group_id} Projects")
        table.add_column("ID", style="cyan")
        table.add_column("Name", style="green")
        table.add_column("Default Branch", style="yellow")

        for proj in projects:
            table.add_row(
                str(proj.get("id", "")),
                proj.get("name", ""),
                proj.get("default_branch", "main"),
            )

        console.print(table)

        # Step 3: Multi-select projects
        project_choices = [
            f"{proj['name']} (branch: {proj.get('default_branch', 'main')})"
            for proj in projects
        ]

        selected_names = await questionary.checkbox(
            "Select projects to ingest (Space to select, Enter to confirm):",
            choices=project_choices,
        ).ask_async()

        if not selected_names:
            console.print("[yellow]No projects selected. Exiting.[/yellow]")
            return

        # Step 4: For each selected, ask for context description
        ingestion_queue = []

        for selected_idx, selected_display in enumerate(selected_names, 1):
            # Extract project name from display string
            project_name = selected_display.split(" (branch:")[0]
            project_data = next(p for p in projects if p["name"] == project_name)

            console.print(f"\n[bold]Project {selected_idx}/{len(selected_names)}:[/bold] {project_name}")

            context = await questionary.text(
                f"Context description for '{project_name}':",
                default="Mobile application codebase",
            ).ask_async()

            if context is None:
                console.print("[yellow]Skipping this project[/yellow]")
                continue

            ingestion_queue.append({
                "name": project_name,
                "repo_url": project_data.get("http_url_to_repo", ""),
                "default_branch": project_data.get("default_branch", "main"),
                "context_description": context,
            })

        if not ingestion_queue:
            console.print("[yellow]No projects in queue. Exiting.[/yellow]")
            return

        # Step 5: Ask for GitLab token
        gitlab_token = await questionary.password(
            "Enter GitLab Personal Access Token (glpat-...):",
            validate=lambda x: x.startswith("glpat") or "Token should start with 'glpat'",
        ).ask_async()

        if not gitlab_token:
            console.print("[red]GitLab token required for cloning. Exiting.[/red]")
            return

        # Step 6: Confirm and trigger
        console.print(f"\n[bold yellow]Ready to ingest {len(ingestion_queue)} projects[/bold yellow]")

        confirm = await questionary.confirm(
            f"Start ingestion for {len(ingestion_queue)} projects?",
            default=True,
        ).ask_async()

        if not confirm:
            console.print("[yellow]Cancelled by user[/yellow]")
            return

        # Step 7: Trigger ingestion with progress
        console.print("\n[bold green]Starting ingestion...[/bold green]\n")

        results = {"success": [], "failed": []}

        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            BarColumn(),
            TextColumn("[progress.percentage]{task.percentage:>3.0f}%"),
            console=console,
        ) as progress:
            task = progress.add_task(
                "[cyan]Ingesting projects...",
                total=len(ingestion_queue),
            )

            for item in ingestion_queue:
                try:
                    response = await self.trigger_ingestion(
                        repo_url=item["repo_url"],
                        default_branch=item["default_branch"],
                        context_description=item["context_description"],
                        gitlab_token=gitlab_token,
                    )

                    results["success"].append({
                        "name": item["name"],
                        "task_id": response.get("task_id"),
                    })

                    logger.info(f"✓ Triggered: {item['name']} (task_id: {response.get('task_id')})")

                except Exception as e:
                    results["failed"].append({
                        "name": item["name"],
                        "error": str(e),
                    })
                    logger.error(f"✗ Failed: {item['name']} - {e}")

                progress.advance(task)

        # Step 8: Summary report
        console.print("\n[bold cyan]═══ Ingestion Summary ═══[/bold cyan]\n")

        if results["success"]:
            console.print(f"[green]✓ Successfully triggered: {len(results['success'])} projects[/green]")
            for item in results["success"]:
                console.print(f"  • {item['name']} → Task ID: {item['task_id']}")

        if results["failed"]:
            console.print(f"\n[red]✗ Failed: {len(results['failed'])} projects[/red]")
            for item in results["failed"]:
                console.print(f"  • {item['name']} → {item['error']}")

        console.print("\n[dim]Ingestion tasks are running in the background.[/dim]")
        console.print("[dim]Check Docker logs for progress: docker-compose logs -f api[/dim]\n")


async def main():
    """Main entry point."""
    try:
        async with TeamBrainCLI() as cli:
            await cli.run_interactive_workflow()
    except KeyboardInterrupt:
        console.print("\n[yellow]Interrupted by user[/yellow]")
        sys.exit(0)
    except Exception as e:
        console.print(f"\n[red]Fatal error: {e}[/red]")
        logger.exception("Fatal error in CLI")
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main())
