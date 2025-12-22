"""
Remote Sensor Module.

Async service for checking repository remote status without cloning.
Uses `git ls-remote` to fetch latest commit hash from remote repository.

Key Features:
- No cloning required (fast & bandwidth-efficient)
- Async batch processing for multiple repos
- Timeout handling (5s per repo)
- Error isolation (one repo failure doesn't crash others)
"""

import asyncio
import logging
import re
from typing import Optional

logger = logging.getLogger(__name__)

# Timeout for git ls-remote command (seconds)
GIT_LS_REMOTE_TIMEOUT = 5


async def check_remote_commit(
    repo_url: str,
    branch: str,
    timeout: int = GIT_LS_REMOTE_TIMEOUT,
) -> Optional[str]:
    """
    Get remote commit hash via git ls-remote.
    
    Executes: git ls-remote {repo_url} refs/heads/{branch}
    Parses output: <commit_hash>\\trefs/heads/<branch>
    
    Args:
        repo_url: Repository URL (HTTPS or SSH).
        branch: Branch name to check.
        timeout: Command timeout in seconds (default: 5s).
    
    Returns:
        Commit hash (40 chars) if successful, None if error/timeout.
    
    Example:
        >>> await check_remote_commit("https://github.com/user/repo.git", "main")
        "abc123def456789..."
    """
    try:
        # Build command
        ref = f"refs/heads/{branch}"
        cmd = ["git", "ls-remote", repo_url, ref]
        
        logger.debug("Running: %s", " ".join(cmd))
        
        # Execute async subprocess with timeout
        process = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        
        # Wait with timeout
        try:
            stdout, stderr = await asyncio.wait_for(
                process.communicate(),
                timeout=timeout,
            )
        except asyncio.TimeoutError:
            # Kill process on timeout
            try:
                process.kill()
                await process.wait()
            except Exception:
                pass
            
            logger.warning(
                "Timeout checking remote for %s (branch: %s)",
                repo_url,
                branch,
            )
            return None
        
        # Check return code
        if process.returncode != 0:
            error_msg = stderr.decode("utf-8", errors="replace").strip()
            logger.warning(
                "Failed to check remote for %s: %s",
                repo_url,
                error_msg,
            )
            return None
        
        # Parse output: <commit_hash>\trefs/heads/<branch>
        output = stdout.decode("utf-8", errors="replace").strip()
        
        if not output:
            logger.warning(
                "Branch '%s' not found in remote %s",
                branch,
                repo_url,
            )
            return None
        
        # Extract commit hash (first field before tab)
        match = re.match(r"^([0-9a-f]{40})\s+", output)
        if not match:
            logger.warning(
                "Unexpected git ls-remote output: %s",
                output,
            )
            return None
        
        commit_hash = match.group(1)
        logger.debug(
            "Remote commit for %s (branch: %s): %s",
            repo_url,
            branch,
            commit_hash[:8],
        )
        
        return commit_hash
    
    except Exception as e:
        logger.error(
            "Error checking remote for %s (branch: %s): %s",
            repo_url,
            branch,
            str(e),
        )
        return None


async def check_multiple_repos(
    repos: list[tuple[str, str]],
    timeout: int = GIT_LS_REMOTE_TIMEOUT,
) -> dict[tuple[str, str], Optional[str]]:
    """
    Check multiple repositories concurrently.
    
    Uses asyncio.gather() with error isolation.
    If one repo fails/timeouts, others continue normally.
    
    Args:
        repos: List of (repo_url, branch) tuples.
        timeout: Timeout per repo (default: 5s).
    
    Returns:
        Dict mapping (repo_url, branch) -> commit_hash (or None if error).
    
    Example:
        >>> repos = [
        ...     ("https://github.com/user/repo1.git", "main"),
        ...     ("https://github.com/user/repo2.git", "develop"),
        ... ]
        >>> results = await check_multiple_repos(repos)
        >>> results
        {
            ("https://github.com/user/repo1.git", "main"): "abc123...",
            ("https://github.com/user/repo2.git", "develop"): None,
        }
    """
    logger.info("Checking %d repositories concurrently", len(repos))
    
    # Create tasks
    tasks = [
        check_remote_commit(repo_url, branch, timeout)
        for repo_url, branch in repos
    ]
    
    # Gather with exception handling
    results = await asyncio.gather(*tasks, return_exceptions=True)
    
    # Map results to repo keys
    repo_commits = {}
    for (repo_url, branch), result in zip(repos, results):
        if isinstance(result, Exception):
            logger.error(
                "Exception checking %s (branch: %s): %s",
                repo_url,
                branch,
                str(result),
            )
            repo_commits[(repo_url, branch)] = None
        else:
            repo_commits[(repo_url, branch)] = result
    
    success_count = sum(1 for v in repo_commits.values() if v is not None)
    logger.info(
        "Checked %d repos: %d successful, %d failed/timeout",
        len(repos),
        success_count,
        len(repos) - success_count,
    )
    
    return repo_commits


def extract_repo_name(repo_url: str) -> str:
    """
    Extract repository name from URL.
    
    Examples:
        "https://gitlab.com/user/repo.git" -> "repo"
        "git@gitlab.com:user/repo.git" -> "repo"
        "https://gitlab.company.com/group/subgroup/project.git" -> "project"
    
    Args:
        repo_url: Repository URL.
    
    Returns:
        Repository name (last path segment without .git).
    """
    # Remove .git suffix
    url = repo_url.rstrip("/")
    if url.endswith(".git"):
        url = url[:-4]
    
    # Extract last path segment
    # Handle both HTTPS and SSH URLs
    if "://" in url:
        # HTTPS: https://gitlab.com/user/repo
        path = url.split("/")[-1]
    elif "@" in url:
        # SSH: git@gitlab.com:user/repo
        path = url.split(":")[-1].split("/")[-1]
    else:
        # Fallback
        path = url.split("/")[-1]
    
    return path
