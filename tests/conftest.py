import pytest


@pytest.fixture(autouse=True)
def no_credentials(monkeypatch):
    """Tests never use real tokens, even if a local .env set them."""
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)


def make_pr(description="Adds an endpoint that returns learner progress per course.", comments=None, files=None):
    """A PR dict in the shape produced by ingest.fetch_pr."""
    return {
        "repo": "owner/repo",
        "pr_number": 7,
        "url": "https://github.com/owner/repo/pull/7",
        "title": "feat: add progress endpoint",
        "author": "dev",
        "state": "closed",
        "is_merged": True,
        "merged_at": "2026-11-05T10:00:00Z",
        "base_branch": "main",
        "head_branch": "feat/progress",
        "description": description,
        "files": files if files is not None else [
            {"filename": "app/progress.py", "status": "added", "additions": 40, "deletions": 0,
             "is_ignored": False, "patch": "+def progress(): ..."},
            {"filename": "poetry.lock", "status": "modified", "additions": 300, "deletions": 120,
             "is_ignored": True, "patch": None},
        ],
        "comments": comments if comments is not None else [],
    }
