# -*- coding: utf-8 -*-
"""
AI 考核 API
出题 → 答题 → AI评判 → 人工评测
"""
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session as DBSession
from sqlalchemy import desc, func
from typing import List, Optional
from pydantic import BaseModel, Field, ValidationError
from datetime import datetime

from app.models.database import get_db
from app.deps import require_permission, require_any_permission
from app.models.user import User
from app.services.rbac import has_permission, record_audit
from app.models.chat import Quiz, QuizAttempt
from app.models.catalog import Product
from app.services.quiz import (
    generate_quiz_questions, ai_grade_answers, quiz_generation_mode, _load_knowledge_sources,
)

router = APIRouter(prefix="/api/quiz", tags=["quiz"])


# ==================== 请求/响应模型 ====================

class GenerateQuizRequest(BaseModel):
    category: str = Field("sales", description="考核分类")
    count: int = Field(10, ge=1, le=20, description="题目数量")
    title: Optional[str] = Field(None, description="试卷标题（可选）")
    # Stage 10A：商品知识分类必须关联真实共享商品；其余分类可选。
    product_code: Optional[str] = Field(None, max_length=64, description="商品编码（product_knowledge 分类必填）")


class QuizReviewRequest(BaseModel):
    """Stage 10A：试卷人工复核决定；批准前禁止作答（历史NULL试卷兼容放行）。"""
    decision: str = Field(..., pattern="^(approved|rejected)$")
    comment: str = Field("", max_length=1000, description="复核意见（可选）")


class AnswerItem(BaseModel):
    question_id: int = Field(gt=0)
    answer: str = Field(min_length=1, max_length=10000)


class SubmitAnswersRequest(BaseModel):
    answers: List[AnswerItem] = Field(..., min_length=1, max_length=20)


class EvaluationItem(BaseModel):
    """模型输出必须逐题完整且分数有限，校验成功后才允许落库。"""
    question_id: int = Field(gt=0)
    score: float = Field(ge=0, le=10, allow_inf_nan=False)
    feedback: str = Field(min_length=1)
    is_reasonable: bool


class StartAttemptRequest(BaseModel):
    salesperson: str = Field(default="", max_length=100)


class HumanReviewRequest(BaseModel):
    human_score: float = Field(..., ge=0, le=100, description="人工总分 0-100")
    human_feedback: str = Field("", description="人工评语")


# ==================== API 端点 ====================

def _require_attempt_access(db: DBSession, attempt: QuizAttempt, user: User) -> None:
    """作答归属校验：本人或持有考核复核权限者可访问；历史匿名记录(NULL)仅复核者可见。

    默认拒绝（fail-closed）：无法确认归属时返回403，不向普通销售暴露他人作答。
    """
    if has_permission(db, user, "assessment.review"):
        return
    if attempt.owner_user_id is not None and attempt.owner_user_id == user.id:
        return
    raise HTTPException(status_code=403, detail={"code": 40300, "message": "无权访问该作答记录"})


def _candidate_questions(quiz: Quiz) -> list[dict]:
    """只返回作答所需字段，默认排除答案、评分标准及知识来源等存储元数据。"""
    fields = ("id", "question", "category", "difficulty")
    return [{field: question[field] for field in fields if field in question}
            for question in quiz.questions_json]


@router.post("/generate")
def generate_quiz(req: GenerateQuizRequest, db: DBSession = Depends(get_db),
                  actor: User = Depends(require_permission("quiz.manage"))):
    """AI 生成考核试卷。

    Stage 10A：出题依据只读 04 已审核发布知识（published+is_verified），
    product_knowledge 分类必须关联真实商品；新试卷一律 pending_review，
    经人工批准后才进入正式题库（允许作答）。生成方式显式记录 llm/offline-template。
    """
    product = None
    if req.category == "product_knowledge" and not req.product_code:
        raise HTTPException(status_code=422, detail="商品知识分类必须提供 product_code 关联真实商品")
    if req.product_code:
        product = db.query(Product).filter(Product.product_code == req.product_code).first()
        if not product:
            raise HTTPException(status_code=404, detail="Product 不存在")
    try:
        questions = generate_quiz_questions(db, category=req.category, count=req.count,
                                            product_id=product.id if product else None)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"出题失败: {str(e)}")

    cat_labels = {
        "sales": "销售话术", "objection": "异议处理",
        "closing": "成交转化", "course": "课程咨询", "followup": "客户跟进",
        "product_knowledge": "商品知识",
    }
    title = req.title or f"{cat_labels.get(req.category, '销售')}\u8003\u6838 #{db.query(func.count(Quiz.id)).scalar() + 1}"

    # 来源清单与出题使用同一过滤/排序，逐条固化知识ID与source_ref，保证试卷可追溯。
    sources = _load_knowledge_sources(db, req.category, product_id=product.id if product else None)
    source_refs = [{
        "knowledge_id": a.id, "title": a.scene, "source_ref": a.source_ref,
        "product_id": a.product_id, "sku_id": a.sku_id,
        "scene_category": a.scene_category, "version": a.version,
    } for a in sources]

    quiz = Quiz(
        title=title,
        category=req.category,
        questions_json=questions,
        question_count=len(questions),
        status="generated",
        review_status="pending_review",
        product_code=product.product_code if product else None,
        source_refs=source_refs,
        generation_mode=quiz_generation_mode(),
    )
    db.add(quiz)
    db.flush()
    record_audit(db, actor.id, "quiz.generate", "quiz", quiz.id,
                 detail=f"{req.category}|{quiz.product_code or '-'}|{quiz.generation_mode}")
    db.commit()
    db.refresh(quiz)

    return {
        "id": quiz.id,
        "title": quiz.title,
        "category": quiz.category,
        "question_count": quiz.question_count,
        "questions": questions,
        "review_status": quiz.review_status,
        "product_code": quiz.product_code,
        "generation_mode": quiz.generation_mode,
    }


@router.post("/{quiz_id}/review")
def review_quiz(quiz_id: int, req: QuizReviewRequest, db: DBSession = Depends(get_db),
                actor: User = Depends(require_permission("quiz.manage"))):
    """Stage 10A：试卷人工复核（批准/拒绝），审核人与时间留痕。

    pending_review/rejected 可复核（支持拒绝后重新审核）；approved 重复复核返回409。
    历史试卷（review_status=NULL）不属于新治理流程，返回409提示无需复核。
    """
    quiz = db.query(Quiz).filter(Quiz.id == quiz_id).first()
    if not quiz:
        raise HTTPException(status_code=404, detail="试卷不存在")
    if quiz.review_status not in ("pending_review", "rejected"):
        raise HTTPException(status_code=409, detail="当前试卷状态不允许复核（已批准或历史试卷）")
    quiz.review_status = req.decision
    quiz.reviewed_by = actor.username
    quiz.reviewed_at = datetime.utcnow()
    record_audit(db, actor.id, "quiz.review", "quiz", quiz_id,
                 detail=f"{req.decision}|{req.comment[:200]}")
    db.commit()
    return {
        "id": quiz.id,
        "review_status": quiz.review_status,
        "reviewed_by": quiz.reviewed_by,
        "reviewed_at": quiz.reviewed_at.isoformat() if quiz.reviewed_at else None,
    }


@router.get("/list")
def list_quizzes(
    category: Optional[str] = Query(None),
    product_code: Optional[str] = Query(None, max_length=64),
    review_status: Optional[str] = Query(None, pattern="^(pending_review|approved|rejected)$"),
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    db: DBSession = Depends(get_db),
    _: User = Depends(require_any_permission("quiz.take", "quiz.manage", "assessment.review")),
):
    """获取考核列表（Stage 10A：支持按商品编码与复核状态过滤）"""
    q = db.query(Quiz)
    if category:
        q = q.filter(Quiz.category == category)
    if product_code:
        q = q.filter(Quiz.product_code == product_code)
    if review_status:
        q = q.filter(Quiz.review_status == review_status)
    total = q.count()
    items = q.order_by(desc(Quiz.created_at)).offset(skip).limit(limit).all()

    result = []
    for quiz in items:
        attempt_count = db.query(func.count(QuizAttempt.id)).filter(
            QuizAttempt.quiz_id == quiz.id
        ).scalar()
        result.append({
            "id": quiz.id,
            "title": quiz.title,
            "category": quiz.category,
            "question_count": quiz.question_count,
            "status": quiz.status,
            "attempt_count": attempt_count,
            "review_status": quiz.review_status,
            "product_code": quiz.product_code,
            "generation_mode": quiz.generation_mode,
            "created_at": quiz.created_at.isoformat() if quiz.created_at else None,
        })

    return {"total": total, "items": result}


@router.get("/{quiz_id}")
def get_quiz(quiz_id: int, db: DBSession = Depends(get_db),
             actor: User = Depends(require_any_permission("quiz.take", "quiz.manage", "assessment.review"))):
    """复核者可读完整草稿；考生只能读取可作答试卷的公开题目。"""
    quiz = db.query(Quiz).filter(Quiz.id == quiz_id).first()
    if not quiz:
        raise HTTPException(status_code=404, detail="试卷不存在")
    can_preview = has_permission(db, actor, "quiz.manage") or has_permission(db, actor, "assessment.review")
    if not can_preview and quiz.review_status in ("pending_review", "rejected"):
        raise HTTPException(status_code=403, detail="试卷未经人工审核批准，不可查看题目")

    return {
        "id": quiz.id,
        "title": quiz.title,
        "category": quiz.category,
        "question_count": quiz.question_count,
        "questions": quiz.questions_json if can_preview else _candidate_questions(quiz),
        "status": quiz.status,
        "review_status": quiz.review_status,
        "reviewed_by": quiz.reviewed_by,
        "reviewed_at": quiz.reviewed_at.isoformat() if quiz.reviewed_at else None,
        "product_code": quiz.product_code,
        "source_refs": quiz.source_refs if can_preview else None,
        "generation_mode": quiz.generation_mode,
        "created_at": quiz.created_at.isoformat() if quiz.created_at else None,
    }


@router.delete("/{quiz_id}")
def delete_quiz(quiz_id: int, db: DBSession = Depends(get_db),
                actor: User = Depends(require_permission("quiz.manage"))):
    """删除试卷及其所有作答记录"""
    quiz = db.query(Quiz).filter(Quiz.id == quiz_id).first()
    if not quiz:
        raise HTTPException(status_code=404, detail="试卷不存在")

    db.query(QuizAttempt).filter(QuizAttempt.quiz_id == quiz_id).delete()
    db.delete(quiz)
    record_audit(db, actor.id, "quiz.delete", "quiz", quiz_id)
    db.commit()

    return {"message": "删除成功", "id": quiz_id}


@router.post("/{quiz_id}/start")
def start_attempt(quiz_id: int, req: StartAttemptRequest = StartAttemptRequest(), db: DBSession = Depends(get_db),
                  actor: User = Depends(require_permission("quiz.take"))):
    """开始作答 - 创建一条作答记录"""
    quiz = db.query(Quiz).filter(Quiz.id == quiz_id).first()
    if not quiz:
        raise HTTPException(status_code=404, detail="试卷不存在")
    # Stage 10A：未经人工批准的新试卷禁止作答；NULL=历史试卷兼容放行。
    if quiz.review_status in ("pending_review", "rejected"):
        raise HTTPException(status_code=409, detail="试卷未经人工审核批准，禁止作答")

    attempt = QuizAttempt(
        quiz_id=quiz_id,
        salesperson=req.salesperson.strip(),
        # 归属由服务端取自JWT，不接受客户端指定；salesperson 仅作展示名。
        owner_user_id=actor.id,
        status="answering",
    )
    db.add(attempt)
    db.commit()
    db.refresh(attempt)

    return {
        "attempt_id": attempt.id,
        "quiz_id": quiz_id,
        "status": "answering",
    }


@router.post("/attempt/{attempt_id}/submit")
def submit_answers(
    attempt_id: int,
    req: SubmitAnswersRequest,
    db: DBSession = Depends(get_db),
    actor: User = Depends(require_permission("quiz.take")),
):
    """提交答案"""
    attempt = db.query(QuizAttempt).filter(QuizAttempt.id == attempt_id).first()
    if not attempt:
        raise HTTPException(status_code=404, detail="作答记录不存在")
    _require_attempt_access(db, attempt, actor)
    if attempt.status not in ("answering",):
        raise HTTPException(status_code=400, detail="当前状态不允许提交答案")

    quiz = db.get(Quiz, attempt.quiz_id)
    expected = {question["id"] for question in quiz.questions_json}
    received = [answer.question_id for answer in req.answers]
    if len(received) != len(set(received)) or set(received) != expected:
        raise HTTPException(status_code=422, detail="答案必须覆盖全部题目且题号不可重复")
    if any(not answer.answer.strip() for answer in req.answers):
        raise HTTPException(status_code=422, detail="答案不可为空白")
    attempt.user_answers_json = [answer.model_dump() for answer in req.answers]
    attempt.status = "submitted"
    attempt.submitted_at = datetime.utcnow()
    db.commit()

    return {"message": "答案已提交", "attempt_id": attempt_id, "status": "submitted"}


@router.post("/attempt/{attempt_id}/ai-grade")
def ai_grade(attempt_id: int, db: DBSession = Depends(get_db),
             actor: User = Depends(require_permission("quiz.take"))):
    """AI 评判答案"""
    attempt = db.query(QuizAttempt).filter(QuizAttempt.id == attempt_id).first()
    if not attempt:
        raise HTTPException(status_code=404, detail="作答记录不存在")
    _require_attempt_access(db, attempt, actor)
    if attempt.status not in ("submitted",):
        raise HTTPException(status_code=400, detail="请先提交答案")

    quiz = db.query(Quiz).filter(Quiz.id == attempt.quiz_id).first()
    if not quiz:
        raise HTTPException(status_code=404, detail="试卷不存在")

    try:
        evaluations = ai_grade_answers(quiz.questions_json, attempt.user_answers_json)
        evaluations = [EvaluationItem.model_validate(item).model_dump() for item in evaluations]
        expected = {question["id"] for question in quiz.questions_json}
        received = [item["question_id"] for item in evaluations]
        if len(received) != len(set(received)) or set(received) != expected:
            raise ValueError("评分必须覆盖全部题目且题号不可重复")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"AI 评判失败: {str(e)}")

    scores = [e.get("score", 0) for e in evaluations]
    total = round(sum(scores) / len(scores) * 10, 1) if scores else 0

    attempt.ai_evaluation_json = evaluations
    attempt.ai_total_score = total
    attempt.status = "ai_graded"
    attempt.graded_at = datetime.utcnow()
    db.commit()

    return {
        "attempt_id": attempt_id,
        "evaluations": evaluations,
        "ai_total_score": total,
        "status": "ai_graded",
    }


@router.put("/attempt/{attempt_id}/human-review")
def human_review(
    attempt_id: int,
    req: HumanReviewRequest,
    db: DBSession = Depends(get_db),
    actor: User = Depends(require_permission("assessment.review")),
):
    """人工评测"""
    attempt = db.query(QuizAttempt).filter(QuizAttempt.id == attempt_id).first()
    if not attempt:
        raise HTTPException(status_code=404, detail="作答记录不存在")

    # 人工可以在模型不可用时直接复核已提交答案，但不能评审未提交作答。
    if attempt.status not in ("submitted", "ai_graded", "human_reviewed"):
        raise HTTPException(status_code=409, detail="请先提交答案再人工复核")
    attempt.human_score = req.human_score
    attempt.human_feedback = req.human_feedback
    attempt.status = "human_reviewed"
    record_audit(db, actor.id, "quiz.human_review", "quiz_attempt", attempt_id, detail=str(req.human_score))
    db.commit()

    return {
        "attempt_id": attempt_id,
        "human_score": req.human_score,
        "status": "human_reviewed",
    }


@router.get("/attempt/{attempt_id}")
def get_attempt(attempt_id: int, db: DBSession = Depends(get_db),
                actor: User = Depends(require_any_permission("quiz.take", "assessment.review"))):
    """获取作答详情"""
    attempt = db.query(QuizAttempt).filter(QuizAttempt.id == attempt_id).first()
    if not attempt:
        raise HTTPException(status_code=404, detail="作答记录不存在")
    _require_attempt_access(db, attempt, actor)

    quiz = db.query(Quiz).filter(Quiz.id == attempt.quiz_id).first()
    # 历史作答入口也不能让考生提前查看参考答案；已提交结果保持原有展示。
    questions = []
    if quiz:
        if (has_permission(db, actor, "assessment.review") or
                (attempt.status != "answering" and quiz.review_status not in ("pending_review", "rejected"))):
            questions = quiz.questions_json
        else:
            questions = _candidate_questions(quiz)

    return {
        "id": attempt.id,
        "quiz_id": attempt.quiz_id,
        "salesperson": attempt.salesperson,
        "quiz_title": quiz.title if quiz else None,
        "questions": questions,
        "user_answers": attempt.user_answers_json,
        "ai_evaluation": attempt.ai_evaluation_json,
        "ai_total_score": attempt.ai_total_score,
        "human_score": attempt.human_score,
        "human_feedback": attempt.human_feedback,
        "status": attempt.status,
        "created_at": attempt.created_at.isoformat() if attempt.created_at else None,
        "submitted_at": attempt.submitted_at.isoformat() if attempt.submitted_at else None,
        "graded_at": attempt.graded_at.isoformat() if attempt.graded_at else None,
    }


@router.get("/attempts/list")
def list_attempts(
    quiz_id: Optional[int] = Query(None),
    status: Optional[str] = Query(None),
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    db: DBSession = Depends(get_db),
    actor: User = Depends(require_any_permission("quiz.take", "assessment.review")),
):
    """获取作答记录：复核权限可见全部，普通销售仅见本人归属记录。"""
    q = db.query(QuizAttempt)
    if not has_permission(db, actor, "assessment.review"):
        q = q.filter(QuizAttempt.owner_user_id == actor.id)
    if quiz_id:
        q = q.filter(QuizAttempt.quiz_id == quiz_id)
    if status:
        q = q.filter(QuizAttempt.status == status)

    total = q.count()
    items = q.order_by(desc(QuizAttempt.created_at)).offset(skip).limit(limit).all()

    result = []
    for attempt in items:
        quiz = db.query(Quiz).filter(Quiz.id == attempt.quiz_id).first()
        result.append({
            "id": attempt.id,
            "quiz_id": attempt.quiz_id,
            "salesperson": attempt.salesperson,
            "quiz_title": quiz.title if quiz else "未知试卷",
            "quiz_category": quiz.category if quiz else None,
            "ai_total_score": attempt.ai_total_score,
            "human_score": attempt.human_score,
            "status": attempt.status,
            "created_at": attempt.created_at.isoformat() if attempt.created_at else None,
            "submitted_at": attempt.submitted_at.isoformat() if attempt.submitted_at else None,
        })

    return {"total": total, "items": result}
