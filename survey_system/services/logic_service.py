from typing import List, Dict, Any, Optional, Union, Tuple
from bson import ObjectId
import operator

class LogicService:
    """跳转逻辑与验证服务"""
    
    @staticmethod
    def get_next_question(
        current_question: dict,
        answer: Any,
        all_questions: List[dict]
    ) -> Optional[dict]:
        """
        根据当前题目和答案确定下一题
        """
        next_order = None
        
        # 统一转换 logic_rules，确保无论是 dict 还是 Pydantic 对象都能读取
        raw_rules = current_question.get('logic_rules', [])
        logic_rules = []
        for r in raw_rules:
            if isinstance(r, dict):
                logic_rules.append(r)
            elif hasattr(r, 'model_dump'): # Pydantic v2
                logic_rules.append(r.model_dump())
            else:
                # 最后的保底尝试转换
                logic_rules.append(dict(r) if iter(r) else {})
    
        # 1. 匹配 logic_rules (优先逻辑)
        for rule in logic_rules:
            # 确保拿到的是 dict 后的标准读取方式
            cond_type = rule.get('condition_type', 'option')
            op = rule.get('operator', '==')
            target_val = rule.get('conditions')
            jump_target = rule.get('target')
    
            if target_val is None or jump_target is None:
                continue
    
            try:
                # 数值跳转逻辑
                if cond_type == 'number' and answer is not None:
                    num_answer = float(answer)
                    # target_val 可能是列表或单个值，按需求取第一个或直接转换
                    threshold = float(target_val[0]) if isinstance(target_val, list) else float(target_val)
                    
                    ops = {
                        '>': operator.gt, '<': operator.lt,
                        '>=': operator.ge, '<=': operator.le,
                        '==': operator.eq, '!=': operator.ne
                    }
                    
                    if ops.get(op, operator.eq)(num_answer, threshold):
                        next_order = jump_target
                        break
    
                # 选项跳转逻辑
                elif cond_type == 'option':
                    if op == 'contains':
                        # 处理多选题答案包含
                        ans_set = set(map(str, answer)) if isinstance(answer, list) else {str(answer)}
                        target_set = set(map(str, target_val)) if isinstance(target_val, list) else {str(target_val)}
                        if target_set.issubset(ans_set):
                            next_order = jump_target
                            break
                    elif op == '==':
                        if str(answer) == str(target_val):
                            next_order = jump_target
                            break
            except (ValueError, TypeError, ZeroDivisionError):
                continue

        # 2. 兼容旧的 Option 级直接跳转
        if next_order is None and current_question.get('type') == 'single':
            options = current_question.get('options', [])
            for opt in options:
                opt_val = opt.get('value') if isinstance(opt, dict) else getattr(opt, 'value', None)
                opt_next = opt.get('next_question') if isinstance(opt, dict) else getattr(opt, 'next_question', None)
                if opt_val is not None and str(opt_val) == str(answer) and opt_next:
                    next_order = opt_next
                    break

        # 3. 根据 next_order 找到题目对象
        if next_order is not None:
            for q in all_questions:
                # 使用 order 字段匹配
                q_order = q.get('order', q.get('question_order', 0))
                if q_order == next_order:
                    return q
        
        # 4. 默认逻辑：返回下一题
        current_order = current_question.get('order', current_question.get('question_order', 0))
        for q in all_questions:
            q_order = q.get('order', q.get('question_order', 0))
            if q_order > current_order:
                return q
        
        return None

    @staticmethod
    def validate_answer(question: dict, answer: Any) -> Tuple[bool, str]:
        """验证答案合法性"""
        is_required = question.get('is_required', False)
        if is_required:
            if answer is None or answer == "" or (isinstance(answer, list) and len(answer) == 0):
                return False, "此题必须回答"
        
        if not is_required and (answer is None or answer == ""):
            return True, ""

        q_type = question.get('type')
        validation = question.get('validation') or {}
        if not isinstance(validation, dict) and hasattr(validation, 'dict'):
            validation = validation.dict()

        if q_type == 'single':
            options = question.get('options', [])
            valid_vals = [str(opt.get('value') if isinstance(opt, dict) else getattr(opt, 'value', '')) 
                          for opt in options]
            if str(answer) not in valid_vals:
                return False, "无效的选项"
                    
        elif q_type == 'multiple':
            if not isinstance(answer, list):
                return False, "回答格式错误"
            
            count = len(answer)
            if validation.get('exact_choices') and count != validation['exact_choices']:
                return False, f"必须选择 {validation['exact_choices']} 个选项"
            if validation.get('min_choices') and count < validation['min_choices']:
                return False, f"至少选择 {validation['min_choices']} 个选项"
            if validation.get('max_choices') and count > validation['max_choices']:
                return False, f"最多选择 {validation['max_choices']} 个选项"
                    
        elif q_type == 'text':
            text_str = str(answer)
            length = len(text_str)
            if validation.get('min_length') and length < validation['min_length']:
                return False, f"最少输入 {validation['min_length']} 个字符"
            if validation.get('max_length') and length > validation['max_length']:
                return False, f"最多输入 {validation['max_length']} 个字符"
                    
        elif q_type == 'number':
            try:
                num = float(answer)
                if validation.get('must_be_integer') and not num.is_integer():
                    return False, "必须为整数"
                if validation.get('min_value') is not None and num < validation['min_value']:
                    return False, f"最小值不能小于 {validation['min_value']}"
                if validation.get('max_value') is not None and num > validation['max_value']:
                    return False, f"最大值不能大于 {validation['max_value']}"
            except (ValueError, TypeError):
                return False, "请输入有效的数字"
        
        return True, ""


class SurveyService:
    """问卷服务 - 修复跳转逻辑"""
    
    @staticmethod
    async def get_questions_with_logic(survey_id: str, db):
        """获取带跳转逻辑的题目列表（修复版）"""
        # 获取问卷文档
        survey_doc = await db.surveys.find_one({"survey_id": survey_id})
        if not survey_doc:
            return []
        
        # 使用 questions 字段（新格式）
        question_refs = survey_doc.get("questions", [])
        if not question_refs:
            return []
        
        # 按 order 排序
        question_refs.sort(key=lambda x: x.get("order", 0))
        
        # 获取所有引用的题目
        q_ids = [ref.get("question_id") for ref in question_refs if ref.get("question_id")]
        if not q_ids:
            return []
        
        cursor = db.questions.find({"_id": {"$in": q_ids}})
        question_docs = await cursor.to_list(None)
        
        # 构建 ID 到文档的映射
        q_map = {str(doc["_id"]): doc for doc in question_docs}
        
        # 按 order 顺序返回题目
        ordered_questions = []
        for ref in question_refs:
            q_id = ref.get("question_id")
            if q_id and str(q_id) in q_map:
                q = q_map[str(q_id)].copy()
                q["_id"] = str(q["_id"])
                q["id"] = str(q["_id"])
                q["order"] = ref.get("order", 0)
                q["question_order"] = ref.get("order", 0)  # 兼容旧字段
                ordered_questions.append(q)
        
        return ordered_questions
    
    @staticmethod
    async def get_next_question_after_answer(
        current_question: dict,
        answer: Any,
        survey_id: str,
        db
    ):
        """获取下一题"""
        questions = await SurveyService.get_questions_with_logic(survey_id, db)
        return LogicService.get_next_question(current_question, answer, questions)