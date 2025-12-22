#!/usr/bin/env python3
"""
Team Brain Command Center (Phase 3.5).

Interactive CLI Dashboard for GitLab repository management and monitoring.
Features:
- Real-time repository status monitoring (via git ls-remote)
- Activity audit trail display
- Interactive batch ingestion workflow
- Environment validation and onboarding

Usage:
    python scripts/setup_brain.py
"""

import asyncio
import logging
import sys
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

import httpx
import questionary
from rich.console import Console
from rich.live import Live
from rich.panel import Panel
from rich.progress import BarColumn, Progress, SpinnerColumn, TextColumn
from rich.table import Table
from rich.tree import Tree

# Add project root to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent))

from app.core.activity_logger import ActivityLogger
from app.core.state_manager import StateManager
from app.schemas.repo_status import (
    RepoInfo,
    RepoStatus,
    RepoStatusResult,
    UpdateDetails,
)
from scripts.lib.env_checker import check_env_file, interactive_setup, load_env
from scripts.lib.gitlab_client import GitLabClient
from scripts.lib.remote_sensor import check_remote_commit, extract_repo_name
from scripts.lib.update_analyzer import UpdateAnalyzer, UpdateAnalysisResult

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)

# Rich console for beautiful output
console = Console()

# API Configuration
API_BASE_URL = "http://localhost:8000"


class TeamBrainDashboard:
    """Interactive CLI Dashboard for Team Brain management."""

    def __init__(self, api_base_url: str = API_BASE_URL):
        """
        Initialize the dashboard.

        Args:
            api_base_url: Base URL of the Team Brain API.
        """
        self.api_base_url = api_base_url
        self.client: Optional[httpx.AsyncClient] = None
        self.state_manager = StateManager()
        self.activity_logger = ActivityLogger()
        self.gitlab_client = GitLabClient()  # For fetching MR details

    async def __aenter__(self):
        """Async context manager entry."""
        self.client = httpx.AsyncClient(base_url=self.api_base_url, timeout=60.0)
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Async context manager exit."""
        if self.client:
            await self.client.aclose()

    def display_banner(self):
        """Display welcome banner."""
        banner = """
╔══════════════════════════════════════════════════════════════╗
║          🧠 TEAM BRAIN COMMAND CENTER v3.5                    ║
╚══════════════════════════════════════════════════════════════╝
        """
        console.print(banner, style="bold green")  # Changed from cyan to green

    async def check_remote_updates(
        self, repos: List[Dict[str, str]]
    ) -> List[RepoStatusResult]:
        """
        Check remote status for all repos concurrently.

        Args:
            repos: List of repo dicts with url, branch, name.

        Returns:
            List of RepoStatusResult with detected status.
        """
        console.print("\n[cyan]Scanning remote repositories...[/cyan]")

        results = []

        for repo in repos:
            repo_url = repo["url"]
            branch = repo["branch"]
            repo_name = repo["name"]

            # Get remote commit hash
            remote_commit = await check_remote_commit(repo_url, branch, timeout=5)

            # Get local state
            local_state = self.state_manager.get_state(repo_url, branch)
            local_commit = local_state.last_commit_hash if local_state else None

            # Determine status
            if remote_commit is None:
                status = RepoStatus.ERROR
                error_msg = "Failed to fetch remote commit"
            elif local_commit is None:
                status = RepoStatus.NEW
                error_msg = None
            elif remote_commit != local_commit:
                status = RepoStatus.UPDATE
                error_msg = None
            else:
                status = RepoStatus.SYNCED
                error_msg = None

            results.append(
                RepoStatusResult(
                    repo_info=RepoInfo(
                        repo_url=repo_url,
                        branch=branch,
                        repo_name=repo_name,
                    ),
                    status=status,
                    remote_commit=remote_commit,
                    local_commit=local_commit,
                    error_message=error_msg,
                )
            )

        return results

    def render_status_table(self, statuses: List[RepoStatusResult]) -> Table:
        """
        Render repository status table.

        Args:
            statuses: List of repo status results.

        Returns:
            Rich Table object.
        """
        table = Table(title="📊 Repository Status")
        table.add_column("Project", style="cyan", no_wrap=True)
        table.add_column("Branch", style="yellow")
        table.add_column("Status", justify="center")
        table.add_column("Last Synced", style="dim")

        for result in statuses:
            repo_name = result.repo_info.repo_name
            branch = result.repo_info.branch
            status = result.status.value

            # Format last synced time
            local_state = self.state_manager.get_state(
                result.repo_info.repo_url,
                result.repo_info.branch,
            )

            if local_state and local_state.last_updated_at:
                # Convert UTC to local timezone (Vietnam UTC+7)
                from datetime import timezone, timedelta
                vietnam_tz = timezone(timedelta(hours=7))
                local_time = local_state.last_updated_at.replace(tzinfo=timezone.utc).astimezone(vietnam_tz)
                last_synced = local_time.strftime("%Y-%m-%d %H:%M")
            else:
                last_synced = "Never"

            table.add_row(repo_name, branch, status, last_synced)

        return table

    def render_history_panel(self) -> Panel:
        """
        Render recent activity panel.

        Returns:
            Rich Panel with recent logs.
        """
        recent_logs = self.activity_logger.get_recent_logs(count=5)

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

        return Panel(
            content,
            title="📜 Recent Activity (Last 5 Actions)",
            border_style="dim",
        )

    async def fetch_update_details(
        self, repo_result: RepoStatusResult
    ) -> Optional[UpdateDetails]:
        """
        Fetch detailed update information from GitLab API.

        Args:
            repo_result: Repository status result with UPDATE status

        Returns:
            UpdateDetails with commits, files, MR info or None if error
        """
        if repo_result.status != RepoStatus.UPDATE:
            return None

        if not repo_result.local_commit or not repo_result.remote_commit:
            return None

        try:
            details_dict = await self.gitlab_client.get_update_details(
                repo_url=repo_result.repo_info.repo_url,
                local_commit=repo_result.local_commit,
                remote_commit=repo_result.remote_commit,
            )

            return UpdateDetails(**details_dict)

        except Exception as e:
            logger.warning(f"Failed to fetch update details: {e}")
            return None

    def render_pending_changes_panel(
        self, repo_result: RepoStatusResult, details: Optional[UpdateDetails]
    ) -> Panel:
        """
        Render pending changes panel with MR and commit details.

        Args:
            repo_result: Repository status result
            details: Update details from GitLab API

        Returns:
            Rich Panel with pending changes information
        """
        repo_name = repo_result.repo_info.repo_name
        branch = repo_result.repo_info.branch

        if not details or not details.commits:
            content = f"[yellow]⚠️  No detailed information available[/yellow]\n"
            content += f"Local:  {repo_result.local_commit[:12] if repo_result.local_commit else 'N/A'}\n"
            content += f"Remote: {repo_result.remote_commit[:12] if repo_result.remote_commit else 'N/A'}"
            
            return Panel(
                content,
                title=f"📋 Pending Changes: {repo_name}/{branch}",
                border_style="yellow",
            )

        # Build content
        lines = []

        # Header
        lines.append(f"[bold cyan]🔄 Update Detected: {branch} branch[/bold cyan]")
        lines.append(
            f"    Local:  {repo_result.local_commit[:12]} → Remote: {repo_result.remote_commit[:12]}\n"
        )

        # Stats
        stats = details.stats
        lines.append(f"[bold]📊 Changes Summary:[/bold]")
        lines.append(f"    • {len(details.commits)} commit(s)")
        lines.append(
            f"    • {stats.get('total_files', 0)} file(s) changed "
            f"(+{stats.get('insertions', 0)}, -{stats.get('deletions', 0)})\n"
        )

        # Commits
        lines.append(f"[bold]📝 Commits:[/bold]")
        for idx, commit in enumerate(details.commits[:5], 1):  # Show max 5
            lines.append(f"    {idx}. {commit.sha} - {commit.message}")
            lines.append(f"       Author: {commit.author}")

        if len(details.commits) > 5:
            remaining = len(details.commits) - 5
            lines.append(f"    ... and {remaining} more commit(s)\n")
        else:
            lines.append("")

        # Files
        if details.files:
            lines.append(f"[bold]📁 Changed Files:[/bold]")
            for file in details.files[:10]:  # Show max 10
                status_badge = {
                    "NEW": "[green]NEW[/green]",
                    "MODIFIED": "[yellow]MOD[/yellow]",
                    "DELETED": "[red]DEL[/red]",
                    "RENAMED": "[blue]REN[/blue]",
                }.get(file.status, file.status)
                
                lines.append(f"    • {status_badge} {file.path}")

            if len(details.files) > 10:
                remaining = len(details.files) - 10
                lines.append(f"    ... and {remaining} more file(s)\n")
            else:
                lines.append("")

        # MR Info
        if details.mr_info:
            mr = details.mr_info
            lines.append(f"[bold]🔗 Related MR:[/bold]")
            lines.append(f"    !{mr.iid} - {mr.title}")
            lines.append(f"    Author: @{mr.author} | Status: {mr.state}")
            lines.append(f"    URL: {mr.web_url}")

        content = "\n".join(lines)

        return Panel(
            content,
            title=f"📋 Pending Changes: {repo_name}/{branch}",
            border_style="cyan",
            padding=(1, 2),
        )

    def render_knowledge_tree(
        self,
        analysis: UpdateAnalysisResult,
        repo_name: str,
        branch: str,
    ) -> Tree:
        """
        Render Rich Tree visualization of pending changes (Phase 3.5.1).
        
        Displays MR-centric view with file grouping and shared file highlighting.
        
        Example output:
            📦 PENDING INGESTION: my-project/develop
            ├── 📂 MR !1: Feature Login (Author: dev1)
            │   ├── 📄 lib/login.dart
            │   └── 📄 lib/auth.dart (⚠️ Shared)
            └── 📂 MR !2: Fix Bug (Author: dev2)
                └── 📄 lib/auth.dart (⚠️ Shared)
        
        Args:
            analysis: UpdateAnalysisResult from UpdateAnalyzer.
            repo_name: Repository name.
            branch: Branch name.
            
        Returns:
            Rich Tree object for console.print().
        """
        # Root node
        tree = Tree(
            f"[bold green]📦 PENDING INGESTION: {repo_name}/{branch}[/bold green]\n"
            f"[dim]({analysis.total_commits} commits, {analysis.total_files} files)[/dim]"
        )
        
        # Group by MR
        for mr_iid in sorted(analysis.mr_map.keys()):
            mr = analysis.mr_map[mr_iid]
            
            # MR branch
            mr_branch = tree.add(
                f"[bold cyan]📂 MR !{mr.iid}: {mr.title}[/bold cyan]\n"
                f"[dim](Author: @{mr.author}, {len(mr.files)} files)[/dim]"
            )
            
            # Files under this MR
            for file_path in sorted(mr.files):
                is_shared = file_path in analysis.shared_files
                
                if is_shared:
                    mr_branch.add(
                        f"📄 {file_path} [yellow](⚠️ Shared Context)[/yellow]"
                    )
                else:
                    mr_branch.add(f"📄 {file_path}")
        
        # Orphan commits (direct push)
        if analysis.orphan_commits:
            orphan_branch = tree.add(
                f"[dim]📂 Direct Push: {len(analysis.orphan_commits)} commit(s)[/dim]"
            )
            
            # Collect unique files from orphan commits
            orphan_files: set = set()
            for commit in analysis.orphan_commits:
                orphan_files.update(commit.files)
            
            for file_path in sorted(orphan_files):
                orphan_branch.add(f"📄 {file_path}")
        
        # Summary panel for shared files
        if analysis.shared_files:
            shared_branch = tree.add(
                f"[bold yellow]⚠️ SHARED FILES ({len(analysis.shared_files)})[/bold yellow]\n"
                f"[dim]Files modified by multiple MRs:[/dim]"
            )
            
            for file_path in sorted(analysis.shared_files):
                contexts = analysis.file_context_map.get(file_path, [])
                context_str = " | ".join(contexts)
                shared_branch.add(
                    f"📄 {file_path}\n"
                    f"[dim]   Context: {context_str}[/dim]"
                )
        
        return tree


    async def trigger_ingestion(
        self,
        repo_url: str,
        default_branch: str,
        context_description: str,
        gitlab_token: str,
        file_context_map: Optional[Dict[str, List[str]]] = None,
    ) -> Dict:
        """
        Trigger Git ingestion via Team Brain API.

        Args:
            repo_url: Repository HTTP URL.
            default_branch: Default branch name.
            context_description: Context description for metadata (fallback).
            gitlab_token: GitLab access token.
            file_context_map: Optional per-file context mapping (Phase 3.5.1).

        Returns:
            API response dictionary.
        """
        # Prepare authenticated clone URL
        from urllib.parse import urlparse, urlunparse

        parsed = urlparse(repo_url)
        clone_netloc = f"oauth2:{gitlab_token}@{parsed.hostname}"
        if parsed.port:
            clone_netloc += f":{parsed.port}"

        clone_url = urlunparse(
            (
                parsed.scheme,
                clone_netloc,
                parsed.path,
                parsed.params,
                parsed.query,
                parsed.fragment,
            )
        )

        payload = {
            "repo_url": repo_url,
            "branch": default_branch,
            "clone_url": clone_url,
            "context_description": context_description,
        }
        
        # Phase 3.5.1: Add per-file context map if available
        if file_context_map:
            # Convert List[str] to joined string for API
            payload["file_context_map"] = {
                path: " | ".join(contexts)
                for path, contexts in file_context_map.items()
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

    async def run(self):
        """Run the interactive dashboard workflow."""
        self.display_banner()

        # Step 0: Check environment
        if not check_env_file():
            console.print("[yellow]⚠️  Environment file (.env) not found.[/yellow]\n")
            setup_ok = await interactive_setup()
            if not setup_ok:
                return
            console.print("[yellow]Please run the dashboard again after setup.[/yellow]")
            return

        # Load environment
        if not load_env():
            console.print("[red]Failed to load environment variables.[/red]")
            return

        # Step 1: Load all repo states
        all_states = self.state_manager.get_all_states()

        if not all_states:
            console.print("\n[yellow]No repositories ingested yet.[/yellow]")
            console.print("[dim]Use the GitLab Group ingestion workflow first:[/dim]")
            console.print("[dim]  curl -X POST http://localhost:8000/api/v1/ingest/git ...[/dim]\n")
            return

        # Extract repo info from states
        repos = []
        for repo_key, state in all_states.items():
            repos.append({
                "url": state.repo_url,
                "branch": state.branch,
                "name": extract_repo_name(state.repo_url),
            })

        # Step 2: Check remote updates
        statuses = await self.check_remote_updates(repos)

        # Step 3: Render dashboard
        console.print()
        console.print(self.render_status_table(statuses))
        console.print()
        console.print(self.render_history_panel())
        console.print()

        # Step 4: Interactive selection (pre-select UPDATE repos)
        update_repos = [s for s in statuses if s.status == RepoStatus.UPDATE]
        new_repos = [s for s in statuses if s.status == RepoStatus.NEW]
        selectable_repos = update_repos + new_repos

        if not selectable_repos:
            console.print("[green]✓ All repositories are up to date![/green]")
            return

        # Build choices with pre-selection
        choices = []
        for result in selectable_repos:
            repo_name = result.repo_info.repo_name
            branch = result.repo_info.branch
            status = result.status.value
            display = f"{repo_name} ({branch}) [{status}]"

            # Pre-select UPDATE repos
            if result.status == RepoStatus.UPDATE:
                choices.append(questionary.Choice(title=display, checked=True))
            else:
                choices.append(questionary.Choice(title=display, checked=False))

        selected = await questionary.checkbox(
            "Select repositories to ingest (Space to toggle, Enter to confirm):",
            choices=choices,
        ).ask_async()

        if not selected:
            console.print("[yellow]No repositories selected. Exiting.[/yellow]")
            return

        # Extract selected repo infos
        ingestion_queue = []
        for sel_display in selected:
            # Parse: "repo_name (branch) [STATUS]"
            repo_name = sel_display.split(" (")[0]
            result = next(
                r for r in selectable_repos if r.repo_info.repo_name == repo_name
            )

            # Phase 3.5.1: Multi-MR Analysis for UPDATE repos
            analysis_result = None
            file_context_map = None
            
            if result.status == RepoStatus.UPDATE:
                console.print()
                console.print("[cyan]🔍 Analyzing Multi-MR context...[/cyan]")
                
                # Fetch detailed analysis with per-file MR mapping
                try:
                    analysis_result = await self.gitlab_client.analyze_multi_mr_context(
                        repo_url=result.repo_info.repo_url,
                        from_commit=result.local_commit,
                        to_commit=result.remote_commit,
                    )
                    
                    if analysis_result.get("mr_map"):
                        # Build UpdateAnalysisResult for tree rendering
                        from scripts.lib.update_analyzer import MRContext, UpdateAnalysisResult
                        
                        analysis = UpdateAnalysisResult(
                            total_commits=analysis_result.get("total_commits", 0),
                            total_files=analysis_result.get("total_files", 0),
                            shared_files=set(analysis_result.get("shared_files", [])),
                            file_context_map=analysis_result.get("file_context_map", {}),
                        )
                        
                        # Populate mr_map
                        for mr_iid, mr_data in analysis_result.get("mr_map", {}).items():
                            analysis.mr_map[int(mr_iid)] = MRContext(
                                iid=mr_data.get("iid", 0),
                                title=mr_data.get("title", "Unknown"),
                                author=mr_data.get("author", "unknown"),
                                web_url=mr_data.get("web_url", ""),
                                files=set(mr_data.get("files", [])),
                                commits=mr_data.get("commits", []),
                            )
                        
                        # Render Knowledge Tree
                        console.print()
                        console.print(self.render_knowledge_tree(analysis, repo_name, result.repo_info.branch))
                        console.print()
                        
                        # Store file_context_map for ingestion
                        file_context_map = analysis_result.get("file_context_map", {})
                    else:
                        # Fallback to old panel if no MR found
                        console.print("[yellow]⚠️ No MR mapping found, using fallback view[/yellow]")
                        details = await self.fetch_update_details(result)
                        console.print(self.render_pending_changes_panel(result, details))
                        
                except Exception as e:
                    logger.warning(f"Multi-MR analysis failed: {e}, falling back to simple view")
                    details = await self.fetch_update_details(result)
                    console.print(self.render_pending_changes_panel(result, details))

            # Prompt for context description (only for NEW repos)
            console.print(f"\n[bold]Repository:[/bold] {repo_name}")
            
            if result.status == RepoStatus.NEW:
                # New repo - ask for context
                context = await questionary.text(
                    f"Context description for '{repo_name}':",
                    default="Mobile application codebase",
                ).ask_async()

                if context is None:
                    console.print("[yellow]Skipping this repository[/yellow]")
                    continue
            else:
                # UPDATE repo - auto-generate context from analysis
                if file_context_map:
                    # Use multi-MR context (will be per-file)
                    mr_titles = set()
                    for contexts in file_context_map.values():
                        mr_titles.update(contexts)
                    context = " | ".join(sorted(mr_titles)[:3])  # Limit to 3 MRs for fallback
                    console.print(f"[dim]Context (Multi-MR): {context}[/dim]")
                elif analysis_result and analysis_result.get("mr_map"):
                    # Single MR fallback
                    first_mr = list(analysis_result["mr_map"].values())[0]
                    context = f"MR !{first_mr['iid']}: {first_mr['title']}"
                    console.print(f"[dim]Context: {context}[/dim]")
                else:
                    # Ultimate fallback
                    context = "Incremental update"
                    console.print(f"[dim]Context: {context}[/dim]")

            ingestion_queue.append({
                "name": repo_name,
                "url": result.repo_info.repo_url,
                "branch": result.repo_info.branch,
                "context": context,
                "file_context_map": file_context_map,  # Phase 3.5.1
            })

        if not ingestion_queue:
            console.print("[yellow]No repositories queued. Exiting.[/yellow]")
            return

        # Step 5: Get GitLab token
        import os

        gitlab_token = os.getenv("GITLAB_TOKEN", "")

        if not gitlab_token:
            gitlab_token = await questionary.password(
                "Enter GitLab Personal Access Token (glpat-...):",
                validate=lambda x: x.startswith("glpat-")
                or "Token must start with 'glpat-'",
            ).ask_async()

            if not gitlab_token:
                console.print("[red]GitLab token required. Exiting.[/red]")
                return

        # Step 6: Confirm and trigger
        console.print(
            f"\n[bold yellow]Ready to ingest {len(ingestion_queue)} repositories[/bold yellow]"
        )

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
                        repo_url=item["url"],
                        default_branch=item["branch"],
                        context_description=item["context"],
                        gitlab_token=gitlab_token,
                        file_context_map=item.get("file_context_map"),  # Phase 3.5.1
                    )

                    results["success"].append({
                        "name": item["name"],
                        "task_id": response.get("task_id"),
                    })

                    logger.info(
                        "✓ Triggered: %s (task_id: %s)",
                        item["name"],
                        response.get("task_id"),
                    )

                except Exception as e:
                    results["failed"].append({
                        "name": item["name"],
                        "error": str(e),
                    })
                    logger.error("✗ Failed: %s - %s", item["name"], e)

                progress.advance(task)

        # Step 8: Summary report
        console.print("\n[bold cyan]═══ Ingestion Summary ═══[/bold cyan]\n")

        if results["success"]:
            console.print(
                f"[green]✓ Successfully triggered: {len(results['success'])} projects[/green]"
            )
            for item in results["success"]:
                console.print(f"  • {item['name']} → Task ID: {item['task_id']}")

        if results["failed"]:
            console.print(f"\n[red]✗ Failed: {len(results['failed'])} projects[/red]")
            for item in results["failed"]:
                console.print(f"  • {item['name']} → {item['error']}")

        console.print("\n[dim]Ingestion tasks are running in the background.[/dim]")
        console.print(
            "[dim]Check Docker logs for progress: docker-compose logs -f api[/dim]\n"
        )

        # Step 9: Auto-refresh dashboard
        console.print("[bold]Refreshing dashboard in 3 seconds...[/bold]")
        await asyncio.sleep(3)

        # Reload and display updated table
        console.print("\n[bold cyan]Updated Repository Status:[/bold cyan]\n")
        statuses = await self.check_remote_updates(repos)
        console.print(self.render_status_table(statuses))
        console.print()


async def main():
    """Main entry point."""
    try:
        async with TeamBrainDashboard() as dashboard:
            await dashboard.run()
    except KeyboardInterrupt:
        console.print("\n[yellow]Interrupted by user[/yellow]")
        sys.exit(0)
    except Exception as e:
        console.print(f"\n[red]Fatal error: {e}[/red]")
        logger.exception("Fatal error in dashboard")
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main())
