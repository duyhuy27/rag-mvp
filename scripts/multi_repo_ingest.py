#!/usr/bin/env python3
"""
Multi-Repo Ingestion Orchestrator (Phase 3.6).

CLI tool for ingesting multiple repositories (Main App + Dependencies + SDKs)
into a single Qdrant collection with categorized metadata.

Features:
- JSON config file support for repo definitions
- Concurrent ingestion with progress tracking
- Aggregate statistics (success/failure counts)
- Rich console output with progress bars

Usage:
    python scripts/multi_repo_ingest.py --config repos.json
    python scripts/multi_repo_ingest.py --dry-run
"""

import argparse
import asyncio
import json
import logging
import sys
from pathlib import Path
from typing import List

from rich.console import Console
from rich.logging import RichHandler
from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn, TimeElapsedColumn
from rich.table import Table

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent))

from app.schemas.repo_config import RepoConfig, RepoCategory
from app.services.git_ingestor import GitIngestor
from app.core.state_manager import StateManager

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(message)s",
    handlers=[RichHandler(rich_tracebacks=True, show_time=False)],
)
logger = logging.getLogger("multi_repo_ingest")

console = Console()


DEFAULT_REPOS = [
    {
        "url": "https://github.com/flutter/samples.git",
        "branch": "main",
        "category": "main",
        "context_description": "Official Flutter sample applications",
    },
    {
        "url": "https://github.com/dart-lang/http.git",
        "branch": "master",
        "category": "dependency",
        "context_description": "HTTP client library for Dart",
    },
]


async def ingest_single_repo(repo_config: RepoConfig) -> dict:
    """
    Ingest a single repository with progress tracking.
    
    Args:
        repo_config: Repository configuration.
        
    Returns:
        Dict with ingestion result (status, chunks_added, etc.).
    """
    try:
        # Initialize GitIngestor with repo configuration
        ingestor = GitIngestor(repo_config=repo_config)
        
        # Phase 3.7.3: Log project tag source
        if repo_config.project_tag:
            logger.info(
                "📌 Using explicit project_tag '%s' for repo '%s'",
                repo_config.project_tag,
                repo_config.url,
            )
        else:
            logger.info(
                "🔍 Will auto-discover project_tag for repo '%s'",
                repo_config.url,
            )
        
        # Run incremental ingestion (auto mode detection)
        result = await ingestor.process_incremental(
            repo_url=repo_config.url,
            branch=repo_config.branch,
            clone_url=repo_config.clone_url,
            context_description=repo_config.context_description,
            project_tag=repo_config.project_tag,  # NEW: Phase 3.7.3
        )
        
        return {
            "status": "success",
            "repo_url": repo_config.url,
            "category": repo_config.category.value,
            "project_tag": repo_config.project_tag or result.get("project_tag"),
            **result,
        }
    
    except Exception as e:
        logger.error(f"Failed to ingest {repo_config.url}: {str(e)}")
        return {
            "status": "failed",
            "repo_url": repo_config.url,
            "category": repo_config.category.value,
            "error": str(e),
        }


async def ingest_multiple_repos(repos: List[RepoConfig], dry_run: bool = False) -> List[dict]:
    """
    Ingest multiple repositories concurrently with progress tracking.
    
    Args:
        repos: List of repository configurations.
        dry_run: If True, only print plan without executing.
        
    Returns:
        List of ingestion results.
    """
    if dry_run:
        console.print("[bold yellow]DRY RUN MODE - Will ingest:[/bold yellow]")
        table = Table(title="Ingestion Plan")
        table.add_column("URL", style="cyan")
        table.add_column("Branch", style="green")
        table.add_column("Category", style="magenta")
        
        for repo in repos:
            table.add_column(repo.url, repo.branch, repo.category.value)
        
        console.print(table)
        return []
    
    console.print(f"[bold green]Starting ingestion of {len(repos)} repositories...[/bold green]")
    
    results = []
    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        BarColumn(),
        TextColumn("[progress.percentage]{task.percentage:>3.0f}%"),
        TimeElapsedColumn(),
        console=console,
    ) as progress:
        task = progress.add_task("[cyan]Ingesting repositories...", total=len(repos))
        
        for repo in repos:
            repo_name = repo.url.split("/")[-1].replace(".git", "")
            progress.update(task, description=f"[cyan]Ingesting: {repo_name} ({repo.category.value})")
            
            result = await ingest_single_repo(repo)
            results.append(result)
            
            progress.advance(task)
    
    return results


def print_summary(results: List[dict]):
    """Print summary table of ingestion results."""
    if not results:
        return
    
    success_count = sum(1 for r in results if r["status"] == "success")
    failed_count = len(results) - success_count
    
    console.print("\n[bold]Ingestion Summary[/bold]")
    console.print(f"Success: [green]{success_count}/{len(results)}[/green]")
    console.print(f"Failed: [red]{failed_count}/{len(results)}[/red]")
    
    table = Table(title="Detailed Results")
    table.add_column("Repository", style="cyan")
    table.add_column("Category", style="magenta")
    table.add_column("Status", style="green")
    table.add_column("Mode", style="yellow")
    table.add_column("Chunks Added", justify="right", style="blue")
    table.add_column("Files Processed", justify="right", style="blue")
    
    for result in results:
        repo_name = result["repo_url"].split("/")[-1].replace(".git", "")
        status = "✓" if result["status"] == "success" else "✗"
        status_color = "green" if result["status"] == "success" else "red"
        
        mode = result.get("mode", "N/A")
        chunks_added = str(result.get("chunks_added", 0))
        files_processed = str(result.get("files_processed", 0))
        
        table.add_row(
            repo_name,
            result["category"],
            f"[{status_color}]{status}[/{status_color}]",
            mode,
            chunks_added,
            files_processed,
        )
    
    console.print(table)


def load_repos_from_config(config_file: Path) -> List[RepoConfig]:
    """
    Load repository configurations from JSON file.
    
    Args:
        config_file: Path to JSON config file.
        
    Returns:
        List of RepoConfig instances.
        
    Raises:
        ValueError: If config file is invalid.
    """
    try:
        with open(config_file, "r") as f:
            data = json.load(f)
        
        if "repos" not in data:
            raise ValueError("Config file must contain 'repos' key")
        
        repos = []
        for repo_data in data["repos"]:
            # Convert string category to enum
            if "category" in repo_data:
                repo_data["category"] = RepoCategory(repo_data["category"])
            
            repos.append(RepoConfig(**repo_data))
        
        return repos
    
    except FileNotFoundError:
        raise ValueError(f"Config file not found: {config_file}")
    except json.JSONDecodeError as e:
        raise ValueError(f"Invalid JSON in config file: {e}")
    except Exception as e:
        raise ValueError(f"Failed to load config: {e}")


def parse_args():
    """Parse command line arguments."""
    parser = argparse.ArgumentParser(
        description="Multi-Repository Ingestion Orchestrator (Phase 3.6)",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Use custom config file
  python scripts/multi_repo_ingest.py --config repos.json
  
  # Use default repos (dry run)
  python scripts/multi_repo_ingest.py --dry-run
  
  # Use default repos (execute)
  python scripts/multi_repo_ingest.py --use-defaults
        """,
    )
    
    parser.add_argument(
        "--config",
        type=Path,
        help="Path to JSON config file containing repo definitions",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print ingestion plan without executing",
    )
    parser.add_argument(
        "--use-defaults",
        action="store_true",
        help="Use hardcoded default repositories (Flutter samples + Dart HTTP)",
    )
    
    return parser.parse_args()


async def main():
    """Main entry point."""
    args = parse_args()
    
    # Load repos from config or default
    if args.config:
        console.print(f"[bold]Loading config from:[/bold] {args.config}")
        repos = load_repos_from_config(args.config)
    elif args.use_defaults:
        console.print("[bold]Using default repositories[/bold]")
        repos = [RepoConfig(**repo_data) for repo_data in DEFAULT_REPOS]
    else:
        console.print("[red]Error:[/red] Must specify --config or --use-defaults")
        sys.exit(1)
    
    console.print(f"Found [bold]{len(repos)}[/bold] repositories to ingest\n")
    
    # Execute ingestion
    results = await ingest_multiple_repos(repos, dry_run=args.dry_run)
    
    # Print summary
    if not args.dry_run:
        print_summary(results)
        
        # Exit with error code if any ingestion failed
        if any(r["status"] == "failed" for r in results):
            sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main())
