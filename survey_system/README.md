# 基于 MongoDB 的问卷系统开发
## 代码结构
```
survey_system/
│
├── main.py                 # FastAPI 主入口
├── config.py               # 配置文件
├── database.py             # 数据库连接
├── models.py               # Pydantic 数据模型
├── auth.py                 # JWT 认证相关
├── requirements.txt        # Python 依赖
├── .env                    # 环境变量
├── README.md               # 说明文档
├── schema.json             # MongoDB schema
│
├── routers/                # API 路由层
│   ├── __init__.py
│   ├── auth.py            # 认证路由（注册/登录）
│   ├── surveys.py         # 问卷路由
│   ├── questions.py       # 题目路由
│   ├── responses.py       # 回答路由
│   └── stats.py           # 统计路由
│
├── services/              # 业务逻辑层
│   ├── __init__.py
│   ├── survey_service.py  # 问卷业务逻辑
│   ├── logic_service.py   # 跳转逻辑
│   └── stats_service.py   # 统计业务逻辑
│
├── static/                # 前端静态文件
│   ├── index.html         # 主页
│   ├── create.html        # 创建/管理问卷页面
│   ├── fill.html          # 填写问卷页面
|   ├── stats.html         # 结果统计页面
│   └── style.css          # 样式文件
│
```
## 系统说明
### 整体架构：
系统采用前后端分离架构，后端使用 FastAPI 框架，前端使用原生 HTML/CSS/JavaScript：
```
┌─────────────────────────────────────────────────────────────┐
│                        前端（静态页面）                      │ 
|  ┌─────────┐ ┌─────────┐ ┌─────────┐ ┌─────────┐            │
│  │ index   │ │ create  │ │  fill   │ │ stats   │            │
│  └─────────┘ └─────────┘ └─────────┘ └─────────┘            │
└─────────────────────────┬───────────────────────────────────┘
                          │ HTTP/JSON
                          ▼
┌─────────────────────────────────────────────────────────────┐
│                    后端（FastAPI）                           │
│  ┌─────────────────────────────────────────────────────┐    │
│  │                    路由层（Routers）                 │    │
│  │  auth │ surveys │ questions │ responses │ stats     │    │
│  └─────────────────────────────────────────────────────┘    │
│                          │                                  │
│  ┌─────────────────────────────────────────────────────┐    |
│  │                   业务逻辑层（Services）             │    │
│  │  survey_service │ logic_service │ stats_service     │    │
│  └─────────────────────────────────────────────────────┘    │
│                          │                                  │
│  ┌─────────────────────────────────────────────────────┐    │
│  │                    数据访问层                        │    │
│  │              MongoDB（database.py）                  │   │
│  └─────────────────────────────────────────────────────┘    │
└─────────────────────────────────────────────────────────────┘
```
### 技术选择及理由：
|技术组件|选择|理由|
|:---:|:---:|:---:|
|后端框架|FastAPI|异步高性能、自动生成 API 文档、类型提示支持|
|数据库|MongoDB|文档模型适合问卷灵活结构、动态 Schema 便于扩展|
|认证方式|JWT|无状态、跨域支持、适合前后端分离架构|
|前端|原生 HTML/CSS/JS|轻量级、无框架依赖、快速实现|
|异步驱动|Motor	MongoDB|官方异步驱动，与 FastAPI 异步模型匹配|

### 数据流设计:
- **创建问卷流程**:
  ```
  用户 → POST /api/surveys (JWT)
         ↓
    路由层：验证 JWT Token
         ↓
    SurveyService.create_survey()
         ├── 生成 survey_id (8位随机字符串)
         ├── 创建 Survey 对象
         └── 插入 surveys 集合
         ↓
    返回 { survey_id, title, ... }
  ```
- **填写问卷流程**:
  ```
  用户 → GET /api/surveys/public/{id}
         ↓
    SurveyService.get_public_survey()
         ├── can_survey_be_filled() 检查状态
         ├── 查询问卷信息
         └── 查询题目列表（按 order 排序）
         ↓
    返回问卷和题目

  用户 → 逐题回答，每道题调用跳转接口
           ↓
      GET /api/surveys/{id}/responses/next
           ↓
      LogicService.get_next_question()
           ├── 检查选项级跳转
           ├── 检查条件级跳转
           └── 返回下一题或结束
  
  用户 → POST /api/surveys/{id}/responses
           ↓
      SurveyService.submit_response()
           ├── 验证问卷可填写性
           ├── 匿名检查
           ├── LogicService.validate_answer() 验证每题
           └── 插入 responses 集合
  ```
- **统计查询流程**:
  ```
   用户 → GET /api/surveys/{id}/stats (JWT)
         ↓
    路由层：验证所有权
         ↓
    StatsService.get_survey_stats()
         ├── 查询问卷信息
         ├── 查询题目列表
         ├── 查询所有回答
         └── 遍历每题调用统计方法
              ├── _single_stats()
              ├── _multiple_stats()
              ├── _text_stats()
              └── _number_stats()
         ↓
    返回完整统计结果
  ```
### 设计优势：
- **职责划分清晰**：路由层处理 HTTP，Service 层处理业务，数据层处理存储
- **扩展灵活**：新增题型只需在对应模块添加处理逻辑
- **安全的权限控制**：JWT 认证 + 所有权验证双重保障
- **高效的查询性能**：合理使用 MongoDB 索引优化查询
  
## 数据库设计
### 集合设计
在 MongoDB 中共设计了 6 个集合：

|集合名称|用途|
|:---:|:---:|
|users|用户账号信息|
|surveys|问卷主信息|
|questions|问卷题目|
|responses|完整回答记录|
|temp_responses|未完成问卷的草稿|
|（隐式）|索引集合|

各集合的结构和索引如下：
- **users 集合：**
  ```json
  {
  "_id": ObjectId,
  "username": "string",           // 用户名，唯一索引
  "password_hash": "string",      // 加密后的密码
  "created_at": ISODate           // 注册时间
  }
  ```
  - username 唯一索引:登录操作频繁，索引将查询从全表扫描（O(n)）优化为索引查找（O(log n)）
- **surveys 集合：**
  ```json
  {
    "_id": ObjectId,
    "survey_id": "string",          // 8位随机ID，用于URL分享
    "user_id": ObjectId,            // 创建者ID
    "title": "string",              // 问卷标题
    "description": "string",        // 问卷说明
    "allow_anonymous": boolean,     // 是否允许匿名填写
    "is_published": boolean,        // 是否已发布
    "is_active": boolean,           // 是否激活
    "deadline": ISODate,            // 截止时间
    "created_at": ISODate           // 创建时间
  }
  ```
  - survey_id 唯一索引：保证每个问卷的分享链接（/survey/{survey_id}）唯一，每次问卷访问是系统最频繁的查询之一，索引可提高查询效率。
  - user_id 普通索引：保证用户只能看到自己的问卷；每个用户可能创建大量问卷，索引避免按用户过滤时的全表扫描
- **questions 集合：**
  ```json
  {
    "_id": ObjectId,
    "survey_id": ObjectId,          // 所属问卷ID
    "question_order": number,       // 题目顺序（从1开始）
    "type": "string",               // 题型：single, multiple, text, number
    "title": "string",              // 题目内容
    "is_required": boolean,         // 是否必答
    "options": [                    // 选项（单选/多选）
      {
        "value": "A",               // 选项值
        "text": "男",               // 显示文本
        "next_question": 5          // 选项级跳转（可选）
      }
    ],
    "validation": {                 // 校验规则
      "min_choices": number,        // 多选最少选择数
      "max_choices": number,        // 多选最多选择数
      "exact_choices": number,      // 多选精确选择数
      "min_length": number,         // 文本最小长度
      "max_length": number,         // 文本最大长度
      "pattern": "string",          // 正则表达式
      "min_value": number,          // 数字最小值
      "max_value": number,          // 数字最大值
      "must_be_integer": boolean    // 是否必须整数
    },
    "logic_rules": [                // 跳转规则
      {
        "conditions": "A",          // 触发条件（字符串或数组）
        "target": 5                 // 目标题目序号
      }
    ]
  }
  ```
  - survey_id 普通索引:保证问卷加载时即使有上百道题目也能快速返回
- **responses 集合：**
  ```json
  {
  "_id": ObjectId,
  "survey_id": ObjectId,          // 所属问卷ID
  "user_id": ObjectId,            // 填写者ID（匿名时为null）
  "answers": [                    // 回答列表
    {
      "question_id": ObjectId,    // 题目ID
      "answer": any               // 回答内容
    }
  ],
  "submitted_at": ISODate         // 提交时间
  }
  ```
  - survey_id 普通索引:统计操作时需要扫描大量数据，索引过滤出特定问卷的回答，避免全集合扫描
- **temp_responses 集合：**
  ```json
  {
  "_id": ObjectId,
  "survey_id": ObjectId,          // 所属问卷ID
  "user_id": ObjectId,            // 填写者ID
  "answers": [                    // 已填写的部分回答
    {
      "question_id": ObjectId,
      "answer": any
    }
  ],
  "completed": boolean,           // 是否已完成（false表示草稿）
  "last_question": number,        // 最后回答的题目序号
  "created_at": ISODate,          // 创建时间
  "updated_at": ISODate           // 更新时间
  }
  ```
### 设计理由
- **题目和问卷分离**：问卷与题目是一对多关系，支持动态增删题目，符合 MongoDB 灵活扩展的特点
- **survey_id 独立于 _id**：使用8位随机字符串作为 URL 标识，比 ObjectId 更短、更美观，同时保证唯一性
- **options 中嵌入 next_question**：支持选项级跳转，比题目级跳转更灵活，满足更复杂的问卷逻辑
- **validation 结构灵活**：不同题型使用不同的校验字段，避免冗余字段，符合 MongoDB 文档模型特点
- **temp_responses 单独集合**：与正式回答分离，便于清理过期草稿，不影响统计查询性能
- **answers 存储 question_id**：便于关联查询题目信息，同时支持题目修改后仍能查看历史回答

## API 设计
本系统共设计：认证、问卷、题目、回答、统计五个模块，每个模块对应一个代码文件。

### 各模块接口数量：

|模块|接口数量|说明|
|:---:|:---:|:---:|
|认证模块|2|用户注册、登录|
|问卷模块|7|问卷 CRUD 及状态管理|
|题目模块|4|题目 CRUD 及顺序管理|
|回答模块|2|问卷填写和跳转逻辑|
|统计模块|2|统计查询|

### 各模块路由列表：

1. 认证模块：
   
|方法|路径|功能|
|:---:|:---:|:---:|
|POST|/api/auth/register|用户注册|
|POST|/api/auth/login|用户登录|

2. 问卷模块

|方法|路径|功能|
|:---:|:---:|:---:|
|POST|/api/surveys|创建问卷|
|GET|/api/surveys|获取我的问卷列表||
|GET|/api/surveys/{survey_id}|获取问卷详情|
|PUT|/api/surveys/{survey_id}|更新问卷|
|POST|/api/surveys/{survey_id}/publish|发布问卷|
|POST|/api/surveys/{survey_id}/close|关闭问卷|
|GET|/api/surveys/public/{survey_id}|获取公开问卷|

3. 题目模块 

|方法|路径|功能|
|:---:|:---:|:---:|
|POST|/api/surveys/{survey_id}/questions|添加题目|
|GET|/api/surveys/{survey_id}/questions|获取所有题目|
|PUT|/api/surveys/{survey_id}/questions/{question_id}|更新题目|
|DELETE|/api/surveys/{survey_id}/questions/{question_id}|删除题目|

4. 回答模块

|方法|路径|功能|
|:---:|:---:|:---:|
|POST|/api/surveys/{survey_id}/responses|提交问卷回答|
|GET|/api/surveys/{survey_id}/responses/next|获取下一题|

5. 统计模块

|方法|路径|功能|
|:---:|:---:|:---:|
|GET|/api/surveys/{survey_id}/stats|获取问卷完整统计|
|GET|/api/surveys/{survey_id}/stats/{question_order}|获取单题统计|

### 各模块业务流程：
- **创建问卷流程**：
  1. POST /api/auth/login → 获取 Token
  2. POST /api/surveys → 创建问卷
  3. POST /api/surveys/{id}/questions → 添加题目
  4. POST /api/surveys/{id}/publish → 发布问卷
- **填写问卷流程**：
  1. GET /api/surveys/public/{id} → 获取问卷题目
  2. 循环调用 GET /api/surveys/{id}/responses/next → 处理跳转逻辑
  3. POST /api/surveys/{id}/responses → 提交所有回答
- **查看统计流程**：
  1. GET /api/surveys → 获取问卷列表
  2. GET /api/surveys/{id}/stats → 查看完整统计
  3. GET /api/surveys/{id}/stats/{order} → 查看单题统计

## 测试过程
### 1.用户账号功能测试

|用例编号|测试项|测试步骤|结果|状态|
|:---:|:---:|:---|:---:|:---:|
|101|用户注册-成功|1. 打开注册页面 <br>2. 输入用户名: 小白 <br> 3. 输入密码:4321 <br> 4. 点击"注册"按钮|提示"注册成功",自动跳转到登录页|正常|
|102|用户登录-成功|1. 打开登录页面 <br>2. 输入正确用户名密码 <br> 3. 点击登录|登录成功，显示已创建问卷|正常|
|103|用户登录-密码错误|1. 输入正确用户名<br>2. 输入错误密码|提示“登录失败”|正常|
|104|用户登录-用户不存在|1. 输入不存在的用户名<br>2.输入任意密码<br>3.点击登录|提示“登录失败”|正常|		
|105|未登录访问	|1.退出登录<br>2.直接访问问卷创建页面|跳转到登录页|正常|
|106|用户隔离|1.用户A登录创建问卷<br>2.退出登录<br>3.用户B登录<br>3.查看问卷列表|用户B看不到用户A的问卷|正常|

### 2.问卷创建与管理测试
|用例编号|测试项|测试步骤|结果|状态|
|:---:|:---:|:---|:---:|:---:|
|201|创建问卷-基本信息|1.登录后点击"创建问卷"<br>2.添加标题<br>3.添加说明<br>4.不勾选"允许匿名填写"<br>5.点击创建|创建成功|正常|
|202|创建问卷-允许匿名|1. 创建问卷<br>2.勾选"允许匿名填写"<br>3. 点击创建创建|创建成功，数据库中user_id为null|正常|
|203|发布问卷|点击"发布"按钮|问卷状态变为"已发布"，问卷可被填写|正常|
|204|关闭问卷|1.找到已发布的问卷<br>2.点击"关闭问卷"|问卷状态变为"已关闭"，用户无法填写|正常|
|205|问卷链接—填写发布问卷|1.复制链接<br>2.在浏览器中打开<br>3.登录|登录后可以填写问卷|正常|
|205|问卷链接-填写已关闭问卷|1.复制链接<br>2.在浏览器中打开<br>3.登录|提示无法填写|正常|

### 3.题目管理测试
|用例编号|测试项|测试步骤|结果|状态|
|:---:|:---:|:---|:---:|:---:|
|301|添加单选题|1. 进入问卷编辑页面<br>2. 点击"添加题目"<br>3. 题型: 单选题<br>4. 添加题目<br>5.添加选项<br>7. 保存|题目添加成功，显示在问卷中|正常|
|302|添加多选题|选择多选题，添加题目选项，保存|题目添加成功，显示在问卷中|正常|
|303|添加文本填空|添加文本填空，设置题目，限制，保存|题目添加成功，显示在问卷中|正常|
|304|添加数字填空|添加题目，限制，勾选"必须是整数"，保存|题目添加成功，显示在问卷中|正常|
|305|编辑题目|1.修改已有题目的文本<br>2.修改选项|题目内容更新|正常|

### 4.跳转逻辑测试
|用例编号|测试项|测试步骤|结果|状态|
|:---:|:---:|:---|:---:|:---:|
|401|跳转逻辑-单选题|设置跳转：Q1选"否" → 跳转到Q3|选择Q1直接跳到Q3|正常|
|402|跳转逻辑-多选题|设置跳转：Q1选"上" → 跳转到Q3|选择Q1直接跳到Q3|正常|
|403|跳转逻辑-数字题|设置跳转：Q1填写的年龄 > 60 → 跳转到Q4|填写70，等待三秒，跳转到Q4|正常|
|404|跳转逻辑-多条件|设置跳转：Q1选"是" → Q2;Q1选"否" → Q3|Q1选"是" → Q2;Q1选"否" → Q3|正常|
|405|跳转逻辑-多重跳转|设置跳转：Q1选A → Q2；Q2选B → Q4|Q1选A → Q2；Q2选B → Q4|正常|

### 5.校验测试
|用例编号|测试项|测试步骤|结果|状态|
|:---:|:---:|:---|:---:|:---:|
|501|必答校验|设置题目，勾选必答，答题时不选择任何选项直接按下一题|提示“此题为必答题”，无法跳转下一题|正常|
|502|多选题校验-最少/最多|1.添加多选题<br>2.设置最少选择数2，最多选择数3<br>3.答题时勾选1个选项/4个选项，点击下一题|提示“最少选择2个”/“最多选择3个”|正常|
|503|多选题校验-精确选择数|1.添加多选题<br>2.设置精确选择数2<br>3.答题时选3个选项，点击下一题|提示“必须选择2个选项”|正常|
|504|文本填空题校验|1.添加文本填空题<br>2.设置最少输入2个字，最多输入5个字<br>3.答题时输入1个字/8个字，点击下一题|提示“至少输入2个字”/“至多输入5个字”|正常|
|505|数字填空题校验-最大最小值|1.添加数字填空题<br>2.设置最小值3，最大值5<br>3.答题时输入2/8|提示“最小值不能小于3/最大值不能大于5|正常|
|506|数字填空题校验-整数|1.添加数字填空题<br>2.勾选整数<br>3.答题时输入3.3|提示“必须为整数”|正常|
|507|问卷状态校验|将问卷关闭，根据链接填写|提示“问卷已关闭”，无法填写|正常|

### 6.提交问卷测试
|用例编号|测试项|测试步骤|结果|状态|
|:---:|:---:|:---|:---:|:---:|
|601|登录用户提交完整问卷|1. 登录后打开问卷 <br>2.回答所有必答题<br>3.点击提交|显示“提交成功”|正常|
|602|勾选匿名提交完整问卷|1. 登录后打开问卷 <br>2.回答所有必答题<br>3.点击提交|显示“提交成功”|正常|
|603|提交后立即查看统计|1. 提交一份回答 <br>2. 创建者查看统计|统计数据更新|正常|

### 7.统计测试
|用例编号|测试项|测试步骤|结果|状态|
|:---:|:---:|:---|:---:|:---:|
|701|单选题统计|已有5人填写，3人选A，2人选B，查看统计|显示柱状图，A: 3人 (60%)，B: 2人 (40%)，总回答人数:5|正常|
|702|多选题统计|已有5人填写，A 3次，B 4次，C 2次，查看统计|显示柱状图，每个选项被选次数及比例|正常|
|703|文本填空统计|填写文本题目，查看统计|显示所有人填写的内容|正常|
|704|数字填空统计|填写数字填空题，查看统计|显示最大值、最小值、平均值|正常|
|705|空问卷统计|无人填写题目，查看统计|没有数据统计|正常|

**经过测试，该问卷系统可以正常运行。**

## 快速开始
本问卷系统运行流程如下：

1.下载 requirments.txt 依赖：
```
pip install -r requirements.txt
```
2.启动 MongoDB 数据库：
```
mongod --dbpath="D:\dbdata"
```
3.启动后端：
```
uvicorn main:app --reload --port 8000
```
4.在浏览器中打开：
```python
http://localhost:8000/
```
## PS
1. 如果通过链接访问问卷，请开启浏览器的无痕浏览模式，避免缓存的登录信息影响登录拦截。
2. 如果点击管理题目看不到题目，请点击刷新。
3. 点击预览题目答题，结果纳入统计范围。
4. 点击停止收集后无法恢复。
5. 点击创建问卷窗口又点击取消后，会有灰屏小bug，请关闭浏览器上方窗口。
6. 当设置跳转逻辑后，数字填空题如果填写答案符合跳转条件，等待3秒会自动跳转，不符合需手动按下一题；单选题无论有无跳转条件，皆为自动跳题，不需要手动点下一题。

时间有限，以上不足会在阶段二进行完善。


