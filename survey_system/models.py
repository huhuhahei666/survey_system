from datetime import datetime
from typing import Optional, List, Any, Dict, Union, Annotated
from pydantic import BaseModel, Field, ConfigDict, BeforeValidator, PlainSerializer
from bson import ObjectId
import random
import string

from pydantic import GetJsonSchemaHandler
from pydantic_core import core_schema

# ============ 修改后的 PyObjectId 处理 ============

def validate_object_id(v: Any) -> ObjectId:
    if isinstance(v, ObjectId):
        return v
    if isinstance(v, str) and ObjectId.is_valid(v):
        return ObjectId(v)
    raise ValueError("Invalid ObjectId")

class _ObjectIdAnnotation:
    @classmethod
    def __get_pydantic_core_schema__(
        cls, _source_type: Any, _handler: GetJsonSchemaHandler
    ) -> core_schema.CoreSchema:
        return core_schema.json_or_python_schema(
            json_schema=core_schema.str_schema(),
            python_schema=core_schema.with_info_plain_validator_function(
                lambda v, _: validate_object_id(v)
            ),
            serialization=core_schema.plain_serializer_function_ser_schema(
                lambda x: str(x)
            ),
        )

    @classmethod
    def __get_pydantic_json_schema__(
        cls, _core_schema: core_schema.CoreSchema, handler: GetJsonSchemaHandler
    ):
        return handler(core_schema.str_schema())

PyObjectId = Annotated[ObjectId, _ObjectIdAnnotation]

# ============ 用户模型 ============
class User(BaseModel):
    id: Optional[PyObjectId] = Field(default=None, alias="_id")
    username: str
    password_hash: str
    created_at: datetime = Field(default_factory=datetime.now)
    
    model_config = ConfigDict(
        arbitrary_types_allowed=True,
        populate_by_name=True
    )

class UserCreate(BaseModel):
    username: str
    password: str

class UserLogin(BaseModel):
    username: str
    password: str

class UserResponse(BaseModel):
    id: str
    username: str
    created_at: datetime
    
    model_config = ConfigDict(from_attributes=True)

# ============ 问卷模型 ============
def generate_survey_id():
    """生成唯一问卷ID"""
    return ''.join(random.choices(string.ascii_lowercase + string.digits, k=8))

class Survey(BaseModel):
    id: Optional[PyObjectId] = Field(default=None, alias="_id")
    survey_id: str = Field(default_factory=generate_survey_id)
    user_id: PyObjectId
    title: str
    description: str = ""
    allow_anonymous: bool = False
    is_published: bool = False
    is_active: bool = True  #增加
    deadline: Optional[datetime] = None
    created_at: datetime = Field(default_factory=datetime.now)
    
    model_config = ConfigDict(
        arbitrary_types_allowed=True,
        populate_by_name=True
    )

class SurveyCreate(BaseModel):
    title: str
    description: str = ""
    allow_anonymous: bool = False
    deadline: Optional[datetime] = None

class SurveyUpdate(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    allow_anonymous: Optional[bool] = None
    deadline: Optional[datetime] = None
    is_active: Optional[bool] = None  # 允许用户通过更新接口切换开关状态
    is_published: Optional[bool] = None # 允许用户发布问卷

class SurveyResponse(BaseModel):
    id: str
    survey_id: str
    title: str
    description: str
    allow_anonymous: bool
    is_published: bool
    is_active: bool #
    deadline: Optional[datetime]
    created_at: datetime
    question_count: int = 0
    response_count: int = 0
    
    model_config = ConfigDict(from_attributes=True)

# ============ 题目模型 ============
class Option(BaseModel):
    value: str
    text: str
    next_question: Optional[int] = None  # 跳转到第几题

class ValidationRule(BaseModel):
    min_choices: Optional[int] = None
    max_choices: Optional[int] = None
    exact_choices: Optional[int] = None
    min_length: Optional[int] = None
    max_length: Optional[int] = None
    pattern: Optional[str] = None
    min_value: Optional[float] = None
    max_value: Optional[float] = None
    must_be_integer: Optional[bool] = None

class LogicRule(BaseModel):
    """
    跳转逻辑规则
    - condition_type: 'option' 代表选项匹配, 'number' 代表数值比较
    - operator: '==', '>', '<', '>=', '<=', 'contains'
    - conditions: 匹配的数值或选项值
    - target: 跳转目标题目序号 (question_order)
    """
    condition_type: str = Field(default="option", description="option or number")
    operator: str = Field(default="==", description="==, >, <, >=, <=, contains")
    conditions: Union[str, List[str], float, int]
    target: int

class Question(BaseModel):
    id: Optional[PyObjectId] = Field(default=None, alias="_id")
    survey_id: PyObjectId
    question_order: int
    type: str  # single, multiple, text, number
    title: str
    is_required: bool = False
    options: List[Option] = []
    validation: Optional[ValidationRule] = None
    logic_rules: List[LogicRule] = []
    
    model_config = ConfigDict(
        arbitrary_types_allowed=True,
        populate_by_name=True
    )

class QuestionCreate(BaseModel):
    question_order: int
    type: str
    title: str
    is_required: bool = False
    options: List[Option] = []
    validation: Optional[ValidationRule] = None
    logic_rules: List[LogicRule] = []

class QuestionUpdate(BaseModel):
    title: Optional[str] = None
    is_required: Optional[bool] = None
    options: Optional[List[Option]] = None
    validation: Optional[ValidationRule] = None
    logic_rules: Optional[List[LogicRule]] = None

class QuestionResponse(BaseModel):
    id: str
    survey_id: str
    question_order: int
    type: str
    title: str
    is_required: bool
    options: List[Option] = []
    validation: Optional[ValidationRule] = None
    logic_rules: List[LogicRule] = []
    
    model_config = ConfigDict(from_attributes=True)

# ============ 回答模型 ============
class Answer(BaseModel):
    # 使用统一的 PyObjectId 自动处理字符串与 ObjectId 的转换
    question_id: PyObjectId 
    answer: Any
    
    model_config = ConfigDict(
        arbitrary_types_allowed=True,
        populate_by_name=True
    )

class ResponseCreate(BaseModel):
    answers: List[Answer]

class Response(BaseModel):
    id: Optional[PyObjectId] = Field(default=None, alias="_id")
    survey_id: PyObjectId
    user_id: Optional[PyObjectId] = None
    answers: List[Answer]
    submitted_at: datetime = Field(default_factory=datetime.now)
    
    model_config = ConfigDict(
        arbitrary_types_allowed=True,
        populate_by_name=True
    )

class ResponseResponse(BaseModel):
    id: str
    survey_id: str
    user_id: Optional[str] = None
    answers: List[Answer]
    submitted_at: datetime
    
    model_config = ConfigDict(from_attributes=True)

# ============ 统计模型 ============
class SingleChoiceStat(BaseModel):
    option_text: str
    option_value: str
    count: int
    percentage: float

class MultipleChoiceStat(BaseModel):
    option_text: str
    option_value: str
    count: int
    percentage: float

class TextStat(BaseModel):
    answers: List[str]
    total_count: int

class NumberStat(BaseModel):
    answers: List[float]
    total_count: int
    sum: float
    average: float
    min: Optional[float]
    max: Optional[float]

class QuestionStat(BaseModel):
    question_id: str
    question_order: int
    title: str
    type: str
    data: Union[Dict[str, Any], List[str], SingleChoiceStat, MultipleChoiceStat, TextStat, NumberStat]

class SurveyStat(BaseModel):
    survey_id: str
    title: str
    total_responses: int
    questions: List[QuestionStat]
    generated_at: datetime = Field(default_factory=datetime.now)

# ============ 草稿模型 ============
class TempResponse(BaseModel):
    id: Optional[PyObjectId] = Field(default=None, alias="_id")
    survey_id: PyObjectId
    user_id: Optional[PyObjectId] = None
    answers: List[Answer]
    completed: bool = False
    last_question: Optional[int] = None
    created_at: datetime = Field(default_factory=datetime.now)
    updated_at: datetime = Field(default_factory=datetime.now)
    
    model_config = ConfigDict(
        arbitrary_types_allowed=True,
        populate_by_name=True
    )
