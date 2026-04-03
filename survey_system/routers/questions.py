from fastapi import APIRouter, HTTPException, status, Depends
from typing import List
from bson import ObjectId

from models import QuestionCreate, QuestionUpdate
from auth import get_current_user
from database import get_db

router = APIRouter(prefix="/api/surveys/{survey_id}/questions", tags=["题目"])

@router.post("")
async def add_question(
    survey_id: str,
    question_data: QuestionCreate,
    current_user=Depends(get_current_user),
    db=Depends(get_db)
):
    """添加题目"""
    # 查找问卷
    survey = await db.surveys.find_one({"survey_id": survey_id})
    if not survey:
        raise HTTPException(status_code=404, detail="Survey not found")
    
    if str(survey["user_id"]) != str(current_user["_id"]):
        raise HTTPException(status_code=403, detail="Not authorized")
    
    # 检查题目序号是否已存在
    existing = await db.questions.find_one({
        "survey_id": survey["_id"],
        "question_order": question_data.question_order
    })
    if existing:
        # 如果存在，后移其他题目
        await db.questions.update_many(
            {
                "survey_id": survey["_id"],
                "question_order": {"$gte": question_data.question_order}
            },
            {"$inc": {"question_order": 1}}
        )
    
    # 创建题目
    question = {
        "survey_id": survey["_id"],
        "question_order": question_data.question_order,
        "type": question_data.type,
        "title": question_data.title,
        "is_required": question_data.is_required,
        "options": [opt.dict() for opt in question_data.options] if question_data.options else [],
        "validation": question_data.validation.dict() if question_data.validation else None,
        "logic_rules": [rule.dict() for rule in question_data.logic_rules] if question_data.logic_rules else []
    }
    
    result = await db.questions.insert_one(question)
    
    return {
        "id": str(result.inserted_id),
        "message": "Question added successfully"
    }

@router.get("")
async def get_questions(
    survey_id: str,
    current_user=Depends(get_current_user),
    db=Depends(get_db)
):
    """获取问卷的所有题目"""
    survey = await db.surveys.find_one({"survey_id": survey_id})
    if not survey:
        raise HTTPException(status_code=404, detail="Survey not found")
    
    if str(survey["user_id"]) != str(current_user["_id"]):
        raise HTTPException(status_code=403, detail="Not authorized")
    
    questions = await db.questions.find(
        {"survey_id": survey["_id"]}
    ).sort("question_order", 1).to_list(None)
    
    for q in questions:
        q["_id"] = str(q["_id"])
        q["survey_id"] = str(q["survey_id"])
    
    return questions

@router.put("/{question_id}")
async def update_question(
    survey_id: str,
    question_id: str,
    question_data: QuestionUpdate,
    current_user=Depends(get_current_user),
    db=Depends(get_db)
):
    """更新题目"""
    survey = await db.surveys.find_one({"survey_id": survey_id})
    if not survey:
        raise HTTPException(status_code=404, detail="Survey not found")
    
    if str(survey["user_id"]) != str(current_user["_id"]):
        raise HTTPException(status_code=403, detail="Not authorized")
    
    update_data = {}
    if question_data.title is not None:
        update_data["title"] = question_data.title
    if question_data.is_required is not None:
        update_data["is_required"] = question_data.is_required
    if question_data.options is not None:
        update_data["options"] = [opt.dict() for opt in question_data.options]
    if question_data.validation is not None:
        update_data["validation"] = question_data.validation.dict()
    if question_data.logic_rules is not None:
        update_data["logic_rules"] = [rule.dict() for rule in question_data.logic_rules]
    
    if update_data:
        result = await db.questions.update_one(
            {"_id": ObjectId(question_id), "survey_id": survey["_id"]},
            {"$set": update_data}
        )
        
        if result.matched_count == 0:
            raise HTTPException(status_code=404, detail="Question not found")
    
    return {"message": "Question updated successfully"}

@router.delete("/{question_id}")
async def delete_question(
    survey_id: str,
    question_id: str,
    current_user=Depends(get_current_user),
    db=Depends(get_db)
):
    """删除题目"""
    survey = await db.surveys.find_one({"survey_id": survey_id})
    if not survey:
        raise HTTPException(status_code=404, detail="Survey not found")
    
    if str(survey["user_id"]) != str(current_user["_id"]):
        raise HTTPException(status_code=403, detail="Not authorized")
    
    # 获取要删除的题目
    question = await db.questions.find_one({
        "_id": ObjectId(question_id),
        "survey_id": survey["_id"]
    })
    if not question:
        raise HTTPException(status_code=404, detail="Question not found")
    
    # 删除题目
    await db.questions.delete_one({"_id": ObjectId(question_id)})
    
    # 重新排序后面的题目
    await db.questions.update_many(
        {
            "survey_id": survey["_id"],
            "question_order": {"$gt": question["question_order"]}
        },
        {"$inc": {"question_order": -1}}
    )
    
    return {"message": "Question deleted successfully"}