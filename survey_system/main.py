from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from contextlib import asynccontextmanager
import os
from pathlib import Path

from database import database
# 从 routers 导入各个路由对象
from routers.auth import router as auth_router
from routers.surveys import router as surveys_router
from routers.questions import router as questions_router
from routers.responses import router as responses_router
from routers.stats import router as stats_router, cross_stats_router
from auth import get_current_user
from fastapi import Depends


@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用生命周期管理"""
    # 启动时连接数据库
    await database.connect_to_database()
    print("Database connected successfully")
    yield
    # 关闭时断开数据库
    await database.close_database_connection()
    print("Database disconnected")


app = FastAPI(
    title="Survey System API",
    description="基于 MongoDB 的问卷系统 API",
    version="1.0.0",
    lifespan=lifespan
)

# CORS 配置
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 注册 API 路由
app.include_router(auth_router)
app.include_router(surveys_router)
app.include_router(questions_router)
app.include_router(responses_router)
app.include_router(stats_router)
app.include_router(cross_stats_router)

# ============ 静态文件服务 ============
# 获取 static 目录的绝对路径
static_dir = Path(__file__).parent / "static"

# 确保 static 目录存在
if not static_dir.exists():
    static_dir.mkdir(parents=True, exist_ok=True)
    print(f"Created static directory: {static_dir}")

# 挂载静态文件目录（CSS、JS等）
app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")

# ============ 前端页面路由 ============

@app.get("/")
async def serve_index():
    """返回主页"""
    index_path = static_dir / "index.html"
    if index_path.exists():
        return FileResponse(str(index_path))
    return {
        "message": "Survey System API",
        "version": "1.0.0",
        "docs": "/docs",
        "health": "/health",
        "error": "Frontend not found. Please create static/index.html"
    }

@app.get("/create")
async def serve_create():
    """返回创建问卷页面"""
    create_path = static_dir / "create.html"
    if create_path.exists():
        return FileResponse(str(create_path))
    return {"error": "Page not found. Please create static/create.html"}

@app.get("/manage")
async def serve_manage():
    """返回管理题目页面"""
    manage_path = static_dir / "create.html"
    if manage_path.exists():
        return FileResponse(str(manage_path))
    return {"error": "Page not found. Please create static/create.html"}

@app.get("/survey/{survey_id}")
async def serve_survey(survey_id: str):
    """统一问卷分享入口"""
    fill_path = static_dir / "fill.html"
    if fill_path.exists():
        return FileResponse(str(fill_path))
    return {"error": "Page not found"}

@app.get("/fill/{survey_id}")
async def serve_fill(survey_id: str):
    """返回填写问卷页面"""
    fill_path = static_dir / "fill.html"
    if fill_path.exists():
        return FileResponse(str(fill_path))
    return {"error": "Page not found. Please create static/fill.html"}

@app.get("/stats/{survey_id}")
async def serve_stats(survey_id: str):
    """返回统计页面"""
    stats_path = static_dir / "stats.html"
    if stats_path.exists():
        return FileResponse(str(stats_path))
    # 如果统计页面不存在，返回问卷列表页面
    return FileResponse(str(static_dir / "index.html"))


@app.get("/library")
async def serve_library():
    """返回题库管理页面"""
    lib_path = static_dir / "library.html"
    if lib_path.exists():
        return FileResponse(str(lib_path))
    return {"error": "library.html not found"}

@app.get("/question/new")
async def question_new_page():
    # 这里如果没有单独的 question_new.html，可以先返回 library.html
    return FileResponse(static_dir / "library.html")
# ============ API 健康检查 ============

@app.get("/health")
async def health_check():
    """健康检查"""
    return {
        "status": "healthy",
        "database": "connected" if database.db else "disconnected",
        "static_files": static_dir.exists()
    }

# ============ 错误处理 ============

