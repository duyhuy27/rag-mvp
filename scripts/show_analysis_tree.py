#!/usr/bin/env python3
"""
Git Analysis Tree Visualization.

Pre-flight check dashboard to display rich metadata extracted from local
git history before ingestion to Qdrant.

Usage:
    python scripts/show_analysis_tree.py --repo /path/to/repo --since abc123 --current def456
    python scripts/show_analysis_tree.py --repo /tmp/repos/camera-module-flutter
"""

import argparse
import logging
import sys
from pathlib import Path

from rich.console import Console
from rich.tree import Tree

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent))

from local_git_analyzer import FileContext, LocalGitAnalyzer

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")


def create_analysis_tree(
    file_context_map: dict[str, FileContext],
    max_files: int = 50,
) -> Tree:
    """
    Create rich.tree visualization of git analysis results.
    
    Args:
        file_context_map: Dict mapping file_path -> FileContext.
        max_files: Maximum number of files to display (prevent overflow).
        
    Returns:
        Rich Tree object ready for console.print().
    """
    tree = Tree("📦 LOCAL GIT ANALYSIS REPORT", guide_style="cyan")
    
    if not file_context_map:
        tree.add("[yellow]⚠️  No changes detected")
        return tree
    
    # Sort files alphabetically for consistent output
    sorted_files = sorted(file_context_map.items())
    
    # Limit display to max_files
    if len(sorted_files) > max_files:
        tree.add(
            f"[yellow]⚠️  Showing {max_files} of {len(sorted_files)} files "
            f"(use --max-files to increase)"
        )
        sorted_files = sorted_files[:max_files]
    
    for file_path, context in sorted_files:
        file_branch = tree.add(f"📄 [bold]{file_path}[/bold]")
        
        # Show ticket IDs
        if context.ticket_ids:
            for ticket_id in sorted(context.ticket_ids):
                # Count commits for this ticket
                related_commits = [
                    msg for msg in context.commit_messages
                    if ticket_id in msg
                ]
                
                commit_count = len(related_commits)
                ticket_branch = file_branch.add(
                    f"🎫 [green][{ticket_id}][/green] "
                    f"[dim]({commit_count} commit{'s' if commit_count > 1 else ''})[/dim]"
                )
                
                # Show first message for this ticket
                if related_commits:
                    ticket_branch.add(f"📝 [italic]\"{related_commits[0]}\"[/italic]")
        else:
            # Uncategorized commits (no ticket ID found)
            uncategorized = file_branch.add("📂 [dim]Uncategorized[/dim]")
            for msg in context.commit_messages[:3]:  # Show max 3 messages
                uncategorized.add(f"📝 [italic]\"{msg}\"[/italic]")
    
    return tree


def main():
    """Main entry point for CLI."""
    parser = argparse.ArgumentParser(
        description="Visualize git analysis results from local repository"
    )
    parser.add_argument(
        "--repo",
        type=Path,
        required=True,
        help="Path to git repository",
    )
    parser.add_argument(
        "--since",
        type=str,
        help="Starting commit hash (will use first commit if not provided)",
    )
    parser.add_argument(
        "--current",
        type=str,
        help="Current commit hash (will use HEAD if not provided)",
    )
    parser.add_argument(
        "--max-files",
        type=int,
        default=50,
        help="Maximum number of files to display (default: 50)",
    )
    
    args = parser.parse_args()
    
    # Initialize console
    console = Console()
    
    try:
        # Initialize analyzer
        console.print(f"[cyan]Initializing analyzer for: {args.repo}[/cyan]")
        analyzer = LocalGitAnalyzer(args.repo)
        
        # Get current commit if not provided
        current_hash = args.current or analyzer.get_current_commit_hash()
        console.print(f"[cyan]Current commit: {current_hash[:12]}[/cyan]")
        
        # Get since_hash
        if args.since:
            since_hash = args.since
        else:
            # Use first commit as default
            first_commit = analyzer._run_git_command([
                "rev-list",
                "--max-parents=0",
                "HEAD",
            ])
            since_hash = first_commit
        
        console.print(f"[cyan]Since commit: {since_hash[:12]}[/cyan]\n")
        
        # Analyze changes
        console.print("[cyan]Analyzing git history...[/cyan]")
        file_context_map = analyzer.analyze_changes(since_hash, current_hash)
        
        # Create and display tree
        tree = create_analysis_tree(file_context_map, max_files=args.max_files)
        console.print("\n")
        console.print(tree)
        
        # Summary statistics
        console.print(f"\n[bold]Summary:[/bold]")
        console.print(f"  Files analyzed: {len(file_context_map)}")
        
        total_tickets = sum(len(ctx.ticket_ids) for ctx in file_context_map.values())
        console.print(f"  Unique file-ticket pairs: {total_tickets}")
        
        all_tickets = set()
        for ctx in file_context_map.values():
            all_tickets.update(ctx.ticket_ids)
        console.print(f"  Unique tickets: {len(all_tickets)}")
        
    except FileNotFoundError as e:
        console.print(f"[red]Error: Repository not found at {args.repo}[/red]")
        sys.exit(1)
    except ValueError as e:
        console.print(f"[red]Error: {e}[/red]")
        sys.exit(1)
    except Exception as e:
        console.print(f"[red]Unexpected error: {e}[/red]")
        logger.exception("Full traceback:")
        sys.exit(1)


if __name__ == "__main__":
    main()
