#!/usr/bin/env python3
"""
Smart Git Pusher - Enterprise Git Flow Automation.

Replaces manual `git push` with rebase-first workflow
to enforce linear history on develop branch.

Usage:
    python ops/push.py "feat: commit message"
    python ops/push.py "fix: bug description"

Workflow:
    1. Detect current branch
    2. Check working directory status
    3. git add . && git commit -m "..."
    4. git fetch origin develop && git rebase origin/develop
    5. Handle conflicts (stop with guidance)
    6. git push --force-with-lease
"""

import os
import subprocess
import sys
from typing import Optional, Tuple

from rich.console import Console
from rich.panel import Panel

console = Console()


def run_git(
    *args: str,
    capture: bool = True,
    check: bool = True,
) -> Tuple[int, str]:
    """
    Execute git command and return (returncode, output).

    Args:
        *args: Git command arguments
        capture: Capture stdout/stderr
        check: Raise on non-zero exit code

    Returns:
        Tuple of (returncode, output_text)
    """
    cmd = ["git"] + list(args)
    
    try:
        result = subprocess.run(
            cmd,
            capture_output=capture,
            text=True,
            check=check,
        )
        return (result.returncode, result.stdout.strip())
    except subprocess.CalledProcessError as e:
        return (e.returncode, e.stderr.strip() if e.stderr else e.stdout.strip())


def get_current_branch() -> Optional[str]:
    """Get current Git branch name."""
    code, output = run_git("branch", "--show-current", check=False)
    return output if code == 0 else None


def check_working_directory_clean() -> bool:
    """Check if working directory has no changes."""
    code, output = run_git("status", "--porcelain", check=False)
    return code == 0 and output == ""


def get_remote_url() -> Optional[str]:
    """Get origin remote URL for MR link."""
    code, output = run_git("remote", "get-url", "origin", check=False)
    return output if code == 0 else None


def get_gitlab_project_from_url(remote_url: str) -> str:
    """Extract GitLab project path from remote URL."""
    # Handle both SSH and HTTPS
    # git@gitlab.com:namespace/project.git
    # https://gitlab.com/namespace/project.git
    
    url = remote_url.replace(".git", "")
    
    if url.startswith("git@"):
        # SSH format: git@gitlab.com:namespace/project
        parts = url.split(":")
        if len(parts) == 2:
            return parts[1]
    else:
        # HTTPS format
        if "gitlab" in url:
            parts = url.split("gitlab.com/")
            if len(parts) == 2:
                return parts[1]
            
            # Self-hosted GitLab
            parts = url.split("/")
            if len(parts) >= 2:
                return "/".join(parts[-2:])
    
    return ""


def smart_push(commit_message: str) -> bool:
    """
    Execute smart push workflow with rebase.

    Args:
        commit_message: Commit message in Conventional Commits format

    Returns:
        True if successful, False otherwise
    """
    console.print("\n[bold blue]🚀 SMART PUSH[/bold blue] - Enterprise Git Flow\n")
    
    # Step 1: Detect current branch
    console.print("[dim]Step 1/6:[/dim] Detecting current branch...")
    current_branch = get_current_branch()
    
    if not current_branch:
        console.print("[red]❌ Failed to detect current branch[/red]")
        return False
    
    console.print(f"   [green]✓ Branch:[/green] [bold]{current_branch}[/bold]")
    
    # Prevent pushing directly to develop/main
    protected_branches = {"develop", "main", "master"}
    if current_branch in protected_branches:
        console.print(
            f"\n[red]❌ BLOCKED: Cannot push directly to protected branch [bold]{current_branch}[/bold][/red]"
        )
        console.print("[yellow]   Create a feature branch first:[/yellow]")
        console.print(f"   git checkout -b feature/your-feature-name")
        return False
    
    # Step 2: Check working directory status
    console.print("\n[dim]Step 2/6:[/dim] Checking working directory...")
    
    is_clean = check_working_directory_clean()
    
    if is_clean:
        console.print("   [green]✓ Working directory clean[/green]")
    else:
        console.print("   [yellow]• Changes detected, will stage all[/yellow]")
    
    # Step 3: Stage and commit
    console.print("\n[dim]Step 3/6:[/dim] Staging and committing changes...")
    
    if not is_clean:
        code, output = run_git("add", ".", check=False)
        if code != 0:
            console.print(f"[red]❌ git add failed: {output}[/red]")
            return False
        
        code, output = run_git("commit", "-m", commit_message, check=False)
        if code != 0:
            if "nothing to commit" in output:
                console.print("   [yellow]• Nothing to commit[/yellow]")
            else:
                console.print(f"[red]❌ git commit failed: {output}[/red]")
                return False
        else:
            console.print(f"   [green]✓ Committed:[/green] {commit_message[:50]}...")
    else:
        console.print("   [dim]• Skipped (no changes)[/dim]")
    
    # Step 4: Fetch latest develop
    console.print("\n[dim]Step 4/6:[/dim] Fetching latest develop...")
    
    code, output = run_git("fetch", "origin", "develop", check=False)
    if code != 0:
        console.print(f"[red]❌ git fetch failed: {output}[/red]")
        return False
    
    console.print("   [green]✓ Fetched origin/develop[/green]")
    
    # Step 5: Rebase onto develop (CRITICAL)
    console.print("\n[dim]Step 5/6:[/dim] [bold yellow]Rebasing onto develop...[/bold yellow]")
    
    code, output = run_git("rebase", "origin/develop", check=False)
    
    if code != 0:
        # Rebase conflict detected
        console.print(
            Panel(
                "[red bold]⚠️  REBASE CONFLICT DETECTED[/red bold]\n\n"
                "Your branch has diverged from develop.\n"
                "You must resolve conflicts manually.\n\n"
                "[yellow]To fix:[/yellow]\n"
                "1. Open conflicted files and resolve markers\n"
                "2. [bold]git add .[/bold]\n"
                "3. [bold]git rebase --continue[/bold]\n"
                "4. Re-run [bold]python ops/push.py[/bold]\n\n"
                "[dim]To abort: git rebase --abort[/dim]",
                title="🔴 Conflict Resolution Required",
                border_style="red",
            )
        )
        console.print(f"\n[dim]Git output: {output}[/dim]")
        return False
    
    console.print("   [green bold]✓ Rebase successful![/green bold]")
    
    # Step 6: Push with force-with-lease (safe force push)
    console.print("\n[dim]Step 6/6:[/dim] Pushing to remote...")
    
    code, output = run_git(
        "push", "--force-with-lease", "origin", current_branch, check=False
    )
    
    if code != 0:
        console.print(f"[red]❌ git push failed: {output}[/red]")
        return False
    
    console.print("   [green]✓ Pushed to origin[/green]")
    
    # Success panel with MR link
    remote_url = get_remote_url()
    project_path = get_gitlab_project_from_url(remote_url) if remote_url else ""
    
    if project_path and "gitlab" in (remote_url or ""):
        gitlab_base = os.getenv("GITLAB_URL", "https://gitlab.com")
        mr_url = f"{gitlab_base}/{project_path}/-/merge_requests/new?merge_request%5Bsource_branch%5D={current_branch}&merge_request%5Btarget_branch%5D=develop"
        
        console.print(
            Panel(
                f"[green bold]✅ PUSH SUCCESSFUL![/green bold]\n\n"
                f"Branch: [bold]{current_branch}[/bold]\n"
                f"Remote: origin/{current_branch}\n\n"
                f"[yellow]Create MR:[/yellow]\n{mr_url}",
                title="🎉 Success",
                border_style="green",
            )
        )
    else:
        console.print(
            Panel(
                f"[green bold]✅ PUSH SUCCESSFUL![/green bold]\n\n"
                f"Branch: [bold]{current_branch}[/bold] → origin/{current_branch}",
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
                "[bold]Smart Push - Enterprise Git Flow[/bold]\n\n"
                "[yellow]Usage:[/yellow]\n"
                "  python ops/push.py \"<commit_message>\"\n\n"
                "[yellow]Examples:[/yellow]\n"
                "  python ops/push.py \"feat: add user authentication\"\n"
                "  python ops/push.py \"fix: resolve login bug\"\n"
                "  python ops/push.py \"chore: update dependencies\"",
                title="📖 Help",
                border_style="blue",
            )
        )
        sys.exit(1)
    
    commit_message = sys.argv[1]
    
    # Validate conventional commit format
    valid_prefixes = ("feat:", "fix:", "chore:", "docs:", "style:", "refactor:", "test:", "perf:", "ci:", "build:", "revert:")
    if not any(commit_message.startswith(p) for p in valid_prefixes):
        console.print(
            "[yellow]⚠️  Warning: Commit message should follow Conventional Commits format[/yellow]"
        )
        console.print(f"   Prefixes: {', '.join(valid_prefixes)}")
        console.print("")
    
    success = smart_push(commit_message)
    sys.exit(0 if success else 1)


if __name__ == "__main__":
    main()
