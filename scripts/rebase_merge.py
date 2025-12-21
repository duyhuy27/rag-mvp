#!/usr/bin/env python3
"""
GitLab Merge Request Rebase Helper

Automates rebasing and merging GitLab MRs with clean git history.

Usage:
    python3 scripts/rebase_merge.py --mr-url "https://gitlab.com/user/repo/-/merge_requests/1"
    python3 scripts/rebase_merge.py --mr 1  # If already in repo
"""

import argparse
import subprocess
import sys
import re
from urllib.parse import urlparse


class GitLabRebaseHelper:
    """Helper for rebasing GitLab merge requests."""
    
    def __init__(self, mr_url: str = None, mr_number: int = None):
        self.mr_url = mr_url
        self.mr_number = mr_number
        
        if mr_url:
            self.mr_number = self._extract_mr_number(mr_url)
    
    def _extract_mr_number(self, url: str) -> int:
        """Extract MR number from GitLab URL."""
        # Example: https://gitlab.com/user/repo/-/merge_requests/1
        match = re.search(r'/merge_requests/(\d+)', url)
        if match:
            return int(match.group(1))
        raise ValueError(f"Could not extract MR number from URL: {url}")
    
    def run_command(self, cmd: list[str], check: bool = True) -> subprocess.CompletedProcess:
        """Run git command and return result."""
        print(f"\n▶ Running: {' '.join(cmd)}")
        result = subprocess.run(cmd, capture_output=True, text=True, check=False)
        
        if result.stdout:
            print(result.stdout.strip())
        if result.stderr:
            print(result.stderr.strip(), file=sys.stderr)
        
        if check and result.returncode != 0:
            raise RuntimeError(f"Command failed with exit code {result.returncode}")
        
        return result
    
    def get_current_branch(self) -> str:
        """Get current git branch name."""
        result = self.run_command(["git", "branch", "--show-current"])
        return result.stdout.strip()
    
    def fetch_origin(self):
        """Fetch latest changes from origin."""
        print("\n📥 Fetching latest changes from origin...")
        self.run_command(["git", "fetch", "origin"])
    
    def rebase_branch(self, target_branch: str = "develop"):
        """Rebase current branch onto target."""
        print(f"\n🔄 Rebasing onto origin/{target_branch}...")
        result = self.run_command(
            ["git", "rebase", f"origin/{target_branch}"],
            check=False
        )
        
        if result.returncode != 0:
            print("\n⚠️  Rebase conflicts detected!")
            print("Please resolve conflicts manually:")
            print("  1. Fix conflicts in your editor")
            print("  2. git add <resolved-files>")
            print("  3. git rebase --continue")
            print("  4. Run this script again")
            sys.exit(1)
    
    def force_push(self, branch: str):
        """Force push with --force-with-lease."""
        print(f"\n⬆️  Force pushing to origin/{branch}...")
        self.run_command([
            "git", "push", "origin", branch, "--force-with-lease"
        ])
    
    def open_mr_in_browser(self):
        """Open MR URL in default browser."""
        if self.mr_url:
            print(f"\n🌐 Opening MR in browser: {self.mr_url}")
            try:
                # macOS
                subprocess.run(["open", self.mr_url], check=False)
            except FileNotFoundError:
                try:
                    # Linux
                    subprocess.run(["xdg-open", self.mr_url], check=False)
                except FileNotFoundError:
                    print(f"   Please open manually: {self.mr_url}")
    
    def execute(self, target_branch: str = "develop"):
        """Execute full rebase workflow."""
        print("=" * 60)
        print("🚀 GitLab MR Rebase Helper")
        print("=" * 60)
        
        # Get current branch
        current_branch = self.get_current_branch()
        print(f"\n📍 Current branch: {current_branch}")
        
        # Fetch latest
        self.fetch_origin()
        
        # Rebase
        self.rebase_branch(target_branch)
        
        # Force push
        self.force_push(current_branch)
        
        print("\n" + "=" * 60)
        print("✅ Rebase complete!")
        print("=" * 60)
        print("\n📋 Next steps:")
        print(f"   1. Go to: {self.mr_url}")
        print("   2. Click 'Merge' button")
        print("   3. Select 'Rebase' or 'Fast-forward merge'")
        print("   4. Click 'Merge'")
        print()
        
        # Open in browser
        self.open_mr_in_browser()


def main():
    parser = argparse.ArgumentParser(
        description="Rebase GitLab Merge Request with clean history"
    )
    parser.add_argument(
        "--mr-url",
        help="Full GitLab MR URL"
    )
    parser.add_argument(
        "--mr",
        type=int,
        help="MR number (if URL not provided)"
    )
    parser.add_argument(
        "--target",
        default="develop",
        help="Target branch to rebase onto (default: develop)"
    )
    
    args = parser.parse_args()
    
    if not args.mr_url and not args.mr:
        parser.error("Either --mr-url or --mr must be provided")
    
    try:
        helper = GitLabRebaseHelper(mr_url=args.mr_url, mr_number=args.mr)
        helper.execute(target_branch=args.target)
    except Exception as e:
        print(f"\n❌ Error: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
