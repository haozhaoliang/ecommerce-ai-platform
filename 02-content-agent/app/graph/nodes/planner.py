"""
选题规划节点
负责根据用户输入的主题方向生成候选选题
使用结构化输出（非流式）+ token统计
"""
from typing import Dict, Any
from app.graph.state import AgentState
from app.services import get_llm_service
from app.graph.metrics import MetricsContext, LLMUsage, merge_metrics


async def plan_topics_node(state: AgentState) -> Dict[str, Any]:
    """
    选题规划节点（结构化输出 + 非流式）
    
    根据用户输入的主题方向，调用 LLM 生成候选选题列表
    
    Args:
        state: 当前工作流状态
        
    Returns:
        更新后的状态字段，包含：
        - generated_topics: 选题标题列表（5个）
        - node_metrics: 节点执行指标（包含 token 统计）
    """
    topic_direction = state.get("topic_direction", "")
    existing_metrics = state.get("node_metrics", [])
    
    with MetricsContext("plan_topics") as tracker:
        try:
            # 获取 LLM 服务
            llm_service = get_llm_service()
            print(
                f"[plan_topics] invoking provider={llm_service.provider} "
                f"model={llm_service.model_fast}"
            )
            
            # 使用结构化输出方法
            topics_response, usage_info = await llm_service.plan_topics(topic_direction)
            
            # 记录 LLM 使用信息
            tracker.set_llm_usage(LLMUsage(
                input_tokens=usage_info.input_tokens,
                output_tokens=usage_info.output_tokens,
                total_tokens=usage_info.total_tokens,
                model=usage_info.model
            ))
            
            # 提取标题列表
            generated_topics = [topic.title for topic in topics_response.topics]
            if not generated_topics:
                raise ValueError("LLM返回空候选选题")
            print(
                f"[plan_topics] completed provider={llm_service.provider} "
                f"model={usage_info.model} topics_count={len(generated_topics)} "
                f"total_tokens={usage_info.total_tokens}"
            )
            
            result = {
                "generated_topics": generated_topics,
                "status": "topics_generated",
                "error": "",
            }
            
        except Exception as e:
            # 不把异常伪装成成功；由上层阻止空候选进入人工Interrupt。
            provider = getattr(locals().get("llm_service"), "provider", "unknown")
            model = getattr(locals().get("llm_service"), "model_fast", "unknown")
            if locals().get("llm_service") is not None:
                tracker.set_llm_usage(LLMUsage(model=model))
            print(f"[plan_topics] failed provider={provider} model={model} error={type(e).__name__}: {e}")
            result = {
                "generated_topics": [],
                "status": "error",
                "error": f"生成选题失败（{provider}/{model}）：{type(e).__name__}: {e}",
            }
    
    # 在 with 块结束后（tracker.stop() 已被调用），再获取指标
    metric = tracker.to_dict()
    metric["provider"] = getattr(locals().get("llm_service"), "provider", "unknown")
    if result.get("status") == "error":
        metric["error"] = result.get("error", "选题生成失败")
    result["node_metrics"] = merge_metrics(existing_metrics, metric)
    return result
