"""
问卷服务模块
提供问卷相关的业务逻辑处理
"""
from typing import List, Dict, Any, Optional, Tuple, Union
from datetime import datetime, timedelta
from bson import ObjectId
import random
import string

from models import (
    Survey, Question, Response, TempResponse,
    SurveyCreate, SurveyUpdate, SurveyResponse,
    QuestionCreate, QuestionUpdate, QuestionResponse,
    Answer, ResponseCreate
)


class SurveyService:
    """问卷服务类"""
    
    @staticmethod
    def generate_survey_id(length: int = 8) -> str:
        """生成唯一的问卷ID"""
        characters = string.ascii_lowercase + string.digits
        return ''.join(random.choices(characters, k=length))
    
    @staticmethod
    async def create_survey(
        survey_data: SurveyCreate,
        user_id: ObjectId,
        db
    ) -> Survey:
        """创建问卷"""
        # 1. 初始化模型对象
        survey = Survey(
            survey_id=SurveyService.generate_survey_id(),
            user_id=user_id,
            title=survey_data.title,
            description=survey_data.description,
            allow_anonymous=survey_data.allow_anonymous,
            is_published=False,
            is_active=True,
            deadline=survey_data.deadline,
            created_at=datetime.now()
        )
        
        # 2. 将模型转为字典
        survey_dict = survey.dict(by_alias=True)
        
        if "_id" in survey_dict:
            del survey_dict["_id"]
        
        # 3. 执行插入
        result = await db.surveys.insert_one(survey_dict)
        
        # 4. 将生成的 ID 赋值回对象
        survey.id = result.inserted_id
        
        return survey
    
    @staticmethod
    async def get_survey_with_stats(
        survey_id: str,
        db
    ) -> Optional[Dict[str, Any]]:
        """
        获取问卷详情，包含统计信息
        
        Args:
            survey_id: 问卷ID
            db: 数据库连接
            
        Returns:
            包含统计信息的问卷数据
        """
        survey_doc = await db.surveys.find_one({"survey_id": survey_id})
        if not survey_doc:
            return None
        
        # 转换为模型
        survey = Survey(**survey_doc)
        
        # 统计题目数量
        question_count = await db.questions.count_documents(
            {"survey_id": survey.id}
        )
        
        # 统计回答数量
        response_count = await db.responses.count_documents(
            {"survey_id": survey.id}
        )
        
        # 获取所有题目
        questions_cursor = db.questions.find(
            {"survey_id": survey.id}
        ).sort("question_order", 1)
        
        questions = []
        async for q_doc in questions_cursor:
            question = Question(**q_doc)
            # 统计每题的回答数量
            q_response_count = await SurveyService.get_question_response_count(
                question.id, db
            )
            questions.append({
                "id": str(question.id),
                "question_order": question.question_order,
                "type": question.type,
                "title": question.title,
                "is_required": question.is_required,
                "options": [opt.dict() for opt in question.options],
                "validation": question.validation.dict() if question.validation else None,
                "logic_rules": [rule.dict() for rule in question.logic_rules],
                "response_count": q_response_count
            })
        
        return {
            "id": str(survey.id),
            "survey_id": survey.survey_id,
            "title": survey.title,
            "description": survey.description,
            "allow_anonymous": survey.allow_anonymous,
            "is_published": survey.is_published,
            "is_active": survey.is_active,  #
            "deadline": survey.deadline,
            "created_at": survey.created_at,
            "question_count": question_count,
            "response_count": response_count,
            "questions": questions
        }
    
    @staticmethod
    async def get_question_response_count(
        question_id: ObjectId,
        db
    ) -> int:
        """获取某个题目的回答数量"""
        pipeline = [
            {"$match": {"answers.question_id": str(question_id)}},
            {"$count": "total"}
        ]
        
        result = await db.responses.aggregate(pipeline).to_list(None)
        return result[0]["total"] if result else 0
    
    @staticmethod
    async def check_survey_ownership(
        survey_id: str,
        user_id: ObjectId,
        db
    ) -> bool:
        """检查用户是否有权限操作问卷"""
        survey_doc = await db.surveys.find_one({"survey_id": survey_id})
        if not survey_doc:
            return False
        
        return str(survey_doc["user_id"]) == str(user_id)
    
    @staticmethod
    async def can_survey_be_filled(
        survey_id: str,
        db
    ) -> Tuple[bool, str]:
        """检查问卷是否可以填写"""
        survey_doc = await db.surveys.find_one({"survey_id": survey_id})
        if not survey_doc:
            return False, "问卷不存在"
        
        survey = Survey(**survey_doc)
        
        # 检查是否发布
        if not survey.is_published:
            return False, "问卷未发布"
        
        # 检查是否被手动关闭
        if not survey.is_active:
            return False, "问卷已由创建者手动关闭"
        
        # 检查截止时间
        if survey.deadline and survey.deadline < datetime.now():
            return False, "问卷已过期"
        
        return True, ""
    
    @staticmethod
    async def update_survey(
        survey_id: str,
        survey_data: SurveyUpdate,
        user_id: ObjectId,
        db
    ) -> bool:
        """
        更新问卷
        
        Returns:
            是否更新成功
        """
        # 检查权限
        if not await SurveyService.check_survey_ownership(survey_id, user_id, db):
            raise PermissionError("No permission to modify this survey")
        
        # 构建更新数据
        update_data = {k: v for k, v in survey_data.dict().items() if v is not None}
        
        if update_data:
            result = await db.surveys.update_one(
                {"survey_id": survey_id},
                {"$set": update_data}
            )
            return result.modified_count > 0
        
        return True
    
    @staticmethod
    async def publish_survey(
        survey_id: str,
        user_id: ObjectId,
        db
    ) -> bool:
        """
        发布问卷
        
        Returns:
            是否发布成功
        """
        # 检查权限
        if not await SurveyService.check_survey_ownership(survey_id, user_id, db):
            raise PermissionError("No permission to publish this survey")
        
        survey_doc = await db.surveys.find_one({"survey_id": survey_id})
        if not survey_doc:
            raise ValueError("Survey not found")
        
        # 检查是否有题目
        question_count = await db.questions.count_documents(
            {"survey_id": survey_doc["_id"]}
        )
        if question_count == 0:
            raise ValueError("Cannot publish survey with no questions")
        
        result = await db.surveys.update_one(
            {"survey_id": survey_id},
            {"$set": {"is_published": True}}
        )
        
        return result.modified_count > 0
    
    @staticmethod
    async def close_survey(
        survey_id: str,
        user_id: ObjectId,
        db
    ) -> bool:
        """关闭问卷"""
        if not await SurveyService.check_survey_ownership(survey_id, user_id, db):
            raise PermissionError("No permission to close this survey")
        
        result = await db.surveys.update_one(
            {"survey_id": survey_id},
            {"$set": {"is_active": False}}
        )
        
        return result.modified_count > 0
    
    @staticmethod
    async def copy_survey(
        original_survey_id: str,
        new_user_id: ObjectId,
        new_title: Optional[str] = None,
        db = None
    ) -> Dict[str, Any]:
        """复制问卷"""
        # 获取原问卷
        original_doc = await db.surveys.find_one(
            {"survey_id": original_survey_id}
        )
        if not original_doc:
            raise ValueError("Original survey not found")
        
        original_survey = Survey(**original_doc)
        
        # 创建新问卷
        new_survey = Survey(
            survey_id=SurveyService.generate_survey_id(),
            user_id=new_user_id,
            title=new_title or f"Copy of {original_survey.title}",
            description=original_survey.description,
            allow_anonymous=original_survey.allow_anonymous,
            is_published=False,
            deadline=None,
            created_at=datetime.now()
        )
        
        result = await db.surveys.insert_one(new_survey.dict(by_alias=True))
        new_survey.id = result.inserted_id
        
        # 复制所有题目
        questions_cursor = db.questions.find(
            {"survey_id": original_survey.id}
        ).sort("question_order", 1)
        
        async for q_doc in questions_cursor:
            original_question = Question(**q_doc)
            new_question = Question(
                survey_id=new_survey.id,
                question_order=original_question.question_order,
                type=original_question.type,
                title=original_question.title,
                is_required=original_question.is_required,
                options=original_question.options,
                validation=original_question.validation,
                logic_rules=original_question.logic_rules
            )
            await db.questions.insert_one(new_question.dict(by_alias=True))
        
        return {
            "survey_id": new_survey.survey_id,
            "title": new_survey.title,
            "id": str(new_survey.id)
        }
    
    @staticmethod
    async def add_question(
        survey_id: str,
        question_data: QuestionCreate,
        user_id: ObjectId,
        db
    ) -> Question:
        """添加题目"""
        # 检查权限
        if not await SurveyService.check_survey_ownership(survey_id, user_id, db):
            raise PermissionError("No permission to modify this survey")
        
        survey_doc = await db.surveys.find_one({"survey_id": survey_id})
        if not survey_doc:
            raise ValueError("Survey not found")
        
        # 检查题目序号是否已存在
        existing = await db.questions.find_one({
            "survey_id": survey_doc["_id"],
            "question_order": question_data.question_order
        })
        
        if existing:
            # 如果存在，后移其他题目
            await db.questions.update_many(
                {
                    "survey_id": survey_doc["_id"],
                    "question_order": {"$gte": question_data.question_order}
                },
                {"$inc": {"question_order": 1}}
            )
        
        # 创建题目
        question = Question(
            survey_id=survey_doc["_id"],
            question_order=question_data.question_order,
            type=question_data.type,
            title=question_data.title,
            is_required=question_data.is_required,
            options=question_data.options,
            validation=question_data.validation,
            logic_rules=question_data.logic_rules
        )
        
        result = await db.questions.insert_one(question.dict(by_alias=True))
        question.id = result.inserted_id
        
        return question
    
    @staticmethod
    async def get_questions(
        survey_id: str,
        user_id: ObjectId,
        db
    ) -> List[QuestionResponse]:
        """获取问卷的所有题目"""
        # 检查权限
        if not await SurveyService.check_survey_ownership(survey_id, user_id, db):
            raise PermissionError("No permission to view this survey")
        
        survey_doc = await db.surveys.find_one({"survey_id": survey_id})
        if not survey_doc:
            raise ValueError("Survey not found")
        
        questions = []
        cursor = db.questions.find(
            {"survey_id": survey_doc["_id"]}
        ).sort("question_order", 1)
        
        async for q_doc in cursor:
            question = Question(**q_doc)
            questions.append(QuestionResponse(
                id=str(question.id),
                survey_id=str(question.survey_id),
                question_order=question.question_order,
                type=question.type,
                title=question.title,
                is_required=question.is_required,
                options=question.options,
                validation=question.validation,
                logic_rules=question.logic_rules
            ))
        
        return questions
    
    @staticmethod
    async def get_public_survey(
        survey_id: str,
        db
    ) -> Dict[str, Any]:
        """获取公开问卷（用于填写）"""
        # 检查问卷是否可以填写
        can_fill, error_msg = await SurveyService.can_survey_be_filled(survey_id, db)
        if not can_fill:
            raise ValueError(error_msg)
        
        survey_doc = await db.surveys.find_one({"survey_id": survey_id})
        survey = Survey(**survey_doc)
        
        # 获取题目
        questions = []
        cursor = db.questions.find(
            {"survey_id": survey.id}
        ).sort("question_order", 1)
        
        async for q_doc in cursor:
            question = Question(**q_doc)
            questions.append({
                "id": str(question.id),
                "question_order": question.question_order,
                "type": question.type,
                "title": question.title,
                "is_required": question.is_required,
                "options": [opt.dict() for opt in question.options],
                "validation": question.validation.dict() if question.validation else None,
                "logic_rules": [rule.dict() for rule in question.logic_rules]
            })
        
        return {
            "survey_id": survey.survey_id,
            "title": survey.title,
            "description": survey.description,
            "allow_anonymous": survey.allow_anonymous,
            "questions": questions
        }
    
    @staticmethod
    async def submit_response(
        survey_id: str,
        response_data: ResponseCreate,
        user_id: Optional[ObjectId],
        db
    ) -> Response:
        """提交问卷回答"""
        # 检查问卷是否可以填写
        can_fill, error_msg = await SurveyService.can_survey_be_filled(survey_id, db)
        if not can_fill:
            raise ValueError(error_msg)
        
        survey_doc = await db.surveys.find_one({"survey_id": survey_id})
        if not survey_doc:
            raise ValueError("Survey not found")
        
        survey = Survey(**survey_doc)
        
        # 如果不允许匿名且用户未登录，抛出错误
        if not survey.allow_anonymous and not user_id:
            raise PermissionError("This survey requires login")
        
        # 获取所有题目进行验证
        questions = []
        cursor = db.questions.find({"survey_id": survey.id})
        async for q_doc in cursor:
            questions.append(Question(**q_doc))
        
        # 验证所有回答
        from services.logic_service import LogicService
        
        for question in questions:
            # 找到对应的答案
            answer = None
            for a in response_data.answers:
                if str(a.question_id) == str(question.id):
                    answer = a.answer
                    break
            
            is_valid, error_msg = LogicService.validate_answer(
                question.dict(), answer
            )
            if not is_valid:
                raise ValueError(f"Question {question.question_order}: {error_msg}")
        
        # 保存回答
        response = Response(
            survey_id=survey.id,
            user_id=user_id if not survey.allow_anonymous else None,
            answers=response_data.answers,
            submitted_at=datetime.now()
        )
        
        result = await db.responses.insert_one(response.dict(by_alias=True))
        response.id = result.inserted_id
        
        return response
    
    @staticmethod
    async def get_survey_summary(
        survey_id: str,
        db
    ) -> Dict[str, Any]:
        """获取问卷摘要信息"""
        survey_doc = await db.surveys.find_one({"survey_id": survey_id})
        if not survey_doc:
            return None
        
        survey = Survey(**survey_doc)
        
        # 获取统计信息
        question_count = await db.questions.count_documents(
            {"survey_id": survey.id}
        )
        response_count = await db.responses.count_documents(
            {"survey_id": survey.id}
        )
        
        # 获取回答趋势（最近7天）
        seven_days_ago = datetime.now() - timedelta(days=7)
        recent_responses = []
        cursor = db.responses.find({
            "survey_id": survey.id,
            "submitted_at": {"$gte": seven_days_ago}
        })
        async for r_doc in cursor:
            recent_responses.append(r_doc)
        
        # 按天统计
        daily_counts = {}
        for response in recent_responses:
            date_key = response["submitted_at"].strftime("%Y-%m-%d")
            daily_counts[date_key] = daily_counts.get(date_key, 0) + 1
        
        return {
            "survey_id": survey.survey_id,
            "title": survey.title,
            "created_at": survey.created_at,
            "is_published": survey.is_published,
            "is_active": survey.is_active,  #
            "deadline": survey.deadline,
            "question_count": question_count,
            "response_count": response_count,
            "daily_response_trend": daily_counts
        }
    
    @staticmethod
    async def get_user_surveys_with_metrics(
        user_id: ObjectId,
        db,
        page: int = 1,
        page_size: int = 10
    ) -> Dict[str, Any]:
        """获取用户的所有问卷，包含各项指标"""
        skip = (page - 1) * page_size
        user_id = str(user_id)
        # 获取总数
        total = await db.surveys.count_documents({"user_id": user_id})
        
        # 获取问卷列表
        surveys = []
        cursor = db.surveys.find(
            {"user_id": user_id}
        ).sort("created_at", -1).skip(skip).limit(page_size)
        
        async for survey_doc in cursor:
            survey = Survey(**survey_doc)
            
            # 统计各指标
            question_count = await db.questions.count_documents(
                {"survey_id": survey.id}
            )
            response_count = await db.responses.count_documents(
                {"survey_id": survey.id}
            )
            
            surveys.append({
                "id": str(survey.id),
                "survey_id": survey.survey_id,
                "title": survey.title,
                "description": survey.description,
                "allow_anonymous": survey.allow_anonymous,
                "is_published": survey.is_published,
                "is_active": survey.is_active,  #
                "deadline": survey.deadline,
                "created_at": survey.created_at,
                "question_count": question_count,
                "response_count": response_count,
                "share_url": f"/survey/{survey.survey_id}"
            })
        
        return {
            "total": total,
            "page": page,
            "page_size": page_size,
            "total_pages": (total + page_size - 1) // page_size,
            "surveys": surveys
        }