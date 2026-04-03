# routers/__init__.py
from routers.auth import router as auth_router
from routers.surveys import router as surveys_router
from routers.questions import router as questions_router
from routers.responses import router as responses_router
from routers.stats import router as stats_router

__all__ = [
    "auth_router",
    "surveys_router",
    "questions_router",
    "responses_router",
    "stats_router",
]