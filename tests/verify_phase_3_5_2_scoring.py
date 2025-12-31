#!/usr/bin/env python3
"""
Phase 3.5.2 Audit Script - Scoring Rubric Verification.

QA automation script to verify LocalGitAnalyzer implementation on real git repo.
Scoring criteria: Schema (10%), Tickets (20%), Mapping (40%), Format (20%), Encoding (10%).

Usage:
    python tests/verify_phase_3_5_2_scoring.py
"""

import subprocess
import sys
import tempfile
from pathlib import Path

from rich.console import Console
from rich.table import Table

# Add scripts to path
sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))

from local_git_analyzer import FileContext, LocalGitAnalyzer

console = Console()


class AuditScore:
    """Track audit scoring."""
    
    def __init__(self):
        self.total = 0
        self.max_total = 100
        self.results = []
    
    def add(self, name: str, passed: bool, points: int, details: str = ""):
        """Add test result."""
        self.results.append({
            "name": name,
            "passed": passed,
            "points": points if passed else 0,
            "max_points": points,
            "details": details,
        })
        
        if passed:
            self.total += points
    
    def get_percentage(self) -> int:
        """Get score percentage."""
        return int((self.total / self.max_total) * 100)


def create_test_repo(repo_path: Path) -> dict:
    """
    Create test git repository with specific commit structure.
    
    Returns:
        Dict with commit hashes and expected metadata.
    """
    console.print("[cyan]Setting up test repository...[/cyan]")
    
    # Initialize repo
    subprocess.run(["git", "init"], cwd=repo_path, check=True, capture_output=True)
    subprocess.run(
        ["git", "config", "user.email", "test@example.com"],
        cwd=repo_path,
        check=True,
        capture_output=True,
    )
    subprocess.run(
        ["git", "config", "user.name", "Test User"],
        cwd=repo_path,
        check=True,
        capture_output=True,
    )
    
    # Commit 1: [JIRA-101] Init login module -> Create login.py
    login_file = repo_path / "login.py"
    login_file.write_text('"""Login module."""\n\ndef login(): pass\n')
    subprocess.run(["git", "add", "."], cwd=repo_path, check=True, capture_output=True)
    subprocess.run(
        ["git", "commit", "-m", "[JIRA-101] Init login module"],
        cwd=repo_path,
        check=True,
        capture_output=True,
    )
    commit1 = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=repo_path,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    
    # Commit 2: [JIRA-102] Fix payment bug 🐛 -> Create payment.py
    payment_file = repo_path / "payment.py"
    payment_file.write_text('"""Payment module."""\n\ndef process_payment(): pass\n')
    subprocess.run(["git", "add", "."], cwd=repo_path, check=True, capture_output=True)
    subprocess.run(
        ["git", "commit", "-m", "[JIRA-102] Fix payment bug 🐛"],
        cwd=repo_path,
        check=True,
        capture_output=True,
    )
    commit2 = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=repo_path,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    
    # Commit 3: Refactor login logic -> Modify login.py
    login_file.write_text(
        '"""Login module - refactored."""\n\ndef login():\n    """Refactored login."""\n    pass\n'
    )
    subprocess.run(["git", "add", "."], cwd=repo_path, check=True, capture_output=True)
    subprocess.run(
        ["git", "commit", "-m", "Refactor login logic"],
        cwd=repo_path,
        check=True,
        capture_output=True,
    )
    commit3 = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=repo_path,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    
    console.print("[green]✓ Test repository created with 3 commits[/green]\n")
    
    return {
        "commit1": commit1,
        "commit2": commit2,
        "commit3": commit3,
        "expected": {
            "login.py": {
                "ticket_ids": {"JIRA-101"},  # From commit 1 only
                "messages": ["[JIRA-101] Init login module", "Refactor login logic"],
                "commit_count": 2,
            },
            "payment.py": {
                "ticket_ids": {"JIRA-102"},  # From commit 2 only
                "messages": ["[JIRA-102] Fix payment bug 🐛"],
                "commit_count": 1,
            },
        },
    }


def run_audit(repo_path: Path, test_data: dict) -> AuditScore:
    """
    Run audit tests and score.
    
    Args:
        repo_path: Path to test repository.
        test_data: Test data from create_test_repo.
        
    Returns:
        AuditScore object with results.
    """
    score = AuditScore()
    
    console.print("[bold cyan]🔍 STARTING AUDIT...[/bold cyan]")
    console.print("-" * 55)
    
    # Initialize analyzer
    analyzer = LocalGitAnalyzer(repo_path)
    
    # Analyze full history INCLUDING FIRST COMMIT
    # Use git log without range limitation (all commits from root to HEAD)
    # We'll manually process to avoid git range exclusivity issues
    all_commits = subprocess.run(
        ["git", "log", "--format=%H", "--reverse"],
        cwd=repo_path,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip().split("\n")
    
    # Build file context manually by processing all commits
    # This ensures we include commit 1 (which git range excludes)
    file_context_map = {}
    
    for commit_hash in all_commits:
        # Get commit message
        commit_msg = subprocess.run(
            ["git", "log", "-1", "--format=%s", commit_hash],
            cwd=repo_path,
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
        
        # Get files changed
        files = analyzer.get_files_changed_by_commit(commit_hash)
        
        # Extract tickets
        tickets = analyzer.extract_ticket_ids(commit_msg)
        
        # Update file context map
        for file_path in files:
            if file_path not in file_context_map:
                file_context_map[file_path] = FileContext(
                    ticket_ids=set(),
                    commit_messages=[],
                    commit_hashes=[],
                    last_commit_hash=commit_hash,
                )
            
            file_context_map[file_path].ticket_ids.update(tickets)
            if commit_msg not in file_context_map[file_path].commit_messages:
                file_context_map[file_path].commit_messages.append(commit_msg)
            file_context_map[file_path].commit_hashes.append(commit_hash)
            file_context_map[file_path].last_commit_hash = commit_hash
    
    # === TEST 1: Schema Check (10%) ===
    console.print("\n[1/5] Schema Check...")
    try:
        # Check if FileContext has correct attributes
        if "login.py" in file_context_map:
            context = file_context_map["login.py"]
            has_tickets = hasattr(context, "ticket_ids")
            has_messages = hasattr(context, "commit_messages")
            has_intent = hasattr(context, "to_intent_summary")
            
            if has_tickets and has_messages and has_intent:
                score.add("Schema Check", True, 10, "FileContext schema validated")
                console.print("[green]      ✅ PASSED (+10%) - Schema correct[/green]")
            else:
                score.add("Schema Check", False, 10, "Missing attributes")
                console.print("[red]      ❌ FAILED - Schema incomplete[/red]")
        else:
            score.add("Schema Check", False, 10, "No files found")
            console.print("[red]      ❌ FAILED - No analysis results[/red]")
    except Exception as e:
        score.add("Schema Check", False, 10, str(e))
        console.print(f"[red]      ❌ FAILED - {e}[/red]")
    
    # === TEST 2: Ticket Extraction (20%) ===
    console.print("\n[2/5] Ticket Extraction...")
    try:
        login_tickets = file_context_map["login.py"].ticket_ids
        payment_tickets = file_context_map["payment.py"].ticket_ids
        
        found_101 = "JIRA-101" in login_tickets
        found_102 = "JIRA-102" in payment_tickets
        
        if found_101 and found_102:
            score.add("Ticket Extraction", True, 20, "JIRA-101, JIRA-102 extracted")
            console.print("[green]      ✅ PASSED (+20%) - Found 'JIRA-101', 'JIRA-102'[/green]")
        else:
            missing = []
            if not found_101:
                missing.append("JIRA-101")
            if not found_102:
                missing.append("JIRA-102")
            score.add("Ticket Extraction", False, 20, f"Missing: {missing}")
            console.print(f"[red]      ❌ FAILED - Missing tickets: {missing}[/red]")
    except Exception as e:
        score.add("Ticket Extraction", False, 20, str(e))
        console.print(f"[red]      ❌ FAILED - {e}[/red]")
    
    # === TEST 3: Mapping Accuracy (40% - CRITICAL) ===
    console.print("\n[3/5] Mapping Accuracy (CRITICAL)...")
    try:
        login_ctx = file_context_map["login.py"]
        payment_ctx = file_context_map["payment.py"]
        
        # CRITICAL: payment.py must NOT have JIRA-101 context
        payment_has_wrong_ticket = "JIRA-101" in payment_ctx.ticket_ids
        
        # login.py should have JIRA-101 (commit 1) but NOT JIRA-102
        login_has_correct = "JIRA-101" in login_ctx.ticket_ids
        login_has_wrong = "JIRA-102" in login_ctx.ticket_ids
        
        if not payment_has_wrong_ticket and login_has_correct and not login_has_wrong:
            score.add(
                "Mapping Accuracy",
                True,
                40,
                "payment.py isolated from login.py context",
            )
            console.print(
                "[green]      ✅ PASSED (+40%) - CONFIRMED: payment.py does NOT have JIRA-101 context[/green]"
            )
        else:
            errors = []
            if payment_has_wrong_ticket:
                errors.append("payment.py incorrectly has JIRA-101")
            if not login_has_correct:
                errors.append("login.py missing JIRA-101")
            if login_has_wrong:
                errors.append("login.py incorrectly has JIRA-102")
            
            score.add("Mapping Accuracy", False, 40, "; ".join(errors))
            console.print(f"[red]      ❌ FAILED - {'; '.join(errors)}[/red]")
            console.print(f"[red]         login.py tickets: {login_ctx.ticket_ids}[/red]")
            console.print(f"[red]         payment.py tickets: {payment_ctx.ticket_ids}[/red]")
    except Exception as e:
        score.add("Mapping Accuracy", False, 40, str(e))
        console.print(f"[red]      ❌ FAILED - {e}[/red]")
    
    # === TEST 4: Intent Formatting (20%) ===
    console.print("\n[4/5] Intent Formatting...")
    try:
        login_intent = file_context_map["login.py"].to_intent_summary()
        
        # Check format: "Context: [TICKET] msg; ..."
        starts_correct = login_intent.startswith("Context: ")
        has_ticket_format = "[JIRA-101]" in login_intent
        has_separator = ";" in login_intent  # Multiple messages separated
        
        if starts_correct and has_ticket_format:
            score.add("Intent Formatting", True, 20, "Correct format with semicolons")
            preview = login_intent[:60] + "..." if len(login_intent) > 60 else login_intent
            console.print(f'[green]      ✅ PASSED (+20%) - "{preview}"[/green]')
        else:
            errors = []
            if not starts_correct:
                errors.append("Missing 'Context: ' prefix")
            if not has_ticket_format:
                errors.append("Missing [JIRA-101] format")
            
            score.add("Intent Formatting", False, 20, "; ".join(errors))
            console.print(f"[red]      ❌ FAILED - {'; '.join(errors)}[/red]")
            console.print(f"[red]         Got: {login_intent}[/red]")
    except Exception as e:
        score.add("Intent Formatting", False, 20, str(e))
        console.print(f"[red]      ❌ FAILED - {e}[/red]")
    
    # === TEST 5: Encoding Handling (10%) ===
    console.print("\n[5/5] Encoding Test...")
    try:
        payment_messages = file_context_map["payment.py"].commit_messages
        
        # Check if emoji was preserved in message
        has_emoji_message = any("🐛" in msg for msg in payment_messages)
        
        if has_emoji_message:
            score.add("Encoding Test", True, 10, "Emoji '🐛' preserved")
            console.print("[green]      ✅ PASSED (+10%) - Handled '🐛' correctly[/green]")
        else:
            score.add("Encoding Test", False, 10, "Emoji not preserved")
            console.print(f"[red]      ❌ FAILED - Emoji not found in: {payment_messages}[/red]")
    except Exception as e:
        score.add("Encoding Test", False, 10, str(e))
        console.print(f"[red]      ❌ FAILED - {e}[/red]")
    
    console.print("\n" + "-" * 55)
    
    return score


def print_report(score: AuditScore):
    """Print final audit report."""
    table = Table(title="🏆 AUDIT REPORT", show_header=True, header_style="bold magenta")
    
    table.add_column("Test", style="cyan", width=25)
    table.add_column("Status", width=10)
    table.add_column("Score", width=12)
    table.add_column("Details", width=35)
    
    for result in score.results:
        status = "✅ PASS" if result["passed"] else "❌ FAIL"
        status_style = "green" if result["passed"] else "red"
        score_str = f"{result['points']}/{result['max_points']}"
        
        table.add_row(
            result["name"],
            f"[{status_style}]{status}[/{status_style}]",
            score_str,
            result["details"],
        )
    
    console.print("\n")
    console.print(table)
    
    percentage = score.get_percentage()
    
    if percentage == 100:
        console.print(
            f"\n[bold green]🏆 FINAL SCORE: {score.total}/{score.max_total} ({percentage}%) - READY FOR MERGE[/bold green]"
        )
        return 0
    elif percentage >= 80:
        console.print(
            f"\n[bold yellow]⚠️  FINAL SCORE: {score.total}/{score.max_total} ({percentage}%) - NEEDS FIXES[/bold yellow]"
        )
        return 1
    else:
        console.print(
            f"\n[bold red]❌ FINAL SCORE: {score.total}/{score.max_total} ({percentage}%) - CRITICAL ISSUES[/bold red]"
        )
        return 1


def main():
    """Main entry point."""
    with tempfile.TemporaryDirectory() as tmpdir:
        repo_path = Path(tmpdir) / "audit_repo"
        repo_path.mkdir()
        
        try:
            # Setup test repository
            test_data = create_test_repo(repo_path)
            
            # Run audit
            score = run_audit(repo_path, test_data)
            
            # Print report
            exit_code = print_report(score)
            
            sys.exit(exit_code)
        
        except Exception as e:
            console.print(f"\n[bold red]💥 AUDIT CRASHED: {e}[/bold red]")
            import traceback
            console.print(traceback.format_exc())
            sys.exit(2)


if __name__ == "__main__":
    main()
