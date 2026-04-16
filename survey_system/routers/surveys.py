from fastapi import APIRouter, HTTPException, status, Depends
from typing import List
from bson import ObjectId

from models import SurveyCreate, SurveyUpdate, SurveyResponse
from auth import get_current_user
from database import get_db
from services.survey_service import SurveyService
from datetime import datetime
from pydantic import BaseModel

router = APIRouter(prefix="/api/surveys", tags=["问卷"])


@router.post("", response_model=SurveyResponse)
async def create_survey(
    survey_data: SurveyCreate,
    current_user=Depends(get_current_user),
    db=Depends(get_db)
):
    """创建问卷"""
    try:
        # 重构后的 create_survey 会初始化空的 question_ids 列表
        survey = await SurveyService.create_survey(
            survey_data, current_user["_id"], db
        )
        
        # 将结果转换为符合 SurveyResponse 的模型
        return SurveyResponse(
            **survey.dict(by_alias=True),
            id=str(survey.id),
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
    for s in result["surveys"]:
        # 确保 ID 字段正确
        survey_id_str = str(s["_id"]) if "_id" in s else str(s.get("id", ""))
        
        # 构建 SurveyResponse 对象
        survey_response = SurveyResponse(
            id=survey_id_str,
            survey_id=s.get("survey_id", ""),
            title=s.get("title", ""),
            description=s.get("description", ""),
            allow_anonymous=s.get("allow_anonymous", False),
            is_published=s.get("is_published", False),
            is_active=s.get("is_active", True),
            deadline=s.get("deadline"),
            created_at=s.get("created_at"),
            question_count=len(s.get("questions", [])),
            response_count=s.get("response_count", 0)
        )
        surveys.append(survey_response)
    
    return surveys


@router.get("/{survey_id}", response_model=SurveyResponse)
async def get_survey(
    survey_id: str,
    current_user=Depends(get_current_user),
    db=Depends(get_db)
):
    """获取问卷详情 (管理端使用)"""
    # 这个方法需要返回包含题目数量、回答数量的统计信息
    survey_with_stats = await SurveyService.get_survey_with_stats(survey_id, db)
    
    if not survey_with_stats:
        raise HTTPException(status_code=404, detail="Survey not found")
    
    # 验证所有权
    if not await SurveyService.check_survey_ownership(survey_id, current_user["_id"], db):
        raise HTTPException(status_code=403, detail="Not authorized")
    
    return SurveyResponse(**survey_with_stats)


@router.put("/{survey_id}")
async def update_survey(
    survey_id: str,
    survey_data: SurveyUpdate,
    current_user=Depends(get_current_user),
    db=Depends(get_db)
):
    """更新问卷基础信息"""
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
        # 重构后的发布逻辑会检查 question_ids 是否为空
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


def clean_mongo_dict(data):
    """递归将字典中所有的 ObjectId 转换为字符串"""
    if isinstance(data, list):
        return [clean_mongo_dict(item) for item in data]
    elif isinstance(data, dict):
        return {
            k: (str(v) if isinstance(v, ObjectId) else clean_mongo_dict(v)) 
            for k, v in data.items()
        }
    return data

@router.get("/public/{survey_id}")
async def get_public_survey(survey_id: str, db=Depends(get_db)):
    """获取公开问卷（已通过 Service 层彻底清理 ObjectId）"""
    try:
        # Service 层现在返回的是纯字符串 ID 的字典
        result = await SurveyService.get_public_survey_with_questions(survey_id, db)
        
        # 即使 Service 层已经处理了，为了保险可以再调用一次清理
        # 但如果按照上面的修改，这里直接 return result 即可
        return result
    except ValueError as e:
        raise HTTPException(status_code=403, detail=str(e))
    
class ImportQuestionsRequest(BaseModel):
    question_ids: List[str]

@router.post("/{survey_id}/import-questions")
async def import_questions_to_survey(
    survey_id: str,
    data: ImportQuestionsRequest,
    current_user=Depends(get_current_user),
    db=Depends(get_db)
):
    """从题库批量导入题目引用"""
    # 验证权限
    if not await SurveyService.check_survey_ownership(survey_id, current_user["_id"], db):
        raise HTTPException(403, "无权操作")
    
    survey = await db.surveys.find_one({"survey_id": survey_id})
    current_count = len(survey.get("questions", []))
    
    new_refs = []
    for i, qid in enumerate(data.question_ids):
        new_refs.append({
            "question_id": ObjectId(qid),
            "order": current_count + i + 1
        })

    await db.surveys.update_one(
        {"survey_id": survey_id},
        {"$push": {"questions": {"$each": new_refs}}}
    )
    return {"message": "导入成功"}

@router.get("/{survey_id}/questions")
async def get_survey_questions(
    survey_id: str,
    current_user=Depends(get_current_user),
    db=Depends(get_db)
):
    if not await SurveyService.check_survey_ownership(survey_id, current_user["_id"], db):
        raise HTTPException(403, "无权查看")
        
    questions = await SurveyService.get_questions_with_logic(survey_id, db)
    
    # --- 核心修复代码 ---
    formatted_questions = []
    for q in questions:
        # 转换主键
        q["id"] = str(q["_id"])
        
        # 转换所有关联的 ObjectId
        if "creator_id" in q: q["creator_id"] = str(q["creator_id"])
        if "parent_id" in q: q["parent_id"] = str(q["parent_id"])
        if "root_question_id" in q: q["root_question_id"] = str(q["root_question_id"])
        
        # 删除原始的 _id (ObjectId对象)，避免序列化错误
        if "_id" in q: del q["_id"]
        
        formatted_questions.append(q)
        
    return formatted_questions

class QuestionBatchSave(BaseModel):
    questions: List[dict] # 接收前端传来的完整题目对象列表

@router.put("/{survey_id}/questions/batch")
async def save_survey_questions_batch(
    survey_id: str,
    data: dict,  # ⭐ 使用 dict 接收
    current_user=Depends(get_current_user),
    db=Depends(get_db)
):
    """保存问卷题目编排"""
    if not await SurveyService.check_survey_ownership(survey_id, current_user["_id"], db):
        raise HTTPException(403, "无权操作")

    questions_data = data.get("questions", [])
    
    
    final_question_refs = []
    
    for idx, q_data in enumerate(questions_data):
        q_id = q_data.get('id') or q_data.get('_id')
        
        # ⭐ 获取 logic_rules
        logic_rules = q_data.get('logic_rules', [])
        
      
        
        # ⭐ 构建更新数据，包含 logic_rules
        update_data = {
            "title": q_data.get('title', ''),
            "type": q_data.get('type', 'text'),
            "is_required": q_data.get('is_required', False),
            "options": q_data.get('options', []),
            "validation": q_data.get('validation'),
            "logic_rules": logic_rules,  # ⭐ 关键：添加 logic_rules
            "updated_at": datetime.now()
        }
        
        if not q_id or str(q_id).startswith('temp_'):
            # 新题目
            update_data.update({
                "creator_id": current_user["_id"],
                "is_latest": True,
                "version": 1,
                "is_shared": False,
                "tags": [],
                "created_at": datetime.now()
            })
            result = await db.questions.insert_one(update_data)
            target_id = result.inserted_id
        else:
            try:
                target_id = ObjectId(q_id)
            except:
                target_id = ObjectId()
            
            # ⭐ 更新已有题目，确保包含 logic_rules
            result = await db.questions.update_one(
                {"_id": target_id},
                {"$set": update_data}
            )

        final_question_refs.append({
            "question_id": target_id,
            "order": idx + 1
        })

    # 更新问卷
    await db.surveys.update_one(
        {"survey_id": survey_id},
        {"$set": {"questions": final_question_refs, "updated_at": datetime.now()}}
    )
    
    return {"message": "保存成功", "count": len(final_question_refs)}