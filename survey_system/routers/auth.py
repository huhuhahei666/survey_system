from fastapi import APIRouter, HTTPException, status, Depends
from fastapi.security import HTTPBearer
from datetime import timedelta
from bson import ObjectId
from datetime import datetime
from models import UserCreate, UserLogin, UserResponse
from auth import get_password_hash, verify_password, create_access_token
from database import get_db
from config import settings

router = APIRouter(prefix="/api/auth", tags=["认证"])
security = HTTPBearer()

@router.post("/register", response_model=UserResponse)
async def register(user_data: UserCreate, db=Depends(get_db)):
    """用户注册"""
    # 检查用户名是否已存在
    existing_user = await db.users.find_one({"username": user_data.username})
    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Username already registered"
        )
    
    # 创建新用户
    user = {
        "username": user_data.username,
        "password_hash": get_password_hash(user_data.password),
        "created_at": datetime.now()
    }
    
    result = await db.users.insert_one(user)
    
    return UserResponse(
        id=str(result.inserted_id),
        username=user_data.username,
        created_at=user["created_at"]
    )

@router.post("/login")
async def login(user_data: UserLogin, db=Depends(get_db)):
    """用户登录"""
    user = await db.users.find_one({"username": user_data.username})
    if not user or not verify_password(user_data.password, user["password_hash"]):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password"
        )
    
    access_token = create_access_token(
        data={"sub": str(user["_id"])},
        expires_delta=timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    )
    
    return {
        "access_token": access_token,
        "token_type": "bearer",
        "user_id": str(user["_id"]),
        "username": user["username"]
    }