# routers/stats.py

from fastapi import APIRouter, HTTPException, Depends
from bson import ObjectId
from typing import List, Optional

from auth import get_current_user
from database import get_db
from services.stats_service import StatsService

# 保留原有的问卷统计路由
router = APIRouter(prefix="/api/surveys/{survey_id}/stats", tags=["问卷统计"])

# ⭐ 新增：独立的跨问卷统计路由
cross_stats_router = APIRouter(prefix="/api/stats", tags=["跨问卷统计"])


@router.get("")
async def get_survey_stats(
    survey_id: str,
    current_user=Depends(get_current_user),
    db=Depends(get_db)
):
    """获取整份问卷的统计数据"""
    survey = await db.surveys.find_one({"survey_id": survey_id})
    if not survey:
        raise HTTPException(status_code=404, detail="Survey not found")
    
    if str(survey["user_id"]) != str(current_user["_id"]):
        raise HTTPException(status_code=403, detail="Not authorized")
    
    stats = await StatsService.get_survey_stats(survey_id, db)
    return stats


@router.get("/questions/{question_id}")
async def get_single_question_stats(
    survey_id: str,
    question_id: str,
    current_user=Depends(get_current_user),
    db=Depends(get_db)
):
    """获取单题统计"""
    survey = await db.surveys.find_one({"survey_id": survey_id})
    if not survey:
        raise HTTPException(status_code=404, detail="Survey not found")
    
    if str(survey["user_id"]) != str(current_user["_id"]):
        raise HTTPException(status_code=403, detail="Not authorized")

    try:
        q_oid = ObjectId(question_id)
    except:
        raise HTTPException(status_code=400, detail="Invalid question ID")
    
    # 检查题目是否在问卷中
    question_in_survey = False
    for ref in survey.get("questions", []):
        if ref.get("question_id") == q_oid:
            question_in_survey = True
            break
    
    if not question_in_survey:
        raise HTTPException(status_code=404, detail="Question not part of this survey")

    question = await db.questions.find_one({"_id": q_oid})
    if not question:
        raise HTTPException(status_code=404, detail="Question not found")
    
    responses = await db.responses.find({"survey_id": survey["_id"]}).to_list(None)
    
    stats = await StatsService.get_question_stats(
        question, 
        responses, 
        len(responses)
    )
    
    return stats


@router.get("/global/{root_question_id}")
async def get_global_question_stats(
    root_question_id: str,
    current_user=Depends(get_current_user),
    db=Depends(get_db)
):
    """获取题目在全系统的汇总统计（使用 root_question_id）"""
    try:
        root_id = ObjectId(root_question_id)
    except:
        raise HTTPException(status_code=400, detail="Invalid question ID")
    
    question = await db.questions.find_one({"_id": root_id})
    if not question:
        question = await db.questions.find_one({"parent_id": root_id})
    
    if not question:
        raise HTTPException(status_code=404, detail="Question not found")

    cursor = db.responses.find({"answers.root_question_id": root_id})
    all_responses = await cursor.to_list(None)

    stats = await StatsService.get_question_stats(
        question,
        all_responses,
        len(all_responses)
    )
    
    stats["is_global"] = True
    return stats


# ============ 独立的跨问卷统计接口 ============

@cross_stats_router.get("/question/{question_id}/cross-survey")
async def get_cross_survey_stats(
    question_id: str,
    current_user: Optional[dict] = Depends(get_current_user),
    db=Depends(get_db)
):
    """需求八：跨问卷统计（不依赖 survey_id）"""
    
    try:
        q_id = ObjectId(question_id)
    except:
        raise HTTPException(400, "Invalid question ID")
    
    # 获取题目信息
    question = await db.questions.find_one({"_id": q_id})
    if not question:
        raise HTTPException(404, "Question not found")
    
    question_type = question.get("type", "text")
    question_title = question.get("title", "")
    
    # 获取使用该题目的问卷
    surveys_cursor = db.surveys.find(
        {"questions.question_id": q_id},
        {"survey_id": 1, "title": 1, "_id": 0}
    )
    surveys_using = await surveys_cursor.to_list(length=100)
    
    # 获取所有相关回答
    responses = await db.responses.find(
        {"answers.question_id": q_id}
    ).to_list(None)
    
    total_responses = len(responses)
    
    result = {
        "question_id": question_id,
        "question_title": question_title,
        "question_type": question_type,
        "total_responses": total_responses,
        "surveys_count": len(surveys_using),
        "surveys": surveys_using
    }
    
    if question_type in ["single", "multiple"]:
        options = question.get("options", [])
        option_map = {}
        for opt in options:
            if isinstance(opt, dict):
                val = str(opt.get("value", opt.get("text", "")))
                text = opt.get("text", val)
                option_map[val] = {"text": text, "count": 0}
        
        for resp in responses:
            for ans in resp.get("answers", []):
                if str(ans.get("question_id")) == question_id:
                    answer = ans.get("answer")
                    if answer is not None:
                        if isinstance(answer, list):
                            for a in answer:
                                a_str = str(a)
                                if a_str in option_map:
                                    option_map[a_str]["count"] += 1
                        else:
                            ans_str = str(answer)
                            if ans_str in option_map:
                                option_map[ans_str]["count"] += 1
        
        distribution = []
        for val, data in option_map.items():
            count = data["count"]
            distribution.append({
                "value": val,
                "text": data["text"],
                "count": count,
                "percentage": round(count / total_responses * 100, 2) if total_responses > 0 else 0
            })
        
        result["distribution"] = distribution
        
    elif question_type == "number":
        numbers = []
        for resp in responses:
            for ans in resp.get("answers", []):
                if str(ans.get("question_id")) == question_id:
                    try:
                        val = float(ans.get("answer", 0))
                        numbers.append(val)
                    except:
                        pass
        
        if numbers:
            result["statistics"] = {
                "count": len(numbers),
                "sum": round(sum(numbers), 2),
                "average": round(sum(numbers) / len(numbers), 2),
                "min": min(numbers),
                "max": max(numbers)
            }
        else:
            result["statistics"] = None
            
    else:
        answers = []
        for resp in responses:
            for ans in resp.get("answers", []):
                if str(ans.get("question_id")) == question_id:
                    answer = ans.get("answer")
                    if answer:
                        answers.append(str(answer))
        
        result["answers"] = answers[:100]
    
    return result


@cross_stats_router.get("/search-questions")
async def search_questions_for_stats(
    keyword: str = "",
    current_user=Depends(get_current_user),
    db=Depends(get_db)
):
    """搜索有回答的题目"""
    
    query = {}
    if keyword:
        query["title"] = {"$regex": keyword, "$options": "i"}
    
    query["$or"] = [
        {"creator_id": current_user["_id"]},
        {"is_shared": True}
    ]
    
    questions = await db.questions.find(
        query,
        {"title": 1, "type": 1, "created_at": 1}
    ).sort("created_at", -1).limit(50).to_list(length=50)
    
    result = []
    for q in questions:
        q["_id"] = str(q["_id"])
        
        response_count = await db.responses.count_documents(
            {"answers.question_id": q["_id"]}
        )
        if response_count > 0:
            q["response_count"] = response_count
            result.append(q)
    
    return result