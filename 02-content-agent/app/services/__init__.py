# -*- coding: utf-8 -*-
"""服务模块 - 提供 LLM 和图片生成服务。

Stage 11：新增显式离线开关。CONTENT_AGENT_PROVIDER=offline 时返回离线替身
（合成内容 + 用量台账 mode=offline）；其余取值沿用真实 Provider 路径。
真实路径失败不会自动降级为离线；离线也不得触发任何收费接口。
"""
import os

from app.services.llm_service import llm_service, LLMUsageInfo, TopicsResponse, StreamResult
from app.services.offline_service import offline_llm_service, offline_image_service


def _offline_enabled() -> bool:
    """仅认显式 offline 取值；未配置/拼写错误一律走真实路径并如实报错。"""
    return os.getenv("CONTENT_AGENT_PROVIDER", "").strip().lower() == "offline"


def get_llm_service():
    """获取 LLM 服务实例（按显式开关分发真实/离线）。"""
    if _offline_enabled():
        return offline_llm_service
    return llm_service


def get_image_service():
    """获取图片服务实例。

    真实 ImageService 在导入时即构造客户端（缺 IMAGE_API_KEY 会抛错），
    因此延迟到非离线分支再导入，保证离线模式零密钥可启动。
    """
    if _offline_enabled() or os.getenv("IMAGE_PROVIDER", "").strip().lower() == "offline":
        return offline_image_service
    from app.services.image_service import image_service
    return image_service
