from fastapi import APIRouter, HTTPException, status, Depends
from typing import Optional
from bson import ObjectId
from datetime import datetime

from models import ResponseCreate
from auth import get_current_user
from database import get_db
from services.logic_service import LogicService

router = APIRouter(prefix="/api/surveys/{survey_id}/responses", tags=["回答"])

@router.post("")
async def submit_response(
    survey_id: str,
    response_data: ResponseCreate,
    current_user=Depends(get_current_user),  # 可选依赖
    db=Depends(get_db)
):
    """提交问卷回答"""
    # 查找问卷
    survey = await db.surveys.find_one({"survey_id": survey_id})
    if not survey:
        raise HTTPException(status_code=404, detail="Survey not found")
    
    # 检查问卷是否发布
    if not survey.get("is_published", False):
        raise HTTPException(status_code=403, detail="Survey is not published")
    
    # 检查截止时间
    deadline = survey.get("deadline")
    if deadline and deadline < datetime.now():
        raise HTTPException(status_code=403, detail="Survey has expired")
    
    # 获取所有题目
    questions = await db.questions.find(
        {"survey_id": survey["_id"]}
    ).sort("question_order", 1).to_list(None)
    
    # 验证所有回答
    answer_map = {str(a.question_id): a.answer for a in response_data.answers}
    
    for question in questions:
        answer = answer_map.get(str(question["_id"]))
        is_valid, error_msg = LogicService.validate_answer(question, answer)
        if not is_valid:
            raise HTTPException(
                status_code=400,
                detail=f"Question {question['question_order']}: {error_msg}"
            )
    
    # 保存回答
    response = {
        "survey_id": survey["_id"],
        "user_id": current_user["_id"] if current_user and not survey.get("allow_anonymous") else None,
        "answers": [a.dict() for a in response_data.answers],
        "submitted_at": datetime.now()
    }
    
    result = await db.responses.insert_one(response)
    
    return {
        "id": str(result.inserted_id),
        "message": "Response submitted successfully"
    }

@router.get("/next")
async def get_next_question(
    survey_id: str,
    current_question_id: str,
    answer: str,
    db=Depends(get_db)
):
    """获取下一题（用于跳转逻辑）"""
    survey = await db.surveys.find_one({"survey_id": survey_id})
    if not survey:
        raise HTTPException(status_code=404, detail="Survey not found")
    
    current_question = await db.questions.find_one({
        "_id": ObjectId(current_question_id),
        "survey_id": survey["_id"]
    })
    if not current_question:
        raise HTTPException(status_code=404, detail="Question not found")
    
    next_question = await LogicService.get_next_question_after_answer(
        current_question, answer, survey["_id"], db
    )
    
    if next_question:
        next_question["_id"] = str(next_question["_id"])
        next_question["survey_id"] = str(next_question["survey_id"])
        return next_question
    
    return {"message": "No more questions", "finished": True}