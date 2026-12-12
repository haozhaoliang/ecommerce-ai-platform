"""
认证 API - 登录与注册
"""
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
import httpx
from app.core.db import get_async_session
from app.models.user import User
from app.dependencies.auth import get_current_user
from app.core.config import settings

router = APIRouter(prefix="/auth", tags=["Authentication"])


# ============== 请求/响应模型 ==============

class RegisterRequest(BaseModel):
    """注册请求"""
    username: str = Field(..., min_length=3, max_length=50, description="用户名")
    password: str = Field(..., min_length=12, max_length=100, description="密码（至少12位）")


class LoginRequest(BaseModel):
    """登录请求"""
    username: str = Field(..., description="用户名")
    password: str = Field(..., description="密码")


class TokenResponse(BaseModel):
    """Token 响应"""
    access_token: str = Field(..., description="JWT access token")
    token_type: str = Field(default="bearer", description="Token 类型")


class UserInfoResponse(BaseModel):
    """用户信息响应"""
    id: str = Field(..., description="用户ID")
    username: str = Field(..., description="用户名")


class MessageResponse(BaseModel):
    """消息响应"""
    message: str = Field(..., description="消息内容")


# ============== API 接口 ==============

@router.post("/register", response_model=MessageResponse)
async def register(
    request: RegisterRequest,
    db: AsyncSession = Depends(get_async_session)
) -> MessageResponse:
    """
    用户注册
    
    Args:
        request: 包含 username 和 password 的请求体
        db: 数据库会话
        
    Returns:
        注册成功消息
    """
    # 统一由共享认证中心创建用户，避免02模型与共享users表字段不一致。
    async with httpx.AsyncClient(timeout=10, trust_env=False) as client:
        response = await client.post(f"{settings.shared_auth_base_url}/register", json=request.model_dump())
    if response.status_code >= 400:
        detail = response.json().get("detail", "统一认证注册失败")
        raise HTTPException(status_code=response.status_code, detail=detail)
    return MessageResponse(message="注册成功")


@router.post("/login", response_model=TokenResponse)
async def login(
    request: LoginRequest,
    db: AsyncSession = Depends(get_async_session)
) -> TokenResponse:
    """
    用户登录
    
    Args:
        request: 包含 username 和 password 的请求体
        db: 数据库会话
        
    Returns:
        JWT access token
    """
    # 统一走共享认证中心，返回同一JWT供SSO和02工作流验证。
    async with httpx.AsyncClient(timeout=10, trust_env=False) as client:
        response = await client.post(f"{settings.shared_auth_base_url}/login", json=request.model_dump())
    if response.status_code >= 400:
        detail = response.json().get("detail", "用户名或密码错误")
        raise HTTPException(status_code=response.status_code, detail=detail,
                            headers={"WWW-Authenticate": "Bearer"})
    return TokenResponse(access_token=response.json()["access_token"])


@router.get("/me", response_model=UserInfoResponse)
async def get_current_user_info(
    current_user: User = Depends(get_current_user)
) -> UserInfoResponse:
    """
    获取当前登录用户信息
    
    Args:
        current_user: 当前登录用户
        
    Returns:
        用户信息
    """
    return UserInfoResponse(
        id=str(current_user.id),
        username=current_user.username
    )
