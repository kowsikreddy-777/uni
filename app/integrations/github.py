"""
GitHub integration — mock-ready client.
SOW IT: 'GitHub integration'.
Set GITHUB_TOKEN in .env to activate live mode.
"""
import httpx
from app.core.config import settings
from app.core.logging import logger


class GitHubClient:
    BASE_URL = "https://api.github.com"

    def __init__(self, token: str | None = None):
        self.token = token or getattr(settings, "GITHUB_TOKEN", "")
        self.headers = {
            "Authorization": f"Bearer {self.token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        }

    async def list_repos(self, org: str) -> dict:
        if not self.token:
            return {"mock": True, "repos": [{"name": "sample-repo", "full_name": f"{org}/sample-repo", "open_issues": 3}]}
        async with httpx.AsyncClient() as client:
            resp = await client.get(f"{self.BASE_URL}/orgs/{org}/repos", headers=self.headers)
            resp.raise_for_status()
            return {"repos": resp.json()}

    async def list_issues(self, owner: str, repo: str, state: str = "open") -> dict:
        if not self.token:
            return {"mock": True, "issues": [
                {"number": 1, "title": "Sample bug", "state": "open", "labels": [{"name": "bug"}]},
                {"number": 2, "title": "Feature request", "state": "open", "labels": [{"name": "enhancement"}]},
            ]}
        async with httpx.AsyncClient() as client:
            resp = await client.get(
                f"{self.BASE_URL}/repos/{owner}/{repo}/issues",
                headers=self.headers,
                params={"state": state},
            )
            resp.raise_for_status()
            return {"issues": resp.json()}

    async def create_issue(self, owner: str, repo: str, title: str, body: str = "", labels: list[str] | None = None) -> dict:
        if not self.token:
            return {"mock": True, "issue": {"number": 99, "title": title, "html_url": f"https://github.com/{owner}/{repo}/issues/99"}}
        async with httpx.AsyncClient() as client:
            payload = {"title": title, "body": body}
            if labels:
                payload["labels"] = labels
            resp = await client.post(
                f"{self.BASE_URL}/repos/{owner}/{repo}/issues",
                headers=self.headers,
                json=payload,
            )
            resp.raise_for_status()
            return {"issue": resp.json()}

    async def list_pull_requests(self, owner: str, repo: str, state: str = "open") -> dict:
        if not self.token:
            return {"mock": True, "pull_requests": [
                {"number": 5, "title": "Fix login bug", "state": "open", "user": {"login": "dev1"}},
            ]}
        async with httpx.AsyncClient() as client:
            resp = await client.get(
                f"{self.BASE_URL}/repos/{owner}/{repo}/pulls",
                headers=self.headers,
                params={"state": state},
            )
            resp.raise_for_status()
            return {"pull_requests": resp.json()}

    async def get_commit_activity(self, owner: str, repo: str) -> dict:
        if not self.token:
            return {"mock": True, "weekly_commits": [{"week": "2026-03-10", "total": 12, "additions": 340, "deletions": 45}]}
        async with httpx.AsyncClient() as client:
            resp = await client.get(
                f"{self.BASE_URL}/repos/{owner}/{repo}/stats/commit_activity",
                headers=self.headers,
            )
            resp.raise_for_status()
            return {"weekly_commits": resp.json()}
