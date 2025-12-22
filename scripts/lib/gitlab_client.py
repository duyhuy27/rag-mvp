"""
GitLab API client for fetching MR and commit details.

Used by Phase 3.5 dashboard to display MR information
and file changes before triggering ingestion.
"""

import os
from typing import List, Dict, Optional
from urllib.parse import quote

import httpx


class GitLabClient:
    """
    Async GitLab API client.
    
    Fetches MR details, commit diffs, and file changes
    to provide context before ingestion.
    """

    def __init__(
        self,
        token: Optional[str] = None,
        base_url: str = "https://gitlab.com",
    ):
        """
        Initialize GitLab API client.

        Args:
            token: GitLab Personal Access Token (glpat-...)
            base_url: GitLab instance URL (default: gitlab.com)
        """
        self.token = token or os.getenv("GITLAB_TOKEN", "")
        self.base_url = base_url.rstrip("/")
        self.headers = {"PRIVATE-TOKEN": self.token} if self.token else {}

    def _extract_project_id(self, repo_url: str) -> str:
        """
        Extract project ID from repo URL.

        Args:
            repo_url: https://gitlab.com/namespace/project.git

        Returns:
            URL-encoded project ID (e.g., "namespace%2Fproject")
        """
        # Remove .git suffix
        url = repo_url.replace(".git", "")
        
        # Extract path after gitlab.com/
        if "gitlab.com/" in url:
            path = url.split("gitlab.com/", 1)[1]
        else:
            # Self-hosted GitLab
            path = url.split("/", 3)[-1]
        
        # URL encode for API
        return quote(path, safe="")

    async def compare_commits(
        self,
        repo_url: str,
        from_sha: str,
        to_sha: str,
        timeout: int = 10,
    ) -> Optional[Dict]:
        """
        Compare two commits and get diff details.

        Args:
            repo_url: Repository URL
            from_sha: Base commit SHA (local/old)
            to_sha: Head commit SHA (remote/new)
            timeout: Request timeout in seconds

        Returns:
            Dict with commits, diffs, stats or None if error
        """
        project_id = self._extract_project_id(repo_url)
        url = f"{self.base_url}/api/v4/projects/{project_id}/repository/compare"
        
        params = {
            "from": from_sha,
            "to": to_sha,
            "straight": True,  # Direct comparison, not merge base
        }

        try:
            async with httpx.AsyncClient(timeout=timeout) as client:
                response = await client.get(
                    url,
                    headers=self.headers,
                    params=params,
                )
                response.raise_for_status()
                return response.json()
        
        except httpx.HTTPStatusError as e:
            if e.response.status_code == 404:
                # Commit not found (may not be pushed yet)
                return None
            raise
        
        except Exception:
            # Network error, timeout, etc.
            return None

    async def find_mr_by_commit(
        self,
        repo_url: str,
        commit_sha: str,
        timeout: int = 10,
    ) -> Optional[Dict]:
        """
        Find MR that contains a specific commit.

        Args:
            repo_url: Repository URL
            commit_sha: Commit SHA to search for
            timeout: Request timeout

        Returns:
            MR dict or None if not found
        """
        project_id = self._extract_project_id(repo_url)
        
        # Search for merged MRs containing this commit
        url = f"{self.base_url}/api/v4/projects/{project_id}/repository/commits/{commit_sha}/merge_requests"

        try:
            async with httpx.AsyncClient(timeout=timeout) as client:
                response = await client.get(
                    url,
                    headers=self.headers,
                )
                response.raise_for_status()
                mrs = response.json()
                
                # Return first merged MR (most relevant)
                for mr in mrs:
                    if mr.get("state") == "merged":
                        return mr
                
                # If no merged, return first one
                return mrs[0] if mrs else None
        
        except Exception:
            return None

    async def get_mr_for_commit(
        self,
        repo_url: str,
        commit_sha: str,
        timeout: int = 10,
    ) -> Optional[Dict]:
        """
        Alias for find_mr_by_commit (Phase 3.5.1 compatibility).
        
        Args:
            repo_url: Repository URL
            commit_sha: Commit SHA to search for
            timeout: Request timeout
            
        Returns:
            MR dict or None if not found
        """
        return await self.find_mr_by_commit(repo_url, commit_sha, timeout)

    async def get_update_details(
        self,
        repo_url: str,
        local_commit: str,
        remote_commit: str,
    ) -> Dict:
        """
        Get full details about an update (commits, files, MR).

        Args:
            repo_url: Repository URL
            local_commit: Current local commit SHA
            remote_commit: New remote commit SHA

        Returns:
            Dict with commits, files, mr_info, stats
        """
        # Compare commits
        compare_data = await self.compare_commits(
            repo_url, local_commit, remote_commit
        )

        if not compare_data:
            return {
                "commits": [],
                "files": [],
                "mr_info": None,
                "stats": {"insertions": 0, "deletions": 0, "total_files": 0},
            }

        # Extract commits
        commits = [
            {
                "sha": c["id"][:12],
                "message": c["title"],
                "author": c["author_name"],
                "date": c["created_at"],
            }
            for c in compare_data.get("commits", [])
        ]

        # Extract file changes
        diffs = compare_data.get("diffs", [])
        files = [
            {
                "path": d["new_path"] or d["old_path"],
                "status": self._get_file_status(d),
                "insertions": d.get("diff", "").count("\n+"),
                "deletions": d.get("diff", "").count("\n-"),
            }
            for d in diffs
        ]

        # Calculate stats
        stats = {
            "insertions": sum(f["insertions"] for f in files),
            "deletions": sum(f["deletions"] for f in files),
            "total_files": len(files),
        }

        # Find related MR (use latest commit)
        mr_info = None
        if commits:
            latest_commit_sha = compare_data["commits"][0]["id"]
            mr_data = await self.find_mr_by_commit(repo_url, latest_commit_sha)
            
            # Transform MR data for Pydantic model
            if mr_data:
                author_data = mr_data.get("author", {})
                mr_info = {
                    "iid": mr_data.get("iid"),
                    "title": mr_data.get("title"),
                    "author": author_data.get("username", "unknown") if isinstance(author_data, dict) else str(author_data),
                    "state": mr_data.get("state"),
                    "web_url": mr_data.get("web_url"),
                }

        return {
            "commits": commits,
            "files": files[:20],  # Limit to first 20 files
            "mr_info": mr_info,
            "stats": stats,
        }

    @staticmethod
    def _get_file_status(diff: Dict) -> str:
        """Determine file change status from diff."""
        if diff.get("new_file"):
            return "NEW"
        elif diff.get("deleted_file"):
            return "DELETED"
        elif diff.get("renamed_file"):
            return "RENAMED"
        else:
            return "MODIFIED"

    async def analyze_multi_mr_context(
        self,
        repo_url: str,
        from_commit: str,
        to_commit: str,
        max_concurrent: int = 10,
    ) -> Dict:
        """
        Analyze updates and build Multi-MR context mapping (Phase 3.5.1).
        
        Fetches all commits in range, maps each to its MR, and builds
        per-file context mapping for accurate metadata injection.
        
        Args:
            repo_url: Repository URL
            from_commit: Base commit SHA (local/old)
            to_commit: Head commit SHA (remote/new)
            max_concurrent: Max concurrent API requests (anti-DDOS)
            
        Returns:
            Dict with mr_map, file_context_map, shared_files, stats
        """
        import asyncio
        
        # Step 1: Get commit comparison data
        compare_data = await self.compare_commits(repo_url, from_commit, to_commit)
        
        if not compare_data or not compare_data.get("commits"):
            return {
                "mr_map": {},
                "file_context_map": {},
                "shared_files": [],
                "total_commits": 0,
                "total_files": 0,
            }
        
        commits = compare_data.get("commits", [])
        diffs = compare_data.get("diffs", [])
        
        # Build file list from diffs
        all_files = {}
        for diff in diffs:
            file_path = diff.get("new_path") or diff.get("old_path")
            if file_path:
                all_files[file_path] = self._get_file_status(diff)
        
        # Step 2: Parallel fetch MR for each commit (with Semaphore)
        semaphore = asyncio.Semaphore(max_concurrent)
        mr_cache: Dict[int, Dict] = {}  # MR iid -> MR data
        commit_to_mr: Dict[str, Optional[int]] = {}  # commit sha -> MR iid
        
        async def fetch_mr_for_commit(commit: Dict) -> None:
            commit_sha = commit.get("id", "")
            async with semaphore:
                mr_data = await self.find_mr_by_commit(repo_url, commit_sha)
                if mr_data:
                    mr_iid = mr_data.get("iid")
                    commit_to_mr[commit_sha] = mr_iid
                    
                    if mr_iid not in mr_cache:
                        author = mr_data.get("author", {})
                        mr_cache[mr_iid] = {
                            "iid": mr_iid,
                            "title": mr_data.get("title", "Unknown"),
                            "author": author.get("username", "unknown") if isinstance(author, dict) else str(author),
                            "web_url": mr_data.get("web_url", ""),
                            "files": set(),
                            "commits": [],
                        }
                    
                    mr_cache[mr_iid]["commits"].append(commit_sha[:12])
                else:
                    commit_to_mr[commit_sha] = None
        
        await asyncio.gather(*[fetch_mr_for_commit(c) for c in commits])
        
        # Step 3: Map files to MRs
        # Due to API limitation, we use diff-level mapping
        # Each file in the diff is associated with ALL MRs that touched it
        
        file_to_mrs: Dict[str, set] = {fp: set() for fp in all_files.keys()}
        
        # For each commit, get its files and associate with its MR
        for commit in commits:
            commit_sha = commit.get("id", "")
            mr_iid = commit_to_mr.get(commit_sha)
            
            if mr_iid:
                # Associate all files in this commit's diff with this MR
                # (simplified: we use the overall diff, not per-commit diff)
                for file_path in all_files.keys():
                    file_to_mrs[file_path].add(mr_iid)
                    mr_cache[mr_iid]["files"].add(file_path)
        
        # Step 4: Build file_context_map
        file_context_map = {}
        shared_files = []
        
        for file_path, mr_iids in file_to_mrs.items():
            contexts = []
            for mr_iid in sorted(mr_iids):
                if mr_iid in mr_cache:
                    mr = mr_cache[mr_iid]
                    contexts.append(f"MR!{mr_iid}: {mr['title']}")
            
            if contexts:
                file_context_map[file_path] = contexts
            
            if len(mr_iids) > 1:
                shared_files.append(file_path)
        
        # Convert sets to lists for JSON serialization
        mr_map = {}
        for mr_iid, mr_data in mr_cache.items():
            mr_map[mr_iid] = {
                **mr_data,
                "files": list(mr_data["files"]),
            }
        
        return {
            "mr_map": mr_map,
            "file_context_map": file_context_map,
            "shared_files": shared_files,
            "total_commits": len(commits),
            "total_files": len(all_files),
        }
