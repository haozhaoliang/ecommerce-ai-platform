# -*- coding: utf-8 -*-
"""
火山引擎 TOS (对象存储) 服务封装
提供预签名上传 URL、预签名下载 URL、删除文件等功能
"""
import tos
import os
import hmac
import hashlib
import time
from pathlib import Path
from urllib.parse import quote
from typing import Optional
from app.config import get_settings

_client: Optional[tos.TosClientV2] = None


def local_storage_enabled() -> bool:
    """仅显式 local 配置启用本地存储，TOS 失败不自动降级。"""
    return os.environ.get("MATERIAL_STORAGE_PROVIDER", "tos") == "local"


def local_object_path(object_key: str) -> Path:
    """本地对象限定在配置根目录内，拒绝绝对路径和目录穿越。"""
    root = Path(os.environ["MATERIAL_LOCAL_ROOT"]).resolve()
    path = (root / object_key).resolve()
    if not object_key or Path(object_key).is_absolute() or not path.is_relative_to(root) or path == root:
        raise ValueError("非法素材对象路径")
    return path


def get_tos_client() -> tos.TosClientV2:
    """获取 TOS 客户端单例"""
    global _client
    if _client is None:
        settings = get_settings()
        if not settings.tos_access_key or not settings.tos_bucket:
            raise RuntimeError(
                "火山引擎 TOS 未配置。请设置环境变量: "
                "TOS_ACCESS_KEY, TOS_SECRET_KEY, TOS_ENDPOINT, TOS_BUCKET"
            )
        _client = tos.TosClientV2(
            ak=settings.tos_access_key,
            sk=settings.tos_secret_key,
            endpoint=settings.tos_endpoint,
            region=settings.tos_region,
        )
    return _client


def get_bucket() -> str:
    """获取 Bucket 名称"""
    return get_settings().tos_bucket


def generate_presigned_upload_url(
    object_key: str,
    content_type: str = "application/octet-stream",
    expires: int = 3600,
) -> str:
    """
    生成预签名 PUT URL，允许前端直传文件到 TOS
    
    Args:
        object_key: 对象在 bucket 中的路径 (e.g. materials/course/uuid_filename.pdf)
        content_type: 文件 MIME 类型
        expires: 签名有效期（秒），默认 1 小时
    
    Returns:
        预签名 PUT URL
    """
    if local_storage_enabled():
        raise RuntimeError("本地存储请使用 /api/materials/upload/proxy")
    client = get_tos_client()
    bucket = get_bucket()
    
    url = client.pre_signed_url(
        tos.HttpMethodType.Http_Method_Put,
        bucket,
        object_key,
        expires=expires,
    )
    return url.signed_url



def sign_local_download(object_key: str, expires: int) -> str:
    """用平台 JWT 密钥对「对象路径+过期时间戳」做 HMAC-SHA256 签名。

    业务职责：本地存储模式下，前端 <img>/<a> 无法携带 Bearer Token，
    由后端在 preview/download 接口签发限时签名 URL，local 端点验签放行。
    签名只覆盖 object_key 与 expires，不引入新的密钥配置。
    """
    secret = get_settings().jwt_secret_key.encode("utf-8")
    message = f"{object_key}:{expires}".encode("utf-8")
    return hmac.new(secret, message, hashlib.sha256).hexdigest()


def verify_local_download_signature(object_key: str, expires: Optional[int], signature: Optional[str]) -> bool:
    """校验本地下载签名：缺参、过期、签名不符一律拒绝（fail-closed）。"""
    if expires is None or not signature:
        return False
    try:
        if int(expires) < int(time.time()):
            return False
    except (TypeError, ValueError):
        return False
    expected = sign_local_download(object_key, int(expires))
    return hmac.compare_digest(expected, signature)

def generate_presigned_download_url(
    object_key: str,
    expires: int = 3600,
) -> str:
    """
    生成预签名 GET URL，允许前端下载/预览文件
    
    Args:
        object_key: 对象在 bucket 中的路径
        expires: 签名有效期（秒），默认 1 小时
    
    Returns:
        预签名 GET URL
    """
    if local_storage_enabled():
        local_object_path(object_key)
        # Stage 1：本地下载 URL 附带限时 HMAC 签名，local 端点验签后才返回文件。
        expire_at = int(time.time()) + expires
        signature = sign_local_download(object_key, expire_at)
        return "/api/materials/local/" + quote(object_key, safe="/") + f"?expires={expire_at}&signature={signature}"
    client = get_tos_client()
    bucket = get_bucket()
    
    url = client.pre_signed_url(
        tos.HttpMethodType.Http_Method_Get,
        bucket,
        object_key,
        expires=expires,
    )
    return url.signed_url


def delete_object(object_key: str) -> bool:
    """
    从 TOS 删除对象
    
    Args:
        object_key: 对象在 bucket 中的路径
    
    Returns:
        是否成功
    """
    try:
        if local_storage_enabled():
            local_object_path(object_key).unlink(missing_ok=True)
            return True
        client = get_tos_client()
        bucket = get_bucket()
        client.delete_object(bucket, object_key)
        return True
    except Exception as e:
        print(f"[WARN] TOS delete failed for {object_key}: {e}")
        return False


def check_tos_configured() -> bool:
    """检查 TOS 是否已配置"""
    if local_storage_enabled():
        return bool(os.environ.get("MATERIAL_LOCAL_ROOT"))
    settings = get_settings()
    return bool(
        settings.tos_access_key
        and settings.tos_secret_key
        and settings.tos_endpoint
        and settings.tos_bucket
    )


def upload_object(object_key: str, data, content_type: str = "application/octet-stream") -> bool:
    """
    通过 SDK 直接上传文件到 TOS（后端代理上传，绕过 CORS）

    Args:
        object_key: 对象在 bucket 中的路径
        data: 文件内容 (bytes or file-like object)
        content_type: 文件 MIME 类型

    Returns:
        是否成功
    """
    try:
        if local_storage_enabled():
            path = local_object_path(object_key)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data if isinstance(data, bytes) else data.read())
            return True
        client = get_tos_client()
        bucket = get_bucket()
        client.put_object(bucket, object_key, content=data, content_type=content_type)
        return True
    except Exception as e:
        print(f"[ERROR] TOS upload failed for {object_key}: {e}")
        raise


def download_object(object_key: str) -> bytes:
    """
    从 TOS 下载对象内容

    Args:
        object_key: 对象在 bucket 中的路径

    Returns:
        文件内容 bytes
    """
    if local_storage_enabled():
        return local_object_path(object_key).read_bytes()
    client = get_tos_client()
    bucket = get_bucket()
    resp = client.get_object(bucket, object_key)
    return resp.read()
