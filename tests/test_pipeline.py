"""Generation and end-to-end pipeline tests, with GitHub and Gemini replaced by fakes."""
import json

import generate
import main
from conftest import make_pr


class FakeInteractions:
    def __init__(self, output_text):
        self.output_text = output_text
        self.calls = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        return type("Interaction", (), {"output_text": self.output_text})()


def fake_client(monkeypatch, output_text="# [Technical Doc]: ..."):
    interactions = FakeInteractions(output_text)
    monkeypatch.setattr(generate.genai, "Client", lambda: type("Client", (), {"interactions": interactions})())
    return interactions


def test_prompt_contains_pr_context_but_not_noise_diffs(monkeypatch):
    interactions = fake_client(monkeypatch, output_text="doc body")
    comment = {"type": "code_review", "author": "rev", "body": "Keep the TTL at five minutes."}

    result = generate.generate_technical_doc(make_pr(comments=[comment]))

    assert result == "doc body"
    sent = interactions.calls[0]
    prompt = sent["input"]
    assert "feat: add progress endpoint" in prompt
    assert "Adds an endpoint that returns learner progress per course." in prompt
    assert "[CODE_REVIEW] rev: Keep the TTL at five minutes." in prompt
    assert "+def progress(): ..." in prompt
    assert "poetry.lock (Noise/lockfile - diff ignored)" in prompt
    assert sent["model"] == generate.MODEL == "gemini-3.5-flash-lite"
    assert sent["system_instruction"] == generate.SYSTEM_INSTRUCTION
    assert "NEVER include API keys" in sent["system_instruction"]


def test_low_context_pr_gets_a_clarification_request_and_no_llm_call(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "fetch_pr", lambda repo, pr_number: make_pr(description="fixes"))
    called = []
    monkeypatch.setattr(main, "generate_technical_doc", lambda pr: called.append(pr) or "doc")

    assert main.run_pipeline("owner/repo", 7, output_dir=str(tmp_path)) == 0

    assert called == []
    request = (tmp_path / "pr-7-clarification.md").read_text(encoding="utf-8")
    assert "Questions for the Author" in request
    assert "app/progress.py" in request
    assert not (tmp_path / "pr-7.md").exists()
    log = [json.loads(line) for line in (tmp_path / "run_log.jsonl").read_text(encoding="utf-8").splitlines()]
    assert log[-1]["passed_context_check"] is False
    assert log[-1]["questions_count"] == 3


def test_good_pr_produces_a_draft_doc_marked_for_review(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "fetch_pr", lambda repo, pr_number: make_pr())
    monkeypatch.setattr(main, "generate_technical_doc", lambda pr: "# [Technical Doc]: feat: add progress endpoint")

    assert main.run_pipeline("owner/repo", 7, output_dir=str(tmp_path)) == 0

    doc = (tmp_path / "pr-7.md").read_text(encoding="utf-8")
    assert "Draft (Needs Human Review)" in doc
    assert doc.rstrip().endswith("# [Technical Doc]: feat: add progress endpoint")
    log = [json.loads(line) for line in (tmp_path / "run_log.jsonl").read_text(encoding="utf-8").splitlines()]
    assert log[-1]["passed_context_check"] is True


def test_ingestion_failure_returns_an_error_and_writes_nothing(tmp_path, monkeypatch):
    def fail(repo, pr_number):
        raise ValueError("PR #7 not found")
    monkeypatch.setattr(main, "fetch_pr", fail)

    assert main.run_pipeline("owner/repo", 7, output_dir=str(tmp_path)) == 1
    assert list(tmp_path.iterdir()) == []


def test_generation_failure_returns_an_error_and_writes_no_doc(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "fetch_pr", lambda repo, pr_number: make_pr())

    def fail(pr):
        raise RuntimeError("model unavailable")
    monkeypatch.setattr(main, "generate_technical_doc", fail)

    assert main.run_pipeline("owner/repo", 7, output_dir=str(tmp_path)) == 1
    assert not (tmp_path / "pr-7.md").exists()
