"""离线模型完成原LangGraph后，真实HTTP交付05；不重测旧Checkpoint。"""
import asyncio
import json
import sys
import uuid
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from langgraph.checkpoint.memory import MemorySaver
from langgraph.types import Command
from app.graph.workflow import build_workflow_graph
from app.graph.nodes.delivery import deliver_assets_node

usage = SimpleNamespace(input_tokens=0, output_tokens=0, total_tokens=0, model="offline-fixture")


class Offline:
    # planner 节点日志会读取 provider/model_fast；替身补齐同名字段，避免AttributeError误报为选题失败。
    provider = "offline-fixture"
    model_fast = "offline-fixture"

    async def plan_topics(self, direction):
        return SimpleNamespace(topics=[SimpleNamespace(title="合成商品使用指南")]), usage

    async def stream_write_draft_with_usage(self, **kwargs):
        return SimpleNamespace(content="这是合成商品的原创运营文案，仅用于本地交付验收，不包含实时价格及库存。", usage=usage)

    async def extract_visual_points(self, content):
        return ["合成商品展示图"], usage

    async def generate_images(self, points):
        return ["/static/synthetic-fixtures/product.svg"]


async def main():
    provider = Offline()
    with patch("app.graph.nodes.planner.get_llm_service", return_value=provider), \
         patch("app.graph.nodes.writer.get_llm_service", return_value=provider), \
         patch("app.graph.nodes.visualizer.get_llm_service", return_value=provider), \
         patch("app.graph.nodes.visualizer.get_image_service", return_value=provider):
        graph = build_workflow_graph().compile(checkpointer=MemorySaver())
        config = {"configurable": {"thread_id": "delivery-" + uuid.uuid4().hex}}
        await graph.ainvoke({"topic_direction": "合成商品", "product_id": sys.argv[1],
                            "sku_id": sys.argv[2], "delivery_version": 1}, config)
        await graph.ainvoke(Command(resume={"selected_topic": "合成商品使用指南"}), config)
        state = await graph.ainvoke(Command(resume={"action": "approve"}), config)
        again = await deliver_assets_node(state, config)
        assert state["delivery_id"] == again["delivery_id"]
        print(json.dumps({"delivery_id": state["delivery_id"], "task_id": config["configurable"]["thread_id"],
                          "model_mode": "offline", "delivery_status": state["delivery_status"]}))


if __name__ == "__main__":
    asyncio.run(main())
