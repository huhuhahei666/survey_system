from typing import Dict, Any, List
from bson import ObjectId

class StatsService:
    """统计服务"""
    
    @staticmethod
    async def get_survey_stats(survey_id: str, db) -> Dict[str, Any]:
        # 1. 找到问卷文档
        survey_doc = await db.surveys.find_one({
            "$or": [
                {"survey_id": survey_id},  # 匹配字符串ID 'd3q7392s'
                {"_id": ObjectId(survey_id) if ObjectId.is_valid(survey_id) else None} # 匹配ObjectId
            ]
        })
        
        if not survey_doc:
            return {"error": "问卷不存在"}
    
        # 关键：获取该问卷在数据库中真正的唯一 ObjectId
        survey_oid = survey_doc["_id"]
    
        # 2. 查询属于这个 ObjectId 的题目
        questions = await db.questions.find({"survey_id": survey_oid}).sort("question_order", 1).to_list(None)
    
        # 3. 查询属于这个 ObjectId 的回答
        responses = await db.responses.find({"survey_id": survey_oid}).to_list(None)
    
        # 如果没有题目，直接返回，避免后续统计循环报错
        if not questions:
            return {
                "total_responses": len(responses),
                "questions": [],
                "msg": "该问卷尚未添加题目"
            }
        
        total_responses = len(responses)
    
        stats = {
            "total_responses": total_responses,
            "questions": []
        }
    
        for question in questions:
            q_stats = await StatsService.get_question_stats(
                question, responses, total_responses, db
            )
            stats["questions"].append(q_stats)
    
        return stats
    
    @staticmethod
    async def get_question_stats(
        question: dict,
        responses: List[dict],
        total_responses: int,
        db
    ) -> Dict[str, Any]:
        """
        获取单题统计
        """
        q_type = question['type']
        q_id = str(question['_id'])
        
        if q_type == 'single':
            return await StatsService._single_stats(question, responses, total_responses)
        elif q_type == 'multiple':
            return await StatsService._multiple_stats(question, responses)
        elif q_type == 'text':
            return await StatsService._text_stats(question, responses)
        elif q_type == 'number':
            return await StatsService._number_stats(question, responses)
        
        return {"type": q_type, "data": {}}
    
    @staticmethod
    async def _single_stats(question: dict, responses: List[dict], total: int) -> Dict:
        """单选题统计"""
        options = question.get('options', [])
        counts = {opt['value']: 0 for opt in options}
        
        for response in responses:
            for answer in response.get('answers', []):
                if str(answer['question_id']) == str(question['_id']):
                    ans = answer['answer']
                    if ans in counts:
                        counts[ans] += 1
        
        percentages = {}
        for opt in options:
            val = opt['value']
            count = counts[val]
            percentages[opt['text']] = {
                "count": count,
                "percentage": round(count / total * 100, 2) if total > 0 else 0
            }
        
        return {
            "type": "single",
            "question_id": str(question['_id']),
            "title": question['title'],
            "options": percentages,
            "total_answers": total
        }
    
    @staticmethod
    async def _multiple_stats(question: dict, responses: List[dict]) -> Dict:
        """多选题统计"""
        options = question.get('options', [])
        counts = {opt['value']: 0 for opt in options}
        total_selections = 0
        
        for response in responses:
            for answer in response.get('answers', []):
                if str(answer['question_id']) == str(question['_id']):
                    ans_list = answer['answer']
                    if isinstance(ans_list, list):
                        for ans in ans_list:
                            if ans in counts:
                                counts[ans] += 1
                                total_selections += 1
        
        percentages = {}
        for opt in options:
            val = opt['value']
            count = counts[val]
            percentages[opt['text']] = {
                "count": count,
                "percentage": round(count / total_selections * 100, 2) if total_selections > 0 else 0
            }
        
        return {
            "type": "multiple",
            "question_id": str(question['_id']),
            "title": question['title'],
            "options": percentages,
            "total_selections": total_selections
        }
    
    @staticmethod
    async def _text_stats(question: dict, responses: List[dict]) -> Dict:
        """文本填空统计"""
        answers = []
        
        for response in responses:
            for answer in response.get('answers', []):
                if str(answer['question_id']) == str(question['_id']):
                    answers.append(answer['answer'])
        
        return {
            "type": "text",
            "question_id": str(question['_id']),
            "title": question['title'],
            "answers": answers,
            "total_answers": len(answers)
        }
    
    @staticmethod
    async def _number_stats(question: dict, responses: List[dict]) -> Dict:
        """数字填空统计"""
        answers = []
        total = 0
        count = 0
        
        for response in responses:
            for answer in response.get('answers', []):
                if str(answer['question_id']) == str(question['_id']):
                    try:
                        num = float(answer['answer'])
                        answers.append(num)
                        total += num
                        count += 1
                    except (ValueError, TypeError):
                        pass
        
        average = total / count if count > 0 else 0
        
        return {
            "type": "number",
            "question_id": str(question['_id']),
            "title": question['title'],
            "answers": answers,
            "total_answers": count,
            "sum": total,
            "average": round(average, 2),
            "min": min(answers) if answers else None,
            "max": max(answers) if answers else None
        }