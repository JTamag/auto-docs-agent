import pytest

from context_check import evaluate_pr_context, is_trivial_text
from conftest import make_pr


@pytest.mark.parametrize("text", ["", "   ", "fixes", "Fix.", "wip update", "small change here"])
def test_trivial_descriptions(text):
    assert is_trivial_text(text)


@pytest.mark.parametrize("text", [
    "Adds caching to the progress endpoint to cut response times.",
    "Refactor the scheduler so jobs retry with exponential backoff.",
])
def test_substantive_descriptions(text):
    assert not is_trivial_text(text)


def test_good_description_passes():
    passed, reason, questions = evaluate_pr_context(make_pr())
    assert passed
    assert questions == []
    assert "description" in reason.lower()


def test_trivial_description_passes_when_comments_explain_the_change():
    comment = {"type": "conversation", "author": "rev",
               "body": "We cache per course because recomputing progress on every request was too slow."}
    passed, reason, questions = evaluate_pr_context(make_pr(description="fixes", comments=[comment]))
    assert passed
    assert questions == []
    assert "comments" in reason.lower()


def test_short_comments_do_not_count_as_context():
    comment = {"type": "conversation", "author": "rev", "body": "LGTM, thanks!"}
    passed, _, questions = evaluate_pr_context(make_pr(description="fixes", comments=[comment]))
    assert not passed
    assert len(questions) == 3


def test_low_context_pr_gets_questions_naming_the_changed_code_files():
    passed, reason, questions = evaluate_pr_context(make_pr(description="fixes"))
    assert not passed
    assert "missing or trivial" in reason
    assert len(questions) == 3
    assert "app/progress.py" in questions[0]
    assert "poetry.lock" not in questions[0]  # ignored noise files are not asked about


def test_low_context_pr_without_files_asks_for_the_objective():
    passed, _, questions = evaluate_pr_context(make_pr(description="", files=[]))
    assert not passed
    assert questions[0] == "What was the primary objective of this PR?"
