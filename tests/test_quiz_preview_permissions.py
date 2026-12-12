"""待复核预览与考生答案边界的回归测试，不启动服务、不访问模型。"""
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "shared/ai-sale-suite/backend"))

from app import deps  # noqa: E402
from app.models.chat import Quiz  # noqa: E402
from app.models.database import get_db  # noqa: E402
from app.routers import quiz  # noqa: E402


@pytest.fixture
def requests(monkeypatch):
    paper = SimpleNamespace(
        id=3, title="商品知识考核 #3", category="product_knowledge", question_count=1,
        questions_json=[{"id": 1, "question": "合成题", "category": "product_knowledge",
                         "difficulty": "easy", "reference_answer": "仅复核可见",
                         "options": ["选项甲", "选项乙"], "scoring_points": ["要点"],
                         "source_knowledge_id": 9}],
        source_refs=[{"knowledge_id": 9, "source_ref": None}], status="generated",
        review_status="pending_review", reviewed_by=None, reviewed_at=None,
        product_code="DEMO-TEA-01", generation_mode="llm", created_at=None,
    )
    attempt = SimpleNamespace(
        id=1, owner_user_id=7, quiz_id=3, salesperson="合成考生",
        user_answers_json=None, ai_evaluation_json=None, ai_total_score=None,
        human_score=None, human_feedback=None, status="answering",
        created_at=None, submitted_at=None, graded_at=None,
    )
    db = Mock()
    db.query.side_effect = lambda model: Mock(filter=Mock(return_value=Mock(
        first=Mock(return_value=paper if model is Quiz else attempt))))
    actor = SimpleNamespace(id=7, permissions={"quiz.take"})
    monkeypatch.setattr(deps, "has_permission", lambda db, user, name: name in user.permissions)
    monkeypatch.setattr(quiz, "has_permission", lambda db, user, name: name in user.permissions)
    app = FastAPI()
    app.include_router(quiz.router)
    app.dependency_overrides[get_db] = lambda: db

    def test_identity(_=Depends(get_db)):
        return actor

    app.dependency_overrides[deps.get_current_user] = test_identity
    with TestClient(app) as client:
        yield client, actor, paper, attempt, db


@pytest.mark.parametrize("permission", ["quiz.manage", "assessment.review"])
def test_reviewers_can_preview_saved_details(requests, permission):
    client, actor, paper, _, db = requests
    actor.permissions = {permission}
    response = client.get("/api/quiz/3")
    assert response.status_code == 200
    body = response.json()
    assert body["review_status"] == "pending_review"
    assert body["questions"] == paper.questions_json
    assert body["source_refs"] == paper.source_refs
    db.commit.assert_not_called()


@pytest.mark.parametrize("status", ["pending_review", "rejected"])
def test_candidate_cannot_preview_or_start_unapproved_quiz(requests, status):
    client, _, paper, _, db = requests
    paper.review_status = status
    assert client.get("/api/quiz/3").status_code == 403
    assert client.post("/api/quiz/3/start", json={}).status_code == 409
    db.add.assert_not_called()


@pytest.mark.parametrize("status", ["approved", None])
def test_candidate_detail_never_returns_saved_answers_or_sources(requests, status):
    client, _, paper, _, _ = requests
    paper.review_status = status
    response = client.get("/api/quiz/3")
    assert response.status_code == 200
    assert response.json()["source_refs"] is None
    assert set(response.json()["questions"][0]) == {"id", "question", "category", "difficulty"}


def test_candidate_attempt_cannot_reveal_answers_before_submission(requests):
    client, _, paper, attempt, _ = requests
    paper.review_status = "approved"
    assert "reference_answer" not in client.get("/api/quiz/attempt/1").json()["questions"][0]
    attempt.status = "submitted"
    assert client.get("/api/quiz/attempt/1").json()["questions"] == paper.questions_json
