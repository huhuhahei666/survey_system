from fastapi import APIRouter, HTTPException, status, Depends
from typing import Optional, Any
from bson import ObjectId
from datetime import datetime

from models import ResponseCreate
from auth import get_current_user
from database import get_db
from services.logic_service import LogicService
from services.survey_service import SurveyService

router = APIRouter(prefix="/api/surveys/{survey_id}/responses", tags=["回答"])

@router.post("")
async def submit_response(
    survey_id: str,
    response_data: ResponseCreate,
    current_user: Optional[dict] = Depends(get_current_user),  
    db=Depends(get_db)
):
    """提交问卷回答"""
    # 1. 查找问卷
    survey = await db.surveys.find_one({"survey_id": survey_id})
    if not survey:
        raise HTTPException(status_code=404, detail="Survey not found")
    
    # 2. 状态校验
    if not survey.get("is_published", False):
        raise HTTPException(status_code=403, detail="Survey is not published")
    
    deadline = survey.get("deadline")
    if deadline and deadline < datetime.now():
        raise HTTPException(status_code=403, detail="Survey has expired")
    
    # 3. 获取该问卷引用的所有有序题目 (题库引用模式)
    # 使用 SurveyService 获取排序后的题目，因为 LogicService 依赖物理顺序判断默认下一题
    questions = await SurveyService.get_questions_with_logic(survey_id, db)
    
    # 4. 验证回答合法性
    answer_map = {str(a.question_id): a.answer for a in response_data.answers}
    processed_answers = [] # 用于存储带快照信息的回答
    
    for idx, question in enumerate(questions):
        q_id_str = str(question["_id"])
        answer = answer_map.get(q_id_str)
        
        # 校验逻辑
        is_valid, error_msg = LogicService.validate_answer(question, answer)
        if not is_valid:
            raise HTTPException(
                status_code=400,
                detail=f"题目 {idx + 1}: {error_msg}"
            )
        
        # 组装答案：记录题目当前的 root_id，方便以后做题目溯源统计
        if q_id_str in answer_map:
            processed_answers.append({
                "question_id": question["_id"],
                "root_question_id": question.get("root_question_id"), # 溯源ID
                "answer": answer
            })
    
    # 5. 保存回答
    # 逻辑：匿名问卷不记录 user_id，否则记录
    user_id = None
    if not survey.get("allow_anonymous", False):
        if not current_user:
            raise HTTPException(status_code=401, detail="Authentication required for this survey")
        user_id = current_user["_id"]

    response = {
        "survey_id": survey["_id"],
        "user_id": user_id,
        "answers": processed_answers,
        "submitted_at": datetime.now(),
        "client_info": {} # 可选：记录浏览器/IP等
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
    answer: Any, # 修改为 Any 以支持多选/数字
    db=Depends(get_db)
):
    """获取下一题（用于动态跳转逻辑）"""
    # 1. 查找问卷
    survey = await db.surveys.find_one({"survey_id": survey_id})
    if not survey:
        raise HTTPException(status_code=404, detail="Survey not found")
    
    # 2. 从题库中查找当前题目文档
    current_question = await db.questions.find_one({"_id": ObjectId(current_question_id)})
    if not current_question:
        raise HTTPException(status_code=404, detail="Question not found")
    
    # 3. 调用逻辑服务计算下一题
    # 注意：在 SurveyService 中实现的 get_next_question_after_answer 已经适配了题库模式
    from services.survey_service import SurveyService
    next_question = await SurveyService.get_next_question_after_answer(
        current_question, answer, survey_id, db
    )
    
    if next_question:
        # 序列化 ID 供前端使用
        next_question["_id"] = str(next_question["_id"])
        # 在题库模式下，题目本身不存 survey_id，此处可以动态补上
        next_question["survey_id"] = survey_id
        return next_question
    
    return {"message": "No more questions", "finished": True}