from fastapi import APIRouter, HTTPException, Depends
from bson import ObjectId

from auth import get_current_user
from database import get_db
from services.stats_service import StatsService

router = APIRouter(prefix="/api/surveys/{survey_id}/stats", tags=["统计"])

@router.get("")
async def get_survey_stats(
    survey_id: str,
    current_user=Depends(get_current_user),
    db=Depends(get_db)
):
    """获取问卷统计"""
    survey = await db.surveys.find_one({"survey_id": survey_id})
    if not survey:
        raise HTTPException(status_code=404, detail="Survey not found")
    
    if str(survey["user_id"]) != str(current_user["_id"]):
        raise HTTPException(status_code=403, detail="Not authorized")
    
    stats = await StatsService.get_survey_stats(survey["_id"], db)
    return stats

@router.get("/{question_order}")
async def get_question_stats(
    survey_id: str,
    question_order: int,
    current_user=Depends(get_current_user),
    db=Depends(get_db)
):
    """获取单题统计"""
    survey = await db.surveys.find_one({"survey_id": survey_id})
    if not survey:
        raise HTTPException(status_code=404, detail="Survey not found")
    
    if str(survey["user_id"]) != str(current_user["_id"]):
        raise HTTPException(status_code=403, detail="Not authorized")
    
    question = await db.questions.find_one({
        "survey_id": survey["_id"],
        "question_order": question_order
    })
    if not question:
        raise HTTPException(status_code=404, detail="Question not found")
    
    responses = await db.responses.find(
        {"survey_id": survey["_id"]}
    ).to_list(None)
    
    stats = await StatsService.get_question_stats(
        question, responses, len(responses), db
    )
    
    return stats