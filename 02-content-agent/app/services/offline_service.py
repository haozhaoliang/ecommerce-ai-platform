# -*- coding: utf-8 -*-
"""02 显式离线 Provider（Stage 11 工程化完善）。

业务职责：当且仅当显式设置 CONTENT_AGENT_PROVIDER=offline 时，由
app.services.get_llm_service()/get_image_service() 返回本模块替身，
让选题→文案→配图→交付的原有 LangGraph 工作流在零付费调用下可复现。

调用链与状态：
- 复用 scripts/offline_delivery_check.py 已验收的替身契约（同名方法、同返回
  类型），产品化为正式服务；不改动 graph/nodes 与交付逻辑。
- 所有产出均为原创合成内容并明确标注离线身份；Token 恒为 0，不虚构估算。
- 每次调用仍写入用量台账（mode=offline），供门户如实汇聚。
- 本模块绝不发起网络请求；真实 Provider 失败时不会自动落到这里（无静默降级）。
"""
from typing import List, Optional, Tuple

from app.services.llm_service import LLMUsageInfo, StreamResult, TopicsResponse, TopicItem
from app.services.usage_ledger import record_llm_usage

# 离线配图固定使用仓库内原创合成 SVG，不调用收费图片接口。
OFFLINE_IMAGE_URL = "/static/synthetic-fixtures/product.svg"


class OfflineLLMService:
    """离线 LLM 替身：接口与 LLMService 一致，产出为显式标注的合成内容。"""

    provider = "offline"
    model = "offline-fixture"
    model_fast = "offline-fixture"

    def _usage(self) -> LLMUsageInfo:
        """离线调用不产生真实 Token，如实记 0。"""
        return LLMUsageInfo(model=self.model)

    def _record(self, operation: str) -> None:
        record_llm_usage(operation, self.provider, self.model, "offline")

    async def plan_topics(self, topic_direction: str) -> Tuple[TopicsResponse, LLMUsageInfo]:
        """返回合成候选选题（标题中保留主题方向，便于人工识别）。"""
        self._record("plan_topics")
        direction = topic_direction or "合成商品"
        return TopicsResponse(topics=[
            TopicItem(title=f"{direction}使用指南（离线合成）"),
            TopicItem(title=f"{direction}避坑清单（离线合成）"),
            TopicItem(title=f"{direction}实测体验（离线合成）"),
        ]), self._usage()

    async def write_draft(self, topic: str, feedback: str = "",
                          revision_count: int = 0) -> Tuple[str, LLMUsageInfo]:
        """非流式草稿：与流式版本共用同一合成正文。"""
        self._record("write_draft")
        return self._draft(topic), self._usage()

    async def stream_write_draft_with_usage(self, topic: str, feedback: str = "",
                                            revision_count: int = 0,
                                            on_chunk=None) -> StreamResult:
        """流式草稿：按段回调 on_chunk，保持前端流式展示契约。"""
        self._record("stream_write_draft")
        content = self._draft(topic)
        if on_chunk:
            paragraphs = content.split("\n\n")
            for index, paragraph in enumerate(paragraphs):
                # 末段不带分隔符，保证各 chunk 拼接后与全文逐字一致。
                on_chunk(paragraph if index == len(paragraphs) - 1 else paragraph + "\n\n")
        return StreamResult(content=content, usage=self._usage())

    async def extract_visual_points(self, article_content: str) -> Tuple[List[str], LLMUsageInfo]:
        """返回合成配图要点，供离线图片服务使用。"""
        self._record("extract_visual_points")
        return ["合成商品封面展示图", "合成商品细节特写图", "合成商品使用场景图"], self._usage()

    @staticmethod
    def _draft(topic: str) -> str:
        """原创合成文案：明确标注离线身份，不含实时价格/库存等业务事实。"""
        return (
            f"# {topic}\n\n"
            "【离线合成文案 · 仅用于本地流程演示，非真实模型生成】\n\n"
            "这是合成商品的原创运营文案，用于验证选题、写作、配图与交付链路。"
            "内容不包含实时价格、库存或促销信息，相关事实请以共享业务接口为准。\n\n"
            "使用建议：先确认商品规格与适用场景，再按说明书操作；"
            "如有疑问请联系官方客服获取人工支持。\n\n"
            "欢迎在评论区留言交流你的使用体验。"
        )


class OfflineImageService:
    """离线图片替身：返回仓库内合成 SVG，不发起任何图片 API 请求。"""

    provider = "offline"
    model = "offline-fixture"

    async def generate_single_image(self, prompt: str, optimize_for_xhs: bool = True) -> Optional[str]:
        """单图接口：固定返回合成素材路径。"""
        return OFFLINE_IMAGE_URL

    async def generate_images(self, visual_points: List[str],
                              optimize_for_xhs: bool = True) -> List[str]:
        """批量接口：每个要点返回同一合成素材，数量契约与真实服务一致。"""
        if not visual_points:
            return []
        print("[OfflineImage] CONTENT_AGENT_PROVIDER=offline，使用合成配图，不调用收费接口")
        return [OFFLINE_IMAGE_URL for _ in visual_points]


# 模块级单例：与真实服务相同的获取方式，由 app.services 按显式开关分发。
offline_llm_service = OfflineLLMService()
offline_image_service = OfflineImageService()
