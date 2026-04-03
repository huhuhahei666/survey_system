from fastapi import APIRouter, HTTPException, status, Depends
from typing import List
from bson import ObjectId

from models import SurveyCreate, SurveyUpdate, SurveyResponse
from auth import get_current_user
from database import get_db
from services.survey_service import SurveyService

router = APIRouter(prefix="/api/surveys", tags=["问卷"])


@router.post("", response_model=SurveyResponse)
async def create_survey(
    survey_data: SurveyCreate,
    current_user=Depends(get_current_user),
    db=Depends(get_db)
):
    """创建问卷"""
    try:
        survey = await SurveyService.create_survey(
            survey_data, current_user["_id"], db
        )
        
        return SurveyResponse(
            id=str(survey.id),
            survey_id=survey.survey_id,
            title=survey.title,
            description=survey.description,
            allow_anonymous=survey.allow_anonymous,
            is_published=survey.is_published,
            is_active=survey.is_active,
            deadline=survey.deadline,
            created_at=survey.created_at,
            question_count=0,
            response_count=0
        )
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("", response_model=List[SurveyResponse])
async def get_my_surveys(
    current_user=Depends(get_current_user),
    db=Depends(get_db)
):
    """获取我的问卷列表"""
    result = await SurveyService.get_user_surveys_with_metrics(
        current_user["_id"], db, page=1, page_size=100
    )
    
    surveys = []
    for survey_data in result["surveys"]:
        surveys.append(SurveyResponse(
            id=survey_data["id"],
            survey_id=survey_data["survey_id"],
            title=survey_data["title"],
            description=survey_data["description"],
            allow_anonymous=survey_data["allow_anonymous"],
            is_published=survey_data["is_published"],
            is_active=survey_data.get("is_active", True),
            deadline=survey_data["deadline"],
            created_at=survey_data["created_at"],
            question_count=survey_data["question_count"],
            response_count=survey_data["response_count"]
        ))
    
    return surveys


@router.get("/{survey_id}", response_model=SurveyResponse)
async def get_survey(
    survey_id: str,
    current_user=Depends(get_current_user),
    db=Depends(get_db)
):
    """获取问卷详情"""
    survey_with_stats = await SurveyService.get_survey_with_stats(survey_id, db)
    
    if not survey_with_stats:
        raise HTTPException(status_code=404, detail="Survey not found")
    
    # 验证权限
    if not await SurveyService.check_survey_ownership(survey_id, current_user["_id"], db):
        raise HTTPException(status_code=403, detail="Not authorized")
    
    return SurveyResponse(
        id=survey_with_stats["id"],
        survey_id=survey_with_stats["survey_id"],
        title=survey_with_stats["title"],
        description=survey_with_stats["description"],
        allow_anonymous=survey_with_stats["allow_anonymous"],
        is_published=survey_with_stats["is_published"],
        is_active=survey_with_stats.get("is_active", True),
        deadline=survey_with_stats["deadline"],
        created_at=survey_with_stats["created_at"],
        question_count=survey_with_stats["question_count"],
        response_count=survey_with_stats["response_count"]
    )


@router.put("/{survey_id}")
async def update_survey(
    survey_id: str,
    survey_data: SurveyUpdate,
    current_user=Depends(get_current_user),
    db=Depends(get_db)
):
    """更新问卷"""
    try:
        await SurveyService.update_survey(
            survey_id, survey_data, current_user["_id"], db
        )
        return {"message": "Survey updated successfully"}
    except PermissionError:
        raise HTTPException(status_code=403, detail="Not authorized")
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.post("/{survey_id}/publish")
async def publish_survey(
    survey_id: str,
    current_user=Depends(get_current_user),
    db=Depends(get_db)
):
    """发布问卷"""
    try:
        await SurveyService.publish_survey(survey_id, current_user["_id"], db)
        return {"message": "Survey published successfully"}
    except PermissionError:
        raise HTTPException(status_code=403, detail="Not authorized")
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/{survey_id}/close")
async def close_survey(
    survey_id: str,
    current_user=Depends(get_current_user),
    db=Depends(get_db)
):
    """关闭问卷"""
    try:
        await SurveyService.close_survey(survey_id, current_user["_id"], db)
        return {"message": "Survey closed successfully"}
    except PermissionError:
        raise HTTPException(status_code=403, detail="Not authorized")
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.get("/public/{survey_id}")
async def get_public_survey(
    survey_id: str,
    db=Depends(get_db)
):
    """获取公开问卷（用于填写）"""
    try:
        result = await SurveyService.get_public_survey(survey_id, db)
        return result
    except ValueError as e:
        raise HTTPException(status_code=403, detail=str(e))