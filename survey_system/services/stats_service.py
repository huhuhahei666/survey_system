"""
统计服务模块 - 支持题库化架构
"""
from typing import Dict, Any, List, Optional
from bson import ObjectId


class StatsService:
    """统计服务 (支持题库化架构)"""
    
    @staticmethod
    async def get_survey_stats(survey_id: str, db) -> Dict[str, Any]:
        """获取问卷的完整统计数据"""
        
        # 1. 获取问卷文档
        survey_doc = await db.surveys.find_one({
            "$or": [
                {"survey_id": survey_id},
                {"_id": ObjectId(survey_id) if ObjectId.is_valid(survey_id) else None}
            ]
        })
        
        if not survey_doc:
            return {"error": "问卷不存在"}
    
        survey_oid = survey_doc["_id"]
    
        # 2. 获取该问卷引用的题目列表
        questions = await StatsService._get_survey_questions(survey_doc, db)
    
        # 3. 查询该问卷的所有回答
        responses = await db.responses.find({"survey_id": survey_oid}).to_list(None)
        total_responses = len(responses)
    
        if not questions:
            return {
                "survey_id": survey_id,
                "survey_title": survey_doc.get("title"),
                "total_responses": total_responses,
                "questions": [],
                "msg": "该问卷尚未添加题目"
            }
        
        stats = {
            "survey_id": survey_id,
            "survey_title": survey_doc.get("title"),
            "total_responses": total_responses,
            "questions": []
        }
    
        # 4. 遍历题目计算统计
        for question in questions:
            q_stats = await StatsService.get_question_stats(
                question, responses, total_responses
            )
            stats["questions"].append(q_stats)
    
        return stats
    
    @staticmethod
    async def _get_survey_questions(survey_doc: dict, db) -> List[dict]:
        """从问卷文档中获取排序后的题目列表"""
        
        questions = []
        
        # 优先使用 questions 字段（新格式）
        if "questions" in survey_doc and survey_doc["questions"]:
            question_refs = survey_doc["questions"]
            # 按 order 排序
            question_refs.sort(key=lambda x: x.get("order", 0))
            
            for ref in question_refs:
                q_id = ref.get("question_id")
                if q_id:
                    q = await db.questions.find_one({"_id": q_id})
                    if q:
                        q["_id"] = str(q["_id"])
                        q["order"] = ref.get("order", 0)
                        questions.append(q)
        
        # 兼容旧格式 question_ids
        elif "question_ids" in survey_doc and survey_doc["question_ids"]:
            for idx, q_id in enumerate(survey_doc["question_ids"]):
                q = await db.questions.find_one({"_id": q_id})
                if q:
                    q["_id"] = str(q["_id"])
                    q["order"] = idx
                    questions.append(q)
        
        return questions
    
    @staticmethod
    async def get_question_stats(
        question: dict,
        responses: List[dict],
        total_responses: int
    ) -> Dict[str, Any]:
        """单题统计"""
        q_type = question.get('type', 'text')
        
        # 确保 _id 是字符串
        q_id_str = str(question['_id'])
        
        # 根据类型分发统计
        if q_type == 'single':
            return StatsService._single_stats(question, responses, total_responses)
        elif q_type == 'multiple':
            return StatsService._multiple_stats(question, responses)
        elif q_type == 'text':
            return StatsService._text_stats(question, responses)
        elif q_type == 'number':
            return StatsService._number_stats(question, responses)
        
        return {
            "type": q_type, 
            "question_id": q_id_str,
            "title": question.get('title', ''),
            "data": {}
        }

    # ==================== 统计核心逻辑 ====================

    @staticmethod
    def _single_stats(question: dict, responses: List[dict], total: int) -> Dict:
        options = question.get('options', [])
        q_id_str = str(question['_id'])
        
        # 初始化计数
        counts = {}
        for opt in options:
            if isinstance(opt, dict):
                val = str(opt.get('value', opt.get('text', '')))
                counts[val] = 0
            else:
                counts[str(opt)] = 0
        
        actual_answer_count = 0
        
        for response in responses:
            for answer in response.get('answers', []):
                if str(answer.get('question_id', '')) == q_id_str:
                    ans_val = str(answer.get('answer', ''))
                    if ans_val in counts:
                        counts[ans_val] += 1
                        actual_answer_count += 1
                    break  # 每个回答只处理一次
        
        # 构建结果
        percentages = []
        for opt in options:
            if isinstance(opt, dict):
                val = str(opt.get('value', opt.get('text', '')))
                text = opt.get('text', val)
            else:
                val = str(opt)
                text = val
            
            count = counts.get(val, 0)
            percentages.append({
                "option_text": text,
                "option_value": val,
                "count": count,
                "percentage": round(count / total * 100, 2) if total > 0 else 0
            })
        
        return {
            "type": "single",
            "question_id": q_id_str,
            "title": question.get('title', ''),
            "data": percentages,
            "total_answered": actual_answer_count
        }

    @staticmethod
    def _multiple_stats(question: dict, responses: List[dict]) -> Dict:
        options = question.get('options', [])
        q_id_str = str(question['_id'])
        
        # 初始化计数
        counts = {}
        for opt in options:
            if isinstance(opt, dict):
                val = str(opt.get('value', opt.get('text', '')))
                counts[val] = 0
            else:
                counts[str(opt)] = 0
        
        total_respondents = 0
        
        for response in responses:
            for answer in response.get('answers', []):
                if str(answer.get('question_id', '')) == q_id_str:
                    ans_val = answer.get('answer')
                    if isinstance(ans_val, list):
                        total_respondents += 1
                        for ans in ans_val:
                            ans_str = str(ans)
                            if ans_str in counts:
                                counts[ans_str] += 1
                    elif ans_val:
                        total_respondents += 1
                        ans_str = str(ans_val)
                        if ans_str in counts:
                            counts[ans_str] += 1
                    break
        
        # 构建结果
        data = []
        for opt in options:
            if isinstance(opt, dict):
                val = str(opt.get('value', opt.get('text', '')))
                text = opt.get('text', val)
            else:
                val = str(opt)
                text = val
            
            count = counts.get(val, 0)
            data.append({
                "option_text": text,
                "option_value": val,
                "count": count,
                "percentage": round(count / total_respondents * 100, 2) if total_respondents > 0 else 0
            })
        
        return {
            "type": "multiple",
            "question_id": q_id_str,
            "title": question.get('title', ''),
            "data": data,
            "total_respondents": total_respondents
        }

    @staticmethod
    def _text_stats(question: dict, responses: List[dict]) -> Dict:
        answers = []
        q_id_str = str(question['_id'])
        
        for response in responses:
            for answer in response.get('answers', []):
                if str(answer.get('question_id', '')) == q_id_str:
                    ans_val = answer.get('answer')
                    if ans_val:
                        answers.append(str(ans_val))
                    break
        
        return {
            "type": "text",
            "question_id": q_id_str,
            "title": question.get('title', ''),
            "answers": answers[:100],
            "total_count": len(answers)
        }

    @staticmethod
    def _number_stats(question: dict, responses: List[dict]) -> Dict:
        nums = []
        q_id_str = str(question['_id'])
        
        for response in responses:
            for answer in response.get('answers', []):
                if str(answer.get('question_id', '')) == q_id_str:
                    try:
                        val = float(answer.get('answer', 0))
                        nums.append(val)
                    except (ValueError, TypeError):
                        continue
                    break
        
        if nums:
            return {
                "type": "number",
                "question_id": q_id_str,
                "title": question.get('title', ''),
                "total_count": len(nums),
                "sum": round(sum(nums), 2),
                "average": round(sum(nums) / len(nums), 2),
                "max": max(nums),
                "min": min(nums)
            }
        else:
            return {
                "type": "number",
                "question_id": q_id_str,
                "title": question.get('title', ''),
                "total_count": 0,
                "sum": 0,
                "average": 0,
                "max": 0,
                "min": 0
            }
    
    @staticmethod
    async def get_cross_survey_stats(question_id: str, db) -> Dict[str, Any]:
        """跨问卷统计（需求八）"""
        try:
            q_id = ObjectId(question_id)
        except:
            return {"error": "Invalid question ID"}
        
        # 获取题目信息
        question = await db.questions.find_one({"_id": q_id})
        if not question:
            return {"error": "Question not found"}
        
        # 获取所有使用该题目的问卷
        surveys_cursor = db.surveys.find(
            {"questions.question_id": q_id},
            {"survey_id": 1, "title": 1}
        )
        surveys_using = await surveys_cursor.to_list(length=100)
        
        # 获取所有相关回答
        responses = await db.responses.find(
            {"answers.question_id": q_id}
        ).to_list(None)
        
        # 使用单题统计方法
        stats = await StatsService.get_question_stats(
            question, responses, len(responses)
        )
        
        stats["is_global"] = True
        stats["surveys_count"] = len(surveys_using)
        stats["surveys"] = [
            {"id": s["survey_id"], "title": s["title"]} 
            for s in surveys_using
        ]
        
        return stats