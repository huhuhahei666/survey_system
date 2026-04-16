"""
问卷服务模块
提供问卷相关的业务逻辑处理，支持题库化管理与跨问卷统计
"""
from typing import List, Dict, Any, Optional, Tuple, Union
from datetime import datetime, timedelta
from bson import ObjectId
import random
import string
from services.logic_service import LogicService

from models import (
    Survey, Question, Response, 
    SurveyCreate, SurveyUpdate, SurveyResponse,
    QuestionCreate, QuestionUpdate, QuestionResponse,SurveyQuestionRef,
    Answer, ResponseCreate
)

class SurveyService:
    """问卷与题库服务类"""
    
    @staticmethod
    def convert_ids(obj: Any) -> Any:
        """递归将所有 ObjectId 转换为字符串"""
        if isinstance(obj, list):
            return [SurveyService.convert_ids(i) for i in obj]
        if isinstance(obj, dict):
            return {k: SurveyService.convert_ids(v) for k, v in obj.items()}
        if isinstance(obj, ObjectId):
            return str(obj)
        return obj
    
    @staticmethod
    def generate_survey_id(length: int = 8) -> str:
        """生成唯一的问卷展示ID"""
        characters = string.ascii_lowercase + string.digits
        return ''.join(random.choices(characters, k=length))

    # ==================== 题库管理 (Library Management) ====================

    @staticmethod
    async def save_question_to_library(
        question_data: QuestionCreate, 
        user_id: ObjectId, 
        db,
        parent_id: Optional[ObjectId] = None
    ) -> Question:
        """
        保存题目到题库。
        如果提供 parent_id，则视为对已有题目创建新版本。
        """
        version = 1
        root_id = None
        
        if parent_id:
            # 获取原题目信息以确定版本和根ID
            parent = await db.questions.find_one({"_id": parent_id})
            if parent:
                version = parent.get("version", 1) + 1
                root_id = parent.get("parent_id") or parent_id
                # 将该系列所有旧版本标记为非最新
                await db.questions.update_many(
                    {"$or": [{"_id": root_id}, {"parent_id": root_id}]},
                    {"$set": {"is_latest": False}}
                )

        new_question = Question(
            creator_id=user_id,
            type=question_data.type,
            title=question_data.title,
            options=question_data.options,
            is_shared=question_data.is_shared,
            tags=question_data.tags or [],
            version=version,
            parent_id=root_id,
            is_latest=True,
            is_required=question_data.is_required,
            validation=question_data.validation,
            logic_rules=question_data.logic_rules
        )
        
        q_dict = new_question.dict(by_alias=True)
        if "_id" in q_dict: del q_dict["_id"]
        
        result = await db.questions.insert_one(q_dict)
        new_question.id = result.inserted_id
        return new_question

    @staticmethod
    async def get_library_questions(
        user_id: ObjectId, 
        db, 
        tag: Optional[str] = None,
        only_mine: bool = False
    ) -> List[Dict]:
        """获取题库列表（个人+公共共享）"""
        query = {"is_latest": True}
        
        if only_mine:
            query["creator_id"] = user_id
        else:
            query["$or"] = [
                {"creator_id": user_id},
                {"is_shared": True}
            ]
            
        if tag:
            query["tags"] = tag
            
        cursor = db.questions.find(query).sort("created_at", -1)
        return [doc async for doc in cursor]

    # ==================== 问卷管理 (Survey Management) ====================

    @staticmethod
    async def create_survey(
        survey_data: SurveyCreate,
        user_id: ObjectId,
        db
    ) -> Survey:
        """创建问卷（增强版：支持直接保存新题目）"""
        
        final_question_refs = []
        
        # 1. 处理题目来源
        # 场景 A: 从题库选择的 ID (question_ids)
        if hasattr(survey_data, 'question_ids') and survey_data.question_ids:
            for idx, q_id in enumerate(survey_data.question_ids):
                final_question_refs.append(SurveyQuestionRef(
                    question_id=q_id,
                    order=idx + 1
                ))

        # 场景 B: 如果前端传的是具体的题目对象列表 (假设你扩展了 SurveyCreate 模型)
        # 如果你希望在保存问卷时自动保存新题目到库：
        if hasattr(survey_data, 'questions') and isinstance(survey_data.questions, list):
            for idx, q_item in enumerate(survey_data.questions):
                # 如果是新题目对象(QuestionCreate)，先存入题库
                if isinstance(q_item, QuestionCreate):
                    saved_q = await SurveyService.save_question_to_library(q_item, user_id, db)
                    final_question_refs.append(SurveyQuestionRef(question_id=saved_q.id, order=idx + 1))
                # 如果已经是引用格式
                elif isinstance(q_item, SurveyQuestionRef):
                    final_question_refs.append(q_item)

        survey = Survey(
            survey_id=SurveyService.generate_survey_id(),
            user_id=user_id,
            title=survey_data.title,
            description=survey_data.description,
            questions=final_question_refs,  
            allow_anonymous=survey_data.allow_anonymous,
            deadline=survey_data.deadline
        )
        
        # 显式转换 ObjectId 存储
        survey_dict = survey.model_dump(by_alias=True, exclude={"id"})
        result = await db.surveys.insert_one(survey_dict)
        survey.id = result.inserted_id
        return survey


    @staticmethod
    async def get_survey_full_details(survey_id: str, db) -> Optional[Dict[str, Any]]:
        """获取问卷完整内容（彻底修复 ObjectId 问题）"""
        survey_doc = await db.surveys.find_one({"survey_id": survey_id})
        if not survey_doc:
            return None
        
        # 1. 提取题目
        question_refs = survey_doc.get("questions", [])
        ordered_questions = []
    
        if question_refs:
            # 按 order 排序
            sorted_refs = sorted(question_refs, key=lambda x: x.get("order", 0))
            
            q_ids = [ref.get("question_id") for ref in sorted_refs if ref.get("question_id")]
            if q_ids:
                questions_cursor = db.questions.find({"_id": {"$in": q_ids}})
                q_map = {str(doc["_id"]): doc async for doc in questions_cursor}
                
                for ref in sorted_refs:
                    q_id_str = str(ref.get("question_id"))
                    if q_id_str in q_map:
                        q = q_map[q_id_str].copy()
                        q["id"] = q_id_str
                        q["order"] = ref.get("order", 0)  # ⭐ 设置 order
                        q["question_order"] = ref.get("order", 0)  # ⭐ 兼容字段
                        ordered_questions.append(q)
    
        # 2. 回填题目列表
        survey_doc["questions"] = ordered_questions
        
        # 3. 递归转换所有 ObjectId 字段
        cleaned_doc = SurveyService.convert_ids(survey_doc)
        
        # 4. 确保外层有 id 字段
        cleaned_doc["id"] = cleaned_doc.get("_id", "")
        
        return cleaned_doc

    @staticmethod
    async def get_question_usage(question_id: ObjectId, db) -> List[Dict]:
        """查看题目被哪些问卷使用"""
        # ⭐ 使用 questions.question_id 查询
        cursor = db.surveys.find(
            {"questions.question_id": question_id},
            {"title": 1, "survey_id": 1, "is_published": 1}
        )
        return [{"title": d["title"], "survey_id": d["survey_id"]} async for d in cursor]

    # ==================== 填写与统计 (Response & Stats) ====================

    @staticmethod
    async def submit_response(
        survey_id: str,
        response_data: ResponseCreate,
        user_id: Optional[ObjectId],
        db
    ) -> Dict:
        # 1. 获取问卷
        survey_doc = await db.surveys.find_one({"survey_id": survey_id})
        if not survey_doc:
            raise ValueError("Survey not found")
    
        # 2. 补全答案信息
        enriched_answers = []
        for ans in response_data.answers:
            # 即使前端没传 root_question_id，后端在这里补齐
            q_doc = await db.questions.find_one({"_id": ObjectId(ans.question_id)})
            
            # 核心逻辑：找父级 ID，找不到就用当前 ID 作为 root
            root_id = q_doc.get("parent_id") or q_doc["_id"] if q_doc else ans.question_id
            
            enriched_answers.append({
                "question_id": ObjectId(ans.question_id),
                "root_question_id": ObjectId(root_id),
                "answer": ans.answer
            })
    
        # 3. 构造 Response 文档
        new_response = {
            "survey_id": survey_doc["_id"],  # 注意：这里存的是 ObjectId
            "user_id": user_id,
            "answers": enriched_answers,
            "submitted_at": datetime.now()
        }
    
        result = await db.responses.insert_one(new_response)
        return {"message": "提交成功", "id": str(result.inserted_id)}

    @staticmethod
    async def get_cross_survey_stats(root_question_id: ObjectId, db) -> Dict[str, Any]:
        """跨问卷统计（支持版本聚合）"""
        # 如果传入的是某个版本的 ID，先溯源到根 ID
        q_info = await db.questions.find_one({"_id": root_question_id})
        actual_root_id = q_info.get("parent_id") or root_question_id if q_info else root_question_id

        pipeline = [
            {"$unwind": "$answers"},
            # 匹配所有版本共有的 root_question_id
            {"$match": {"answers.root_question_id": actual_root_id}},
            {"$group": {
                "_id": "$answers.answer",
                "count": {"$sum": 1}
            }},
            {"$sort": {"count": -1}}
        ]
        
        stats_cursor = db.responses.aggregate(pipeline)
        stats = [doc async for doc in stats_cursor]
        
        return {
            "root_question_id": str(actual_root_id),
            "question_title": q_info["title"] if q_info else "未知题目",
            "total_responses": sum(s["count"] for s in stats),
            "distribution": stats
        }
    
    @staticmethod
    async def get_user_surveys_with_metrics(
        user_id: Union[str, ObjectId], 
        db, 
        page: int = 1, 
        page_size: int = 100
    ) -> Dict[str, Any]:
        """获取用户的问卷列表并统计基础指标"""
        
        # 构建查询条件（同时支持字符串和 ObjectId 格式）
        query = {
            "$or": [
                {"user_id": user_id},  # 字符串格式
                {"user_id": ObjectId(user_id) if isinstance(user_id, str) else user_id}  # ObjectId 格式
            ]
        }
        
        # 如果 user_id 是 ObjectId，也尝试字符串查询
        if isinstance(user_id, ObjectId):
            query["$or"].append({"user_id": str(user_id)})
        
        # 获取总数
        total = await db.surveys.count_documents(query)
        
        # 查询问卷
        cursor = db.surveys.find(query).sort("created_at", -1)
        cursor.skip((page - 1) * page_size).limit(page_size)
        
        surveys = await cursor.to_list(length=page_size)
        
        # 统计每份问卷的指标
        for s in surveys:
            # 内部 ID 转换
            s["_id_str"] = str(s["_id"])
            
            # 确保 survey_id 字段存在
            if "survey_id" not in s:
                s["survey_id"] = str(s["_id"])[:8]  # 生成一个短ID
            
            # 计算题目数量
            # 兼容旧字段 question_ids 和新字段 questions
            if "questions" in s:
                s["question_count"] = len(s.get("questions", []))
            elif "question_ids" in s:
                s["question_count"] = len(s.get("question_ids", []))
            else:
                s["question_count"] = 0
            
            # 统计回答数量
            response_count = await db.responses.count_documents({
                "survey_id": s["_id"]
            })
            
            # 如果查不到，尝试用短码查询（兼容旧数据）
            if response_count == 0:
                response_count = await db.responses.count_documents({
                    "survey_id": s.get("survey_id")
                })
            
            s["response_count"] = response_count
        
        return {
            "surveys": surveys, 
            "total": total,
            "page": page,
            "page_size": page_size
        }

    # ==================== 辅助方法 (Helpers) ====================

    @staticmethod
    async def check_survey_ownership(survey_id: str, user_id: ObjectId, db) -> bool:
        """权限检查"""
        survey_doc = await db.surveys.find_one({"survey_id": survey_id})
        if not survey_doc: return False
        return str(survey_doc["user_id"]) == str(user_id)

    @staticmethod
    async def publish_survey(survey_id: str, user_id: ObjectId, db) -> bool:
        """发布问卷"""
        if not await SurveyService.check_survey_ownership(survey_id, user_id, db):
            raise PermissionError("No permission")
        
        result = await db.surveys.update_one(
            {"survey_id": survey_id},
            {"$set": {"is_published": True}}
        )
        return result.modified_count > 0
    
    @staticmethod
    def get_ordered_questions(question_refs: List[dict], question_docs: List[dict]) -> List[dict]:
        """根据 order 排序题目"""
        q_map = {str(q['_id']): q for q in question_docs}
        
        ordered = []
        for ref in question_refs:
            q_id = ref.get("question_id")
            if q_id and str(q_id) in q_map:
                q = q_map[str(q_id)].copy()
                q["order"] = ref.get("order", 0)
                ordered.append(q)
        
        return ordered

    @staticmethod
    async def get_questions_with_logic(survey_id: str, db):
        """获取带跳转逻辑的题目列表"""
        survey_doc = await db.surveys.find_one({"survey_id": survey_id})
        if not survey_doc:
            return []
        
        # ⭐ 使用 questions 字段
        question_refs = survey_doc.get("questions", [])
        question_refs.sort(key=lambda x: x.get("order", 0))
        
        q_ids = [ref.get("question_id") for ref in question_refs if ref.get("question_id")]
        
        cursor = db.questions.find({"_id": {"$in": q_ids}})
        question_docs = await cursor.to_list(None)
        
        # 按 order 排序
        return SurveyService.get_ordered_questions(question_refs, question_docs)
    
    @staticmethod
    async def get_next_question_after_answer(
        current_question: dict,
        answer: Any,
        survey_id: str,
        db
    ):
        """
        重构版：获取下一题
        """
        # 获取该问卷环境下排序后的题目序列
        questions = await SurveyService.get_questions_with_logic(survey_id, db)
        
        return LogicService.get_next_question(current_question, answer, questions)
    
    @staticmethod
    async def get_survey_with_stats(survey_id: str, db) -> Optional[Dict[str, Any]]:
        """获取问卷详情及统计"""
        survey_doc = await db.surveys.find_one({"survey_id": survey_id})
        if not survey_doc:
            return None
        
        survey_doc["id"] = str(survey_doc["_id"])
        # ⭐ 使用 questions 字段
        survey_doc["question_count"] = len(survey_doc.get("questions", []))
        survey_doc["response_count"] = await db.responses.count_documents(
            {"survey_id": survey_doc["_id"]}
        )
        
        return survey_doc
    
    @staticmethod
    async def get_public_survey_with_questions(survey_id: str, db) -> Dict[str, Any]:
        """获取公开问卷内容（用于用户填写）"""
        result = await SurveyService.get_survey_full_details(survey_id, db)
        if not result:
            raise ValueError("问卷不存在")
        
        if not result.get("is_published"):
            raise ValueError("问卷尚未发布")
        
        questions = result.get("questions", [])
        
        # 确保每个题目都有必要的字段
        for idx, q in enumerate(questions):
            # 确保 id 存在
            if not q.get("id"):
                q["id"] = str(q.get("_id", ""))
            
            # 确保 order 存在
            if q.get("order") is None:
                q["order"] = idx + 1
            q["question_order"] = q["order"]
            
            # 确保 options 是数组
            if "options" not in q or q["options"] is None:
                q["options"] = []
            
            # 确保 logic_rules 是数组
            if "logic_rules" not in q or q["logic_rules"] is None:
                q["logic_rules"] = []
        
        result["questions"] = questions
        
        
        return result