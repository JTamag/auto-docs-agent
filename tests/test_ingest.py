import pytest

import ingest


@pytest.mark.parametrize("filename", [
    "poetry.lock", "frontend/package-lock.json", "Cargo.lock", "go.sum",
    "static/app.min.js", "static/site.min.css", "static/app.js.map",
])
def test_noise_files_are_ignored(filename):
    assert ingest.is_noise_file(filename)


@pytest.mark.parametrize("filename", ["app/main.py", "package.json", "README.md", "lockfile.py"])
def test_source_files_are_kept(filename):
    assert not ingest.is_noise_file(filename)


def test_headers_include_token_only_when_given(monkeypatch):
    assert "Authorization" not in ingest.get_headers()
    assert ingest.get_headers("abc")["Authorization"] == "Bearer abc"
    monkeypatch.setenv("GITHUB_TOKEN", "from-env")
    assert ingest.get_headers()["Authorization"] == "Bearer from-env"


class FakeResponse:
    def __init__(self, payload, status_code=200, text=""):
        self._payload = payload
        self.status_code = status_code
        self.text = text

    def json(self):
        return self._payload

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")


def fake_github(responses):
    """requests.get replacement that serves canned responses by URL suffix."""
    calls = []

    def get(url, headers=None):
        calls.append(url)
        for suffix, response in responses.items():
            if url.endswith(suffix):
                return response
        raise AssertionError(f"unexpected URL {url}")

    return get, calls


def test_fetch_pr_builds_the_pr_context(monkeypatch):
    get, calls = fake_github({
        "/pulls/3": FakeResponse({
            "html_url": "https://github.com/o/r/pull/3", "title": "feat: cache", "user": {"login": "dev"},
            "state": "closed", "merged": True, "merged_at": "2026-11-05T10:00:00Z",
            "base": {"ref": "main"}, "head": {"ref": "feat/cache"}, "body": "  Adds caching.  ",
        }),
        "/pulls/3/files": FakeResponse([
            {"filename": "app/cache.py", "status": "added", "additions": 10, "deletions": 0, "patch": "+cache = {}"},
            {"filename": "poetry.lock", "status": "modified", "additions": 200, "deletions": 50, "patch": "huge"},
        ]),
        "/issues/3/comments": FakeResponse([{"user": {"login": "rev"}, "body": " Why not Redis? ", "created_at": "t1"}]),
        "/pulls/3/comments": FakeResponse([{"user": {"login": "dev"}, "path": "app/cache.py", "line": 4,
                                            "body": "In-memory is enough for now.", "created_at": "t2"}]),
    })
    monkeypatch.setattr(ingest.requests, "get", get)

    pr = ingest.fetch_pr("o/r", 3)

    assert len(calls) == 4
    assert pr["title"] == "feat: cache"
    assert pr["description"] == "Adds caching."
    assert pr["is_merged"] is True
    assert pr["files"][0]["patch"] == "+cache = {}"
    assert pr["files"][1]["is_ignored"] is True
    assert pr["files"][1]["patch"] is None  # noise diffs are never passed on
    assert [c["type"] for c in pr["comments"]] == ["conversation", "code_review"]
    assert pr["comments"][0]["body"] == "Why not Redis?"
    assert pr["comments"][1]["path"] == "app/cache.py"


def test_fetch_pr_reports_missing_pr(monkeypatch):
    get, _ = fake_github({"/pulls/99": FakeResponse({}, status_code=404)})
    monkeypatch.setattr(ingest.requests, "get", get)
    with pytest.raises(ValueError, match="not found"):
        ingest.fetch_pr("o/r", 99)


def test_fetch_pr_reports_rate_limit(monkeypatch):
    get, _ = fake_github({"/pulls/5": FakeResponse({}, status_code=403, text="API rate limit exceeded")})
    monkeypatch.setattr(ingest.requests, "get", get)
    with pytest.raises(PermissionError, match="rate limit"):
        ingest.fetch_pr("o/r", 5)
