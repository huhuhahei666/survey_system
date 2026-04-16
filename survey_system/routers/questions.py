from fastapi import APIRouter, HTTPException, status, Depends, Query
from typing import List, Optional
from bson import ObjectId
from datetime import datetime

from models import Question, QuestionCreate, QuestionUpdate, QuestionResponse
from auth import get_current_user
from database import get_db

router = APIRouter(prefix="/api/questions", tags=["题目库管理"])

# ============ 1. 题库核心接口 (library.html 使用) ============
def convert_objectid_to_str(obj):
    """递归转换所有 ObjectId 为字符串"""
    if isinstance(obj, ObjectId):
        return str(obj)
    elif isinstance(obj, dict):
        return {k: convert_objectid_to_str(v) for k, v in obj.items()}
    elif isinstance(obj, list):
        return [convert_objectid_to_str(item) for item in obj]
    elif isinstance(obj, datetime):
        return obj.isoformat()
    else:
        return obj
    
@router.get("/bank")
async def get_library(
    scope: str = Query("my", description="my, shared, all"),
    q_type: Optional[str] = Query(None, description="题目类型"),
    tag: Optional[str] = Query(None, description="标签"),
    current_user=Depends(get_current_user),
    db=Depends(get_db)
):
    """需求一、二、七：获取题库"""
    
    query = {"is_latest": True}
    
    if scope == "my":
        query["creator_id"] = current_user["_id"]
    elif scope == "shared":
        query["is_shared"] = True
        query["creator_id"] = {"$ne": current_user["_id"]}
    elif scope == "all" or scope == "public":
        query["$or"] = [
            {"creator_id": current_user["_id"]},
            {"is_shared": True}
        ]
    
    if q_type:
        query["type"] = q_type
    if tag:
        query["tags"] = tag
    
    
    cursor = db.questions.find(query).sort("created_at", -1)
    questions = await cursor.to_list(length=200)
    
    
    # ⭐ 使用递归转换函数，确保所有 ObjectId 都被转换
    formatted_questions = []
    for q in questions:
        # 递归转换所有 ObjectId
        q = convert_objectid_to_str(q)
        
        # 确保有 id 字段
        if "_id" in q:
            q["id"] = q["_id"]
        
        # 确保必要字段存在
        if "tags" not in q or q["tags"] is None:
            q["tags"] = []
        if "options" not in q or q["options"] is None:
            q["options"] = []
        if "version" not in q:
            q["version"] = 1
        if "is_shared" not in q:
            q["is_shared"] = False
        if "parent_id" not in q:
            q["parent_id"] = None
            
        formatted_questions.append(q)
        
    return formatted_questions

@router.get("/{question_id}/history")
async def get_question_history(
    question_id: str,
    db=Depends(get_db)
):
    """需求四：查看题目的历史版本"""
    try:
        target = await db.questions.find_one({"_id": ObjectId(question_id)})
    except:
        raise HTTPException(400, "Invalid question ID")
    
    if not target:
        raise HTTPException(404, "Question not found")
    
    # 找到根ID（parent_id 或自身 _id）
    root_id = target.get("parent_id") or target["_id"]
    
    # 获取所有版本
    cursor = db.questions.find({
        "$or": [
            {"_id": root_id},
            {"parent_id": root_id}
        ]
    }).sort("version", -1)
    
    history = await cursor.to_list(length=50)
    
    # ⭐ 关键：递归转换所有 ObjectId 为字符串
    formatted_history = []
    for h in history:
        h = convert_objectid_to_str(h)
        
        # 确保有 id 字段
        if "_id" in h:
            h["id"] = h["_id"]
        
        # 确保必要字段存在
        if "title" not in h:
            h["title"] = ""
        if "type" not in h:
            h["type"] = "text"
        if "version" not in h:
            h["version"] = 1
        if "created_at" not in h:
            h["created_at"] = None
        if "is_latest" not in h:
            h["is_latest"] = False
        
        formatted_history.append(h)
    
    return formatted_history

@router.get("/{question_id}/usage")
async def get_question_usage(
    question_id: str,
    db=Depends(get_db)
):
    """需求六：查看题目被哪些问卷使用"""
    try:
        q_id = ObjectId(question_id)
    except:
        raise HTTPException(400, "Invalid question ID")
    
    # 查找使用该题目的问卷
    surveys = await db.surveys.find({
        "questions.question_id": q_id
    }).to_list(length=100)
    
    usage = []
    published_count = 0
    
    for s in surveys:
        is_published = s.get("is_published", False)
        if is_published:
            published_count += 1
        
        usage.append({
            "survey_id": s.get("survey_id", ""),
            "survey_title": s.get("title", ""),
            "is_published": is_published
        })
    
    return {
        "question_id": question_id,
        "usage_count": len(usage),
        "published_count": published_count,
        "surveys": usage
    }
# ============ 2. 题目创建与版本化更新 ============

@router.post("")
async def create_question(
    question_data: QuestionCreate,
    current_user=Depends(get_current_user),
    db=Depends(get_db)
):
    # 使用 model_dump(by_alias=True) 确保 Pydantic 所有的字段（包括 logic_rules）
    # 都按照定义好的别名存入 MongoDB
    question_dict = question_data.model_dump(by_alias=True) 
    
    question_dict.update({
        "creator_id": current_user["_id"],
        "version": 1,
        "parent_id": None,
        "root_question_id": None,
        "is_latest": True,
        "created_at": datetime.now()
    })
    
    # 强制确保字段存在，防止逻辑判断时报错
    if "logic_rules" not in question_dict:
        question_dict["logic_rules"] = []

    result = await db.questions.insert_one(question_dict)
    new_id = result.inserted_id
    
    # 将 root_question_id 设为自己（作为系列第一版）
    await db.questions.update_one({"_id": new_id}, {"$set": {"root_question_id": new_id}})
    
    return {"id": str(new_id), "message": "Question created in library"}

@router.put("/{question_id}/upgrade")
async def upgrade_question(
    question_id: str,
    question_data: QuestionUpdate,
    current_user=Depends(get_current_user),
    db=Depends(get_db)
):
    """需求三、五：修改题目时生成新版本"""
    
    try:
        old_id = ObjectId(question_id)
    except:
        raise HTTPException(400, "Invalid question ID")
    
    old_q = await db.questions.find_one({"_id": old_id})
    if not old_q:
        raise HTTPException(404, "Question not found")
    
    # 获取更新数据
    update_data = question_data.model_dump(exclude_unset=True, by_alias=True)
    
    # 复制旧数据并更新
    new_q_dict = old_q.copy()
    new_q_dict.update(update_data)
    
    # 移除 _id，让 MongoDB 生成新的
    new_q_dict.pop("_id", None)
    new_q_dict.pop("id", None)
    
    # 更新版本元数据
    new_version = old_q.get("version", 1) + 1
    new_q_dict.update({
        "version": new_version,
        "parent_id": old_id,
        "is_latest": True,
        "created_at": datetime.now(),
        "creator_id": current_user["_id"]  # 新版本的创建者是当前用户
    })
    
    # 确保 logic_rules 是数组
    if "logic_rules" in new_q_dict and new_q_dict["logic_rules"] is None:
        new_q_dict["logic_rules"] = []
    
    # 将旧版本标记为非最新
    await db.questions.update_one(
        {"_id": old_id},
        {"$set": {"is_latest": False}}
    )
    
    # 插入新版本
    result = await db.questions.insert_one(new_q_dict)
    
    
    
    return {
        "id": str(result.inserted_id),
        "version": new_version,
        "message": f"已创建新版本 V{new_version}"
    }

# ============ 3. 与问卷的关联接口 (Survey 编辑器调用) ============

@router.post("/link-to-survey/{survey_id}")
async def link_question_to_survey(
    survey_id: str,
    question_id: str,
    current_user=Depends(get_current_user),
    db=Depends(get_db)
):
    """从题库选题加入问卷"""
    # 验证问卷权限
    survey = await db.surveys.find_one({"survey_id": survey_id})
    if not survey or str(survey["user_id"]) != str(current_user["_id"]):
        raise HTTPException(403, "Not authorized")
    
    # 1. 获取当前问卷已有的题目数量，用于确定新题目的 order
    current_questions = survey.get("questions", [])
    new_order = len(current_questions) + 1

    # 2. 构造符合新模型的引用对象
    new_ref = {
        "question_id": ObjectId(question_id),
        "order": new_order
    }

    # 3. 使用 $push 更新 'questions' 字段 (注意不是 question_ids)
    await db.surveys.update_one(
        {"_id": survey["_id"]},
        {"$push": {"questions": new_ref}} 
    )
    
    # (可选) 为了兼容性，如果你其他地方还用了 question_ids，可以同时更新
    # {"$push": {"questions": new_ref, "question_ids": ObjectId(question_id)}}

    return {"message": "Linked successfully", "order": new_order}