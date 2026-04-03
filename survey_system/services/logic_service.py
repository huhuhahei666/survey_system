from typing import List, Dict, Any, Optional,Union
from models import Question, Answer
import operator

class LogicService:
    """跳转逻辑服务"""
    
    @staticmethod
    def get_next_question(
        current_question: dict,
        answer: Any,
        questions: List[dict]
    ) -> Optional[dict]:
        """
        根据当前题目和答案确定下一题
        """
        next_order = None
        logic_rules = current_question.get('logic_rules', [])
        
        # 1. 尝试匹配 logic_rules (通用逻辑：支持数字填空、多选、单选)
        for rule in logic_rules:
            cond_type = rule.get('condition_type', 'option')
            op = rule.get('operator', '==')
            target_val = rule.get('conditions')
            jump_target = rule.get('target')

            try:
                if cond_type == 'number':
                    # --- 数字跳转逻辑 ---
                    num_answer = float(answer)
                    threshold = float(target_val)
                    
                    # 定义运算符映射
                    ops = {
                        '>': operator.gt,
                        '<': operator.lt,
                        '>=': operator.ge,
                        '<=': operator.le,
                        '==': operator.eq,
                        '!=': operator.ne
                    }
                    
                    if ops.get(op, operator.eq)(num_answer, threshold):
                        next_order = jump_target
                        break

                elif cond_type == 'option':
                    # --- 选项跳转逻辑 (单选或多选) ---
                    if op == 'contains':
                        # 多选：用户选中的集合包含规则要求的集合
                        if isinstance(answer, list) and set(target_val).issubset(set(answer)):
                            next_order = jump_target
                            break
                    elif op == '==':
                        # 单选：完全匹配
                        if str(answer) == str(target_val):
                            next_order = jump_target
                            break
            except (ValueError, TypeError):
                continue # 如果转换失败，跳过该条规则

        # 2. 如果 logic_rules 没匹配到，且是单选题，兼容旧的 Option 级跳转
        if next_order is None and current_question['type'] == 'single':
            for option in current_question.get('options', []):
                if str(option['value']) == str(answer) and option.get('next_question'):
                    next_order = option['next_question']
                    break

        # 3. 根据 next_order 找到题目对象
        if next_order:
            for q in questions:
                if q['question_order'] == next_order:
                    return q
        
        # 4. 默认逻辑：如果没有触发跳转，返回下一序号的题目
        for q in questions:
            if q['question_order'] == current_question['question_order'] + 1:
                return q
        
        return None  # 问卷结束
    
    @staticmethod
    def validate_answer(question: dict, answer: Any) -> tuple[bool, str]:
        """
        验证答案是否符合题目要求
        返回 (是否有效, 错误信息)
        """
        # 必填验证
        if question.get('is_required'):
            if not answer or (isinstance(answer, list) and len(answer) == 0):
                return False, "此题必须回答"
        
        # 根据题型验证
        q_type = question['type']
        validation = question.get('validation', {})
        
        if q_type == 'single':
            # 单选题：验证答案是否在选项中
            if answer:
                valid_options = [opt['value'] for opt in question.get('options', [])]
                if answer not in valid_options:
                    return False, "无效的选项"
                    
        elif q_type == 'multiple':
            # 多选题：验证选择数量
            if answer and isinstance(answer, list):
                count = len(answer)
                min_choices = validation.get('min_choices')
                max_choices = validation.get('max_choices')
                exact_choices = validation.get('exact_choices')
                
                if exact_choices is not None and count != exact_choices:
                    return False, f"必须选择 {exact_choices} 个选项"
                if min_choices is not None and count < min_choices:
                    return False, f"至少选择 {min_choices} 个选项"
                if max_choices is not None and count > max_choices:
                    return False, f"最多选择 {max_choices} 个选项"
                    
        elif q_type == 'text':
            # 文本填空：验证长度
            if answer and isinstance(answer, str):
                length = len(answer)
                min_len = validation.get('min_length')
                max_len = validation.get('max_length')
                
                if min_len is not None and length < min_len:
                    return False, f"最少输入 {min_len} 个字符"
                if max_len is not None and length > max_len:
                    return False, f"最多输入 {max_len} 个字符"
                    
        elif q_type == 'number':
            # 数字填空：验证范围
            try:
                num = float(answer) if answer else None
                if num is not None:
                    min_val = validation.get('min_value')
                    max_val = validation.get('max_value')
                    must_be_integer = validation.get('must_be_integer')
                    
                    if must_be_integer and not float(num).is_integer():
                        return False, "必须为整数"
                    if min_val is not None and num < min_val:
                        return False, f"最小值不能小于 {min_val}"
                    if max_val is not None and num > max_val:
                        return False, f"最大值不能大于 {max_val}"
            except (ValueError, TypeError):
                return False, "请输入有效的数字"
        
        return True, ""

class SurveyService:
    """问卷服务"""
    
    @staticmethod
    async def get_questions_with_logic(survey_id, db):
        """获取带跳转逻辑的题目列表"""
        questions = await db.questions.find(
            {"survey_id": survey_id}
        ).sort("question_order", 1).to_list(None)
        return questions
    
    @staticmethod
    async def get_next_question_after_answer(
        current_question: dict,
        answer: Any,
        survey_id,
        db
    ):
        """获取下一题"""
        questions = await SurveyService.get_questions_with_logic(survey_id, db)
        return LogicService.get_next_question(current_question, answer, questions)

