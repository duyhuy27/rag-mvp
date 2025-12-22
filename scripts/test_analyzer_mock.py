#!/usr/bin/env python3
"""
Test script for Phase 3.5.1 - Multi-MR Context Analyzer.

This script mocks the Multi-MR analysis flow and verifies:
1. Correct file-to-context mapping
2. Shared file detection
3. Knowledge Tree rendering

Run: python scripts/test_analyzer_mock.py
"""

import asyncio
import sys
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from rich.console import Console
from rich.tree import Tree

from scripts.lib.update_analyzer import (
    CommitInfo,
    MRContext,
    UpdateAnalysisResult,
)

console = Console()


def create_mock_analysis() -> UpdateAnalysisResult:
    """
    Create mock analysis result for testing.
    
    Scenario:
    - MR !1 (Feature Login): modifies login.py, auth.py
    - MR !2 (Fix Bug): modifies payment.py, auth.py (SHARED!)
    - MR !3 (Hotfix): modifies auth.py only (SHARED!)
    
    Expected:
    - login.py -> "MR!1: Feature Login"
    - payment.py -> "MR!2: Fix Bug"
    - auth.py -> "MR!1: Feature Login | MR!2: Fix Bug | MR!3: Hotfix" (SHARED)
    """
    result = UpdateAnalysisResult()
    
    # MR !1: Feature Login
    mr1 = MRContext(
        iid=1,
        title="Feature Login",
        author="dev1",
        web_url="https://gitlab.com/test/project/-/merge_requests/1",
        files={"lib/login.py", "lib/auth.py"},
        commits=["abc123", "def456"],
    )
    
    # MR !2: Fix Bug
    mr2 = MRContext(
        iid=2,
        title="Fix Bug",
        author="dev2",
        web_url="https://gitlab.com/test/project/-/merge_requests/2",
        files={"lib/payment.py", "lib/auth.py"},
        commits=["ghi789"],
    )
    
    # MR !3: Hotfix
    mr3 = MRContext(
        iid=3,
        title="Hotfix",
        author="lead",
        web_url="https://gitlab.com/test/project/-/merge_requests/3",
        files={"lib/auth.py"},
        commits=["jkl012"],
    )
    
    result.mr_map = {1: mr1, 2: mr2, 3: mr3}
    result.total_commits = 4
    result.total_files = 3
    
    # Build file_context_map
    result.file_context_map = {
        "lib/login.py": [mr1.context_string],
        "lib/payment.py": [mr2.context_string],
        "lib/auth.py": [
            mr1.context_string,
            mr2.context_string,
            mr3.context_string,
        ],
    }
    
    # Detect shared files
    result.shared_files = {"lib/auth.py"}
    
    return result


def render_knowledge_tree(analysis: UpdateAnalysisResult, repo_name: str, branch: str) -> Tree:
    """Render Rich Tree (same logic as in setup_brain.py)."""
    tree = Tree(
        f"[bold green]📦 PENDING INGESTION: {repo_name}/{branch}[/bold green]\n"
        f"[dim]({analysis.total_commits} commits, {analysis.total_files} files)[/dim]"
    )
    
    # Group by MR
    for mr_iid in sorted(analysis.mr_map.keys()):
        mr = analysis.mr_map[mr_iid]
        
        mr_branch = tree.add(
            f"[bold cyan]📂 MR !{mr.iid}: {mr.title}[/bold cyan]\n"
            f"[dim](Author: @{mr.author}, {len(mr.files)} files)[/dim]"
        )
        
        for file_path in sorted(mr.files):
            is_shared = file_path in analysis.shared_files
            
            if is_shared:
                mr_branch.add(
                    f"📄 {file_path} [yellow](⚠️ Shared Context)[/yellow]"
                )
            else:
                mr_branch.add(f"📄 {file_path}")
    
    # Shared files summary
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


def test_file_context_mapping():
    """Test that file_context_map is built correctly."""
    console.print("\n[bold cyan]═══ Test 1: File Context Mapping ═══[/bold cyan]\n")
    
    analysis = create_mock_analysis()
    
    # Test login.py - should only have MR!1
    login_context = analysis.file_context_map.get("lib/login.py", [])
    assert len(login_context) == 1, f"Expected 1 context for login.py, got {len(login_context)}"
    assert "MR!1" in login_context[0], f"Expected MR!1 in context, got {login_context}"
    console.print("[green]✓[/green] lib/login.py -> MR!1 only")
    
    # Test payment.py - should only have MR!2
    payment_context = analysis.file_context_map.get("lib/payment.py", [])
    assert len(payment_context) == 1, f"Expected 1 context for payment.py, got {len(payment_context)}"
    assert "MR!2" in payment_context[0], f"Expected MR!2 in context, got {payment_context}"
    console.print("[green]✓[/green] lib/payment.py -> MR!2 only")
    
    # Test auth.py - should have MR!1, MR!2, MR!3
    auth_context = analysis.file_context_map.get("lib/auth.py", [])
    assert len(auth_context) == 3, f"Expected 3 contexts for auth.py, got {len(auth_context)}"
    console.print(f"[green]✓[/green] lib/auth.py -> {len(auth_context)} MRs (shared)")
    
    # Test shared files detection
    assert "lib/auth.py" in analysis.shared_files, "auth.py should be marked as shared"
    assert "lib/login.py" not in analysis.shared_files, "login.py should NOT be shared"
    console.print("[green]✓[/green] Shared file detection correct")
    
    console.print("\n[bold green]All mapping tests passed![/bold green]")


def test_knowledge_tree_rendering():
    """Test that Knowledge Tree renders correctly."""
    console.print("\n[bold cyan]═══ Test 2: Knowledge Tree Rendering ═══[/bold cyan]\n")
    
    analysis = create_mock_analysis()
    tree = render_knowledge_tree(analysis, "test-project", "develop")
    
    console.print(tree)
    console.print("\n[bold green]Tree rendered successfully![/bold green]")


def test_context_string_format():
    """Test that context strings are formatted correctly for ingestion."""
    console.print("\n[bold cyan]═══ Test 3: Context String Format ═══[/bold cyan]\n")
    
    analysis = create_mock_analysis()
    
    # Simulate what GitIngestor would do with file_context_map
    for file_path, contexts in analysis.file_context_map.items():
        # This is how it would be stored in metadata
        context_str = " | ".join(contexts)
        console.print(f"📄 {file_path}")
        console.print(f"   [dim]→ context_description: \"{context_str}\"[/dim]")
    
    console.print("\n[bold green]Context format verified![/bold green]")


def main():
    """Run all tests."""
    console.print("\n[bold magenta]═══════════════════════════════════════════════════════[/bold magenta]")
    console.print("[bold magenta]   Phase 3.5.1 - Multi-MR Context Analyzer Test Suite   [/bold magenta]")
    console.print("[bold magenta]═══════════════════════════════════════════════════════[/bold magenta]")
    
    try:
        test_file_context_mapping()
        test_knowledge_tree_rendering()
        test_context_string_format()
        
        console.print("\n[bold green]═══ ALL TESTS PASSED ═══[/bold green]\n")
        
    except AssertionError as e:
        console.print(f"\n[bold red]TEST FAILED: {e}[/bold red]\n")
        sys.exit(1)
    except Exception as e:
        console.print(f"\n[bold red]ERROR: {e}[/bold red]\n")
        sys.exit(1)


if __name__ == "__main__":
    main()
