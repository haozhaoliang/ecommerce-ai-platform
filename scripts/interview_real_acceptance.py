"""面试版本真实模型验收。只接收合成输入，在 HTTP 传输层计实际发送尝试。

复用业务适配器，外连地址和协议固定；计数在发送前写入台账，超时或失败
不退还次数、不回退离线。运行报告只保存状态、摘要和用量，不打印凭据。
"""
import argparse
import asyncio
from contextlib import ExitStack
from datetime import datetime, timezone
import fcntl
import hashlib
import json
import os
from pathlib import Path
import sys
from unittest.mock import patch
from urllib.parse import urlsplit
import uuid
import wave

ROOT = Path(__file__).resolve().parents[1]
RUN_DIR = ROOT / '.runtime/interview-real'
CAPS = {'chat': 25, 'asr': 2, 'embedding': 8, 'rerank': 4}
STANDARD = 'https://dashscope.aliyuncs.com'
TOKEN_PLAN = 'token-plan.cn-beijing.maas.aliyuncs.com'
ASR_PATH = '/api/v1/services/aigc/multimodal-generation/generation'
RERANK_PATH = '/api/v1/services/rerank/text-rerank/text-rerank'
DESTINATIONS = {
    (TOKEN_PLAN, '/compatible-mode/v1/chat/completions'): 'chat',
    ('dashscope.aliyuncs.com', ASR_PATH): 'asr',
    ('dashscope.aliyuncs.com', '/compatible-mode/v1/embeddings'): 'embedding',
    ('dashscope.aliyuncs.com', RERANK_PATH): 'rerank',
}


def timestamp():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


class Budget:
    """每个实际传输请求先原子预留一条 JSONL 记录，所有运行共享同一硬上限。"""
    def __init__(self, path, active):
        self.path = path
        self.active = active

    def before_send(self, request):
        url = urlsplit(str(request.url))
        if url.hostname == '127.0.0.1' and url.scheme == 'http':
            return
        channel = DESTINATIONS.get((url.hostname, url.path))
        if url.scheme != 'https' or url.port not in (None, 443) or request.method != 'POST' or channel != self.active:
            raise RuntimeError('外部目标不在本次验收白名单')
        with self.path.open('a+', encoding='utf-8') as handle:
            fcntl.flock(handle, fcntl.LOCK_EX)
            handle.seek(0)
            attempts = sum(json.loads(line)['channel'] == channel for line in handle)
            if attempts >= CAPS[channel]:
                raise RuntimeError('该通道已耗尽真实请求预算')
            handle.write(json.dumps({'channel': channel, 'attempt': attempts + 1, 'started_at': timestamp()}) + '\n')
            handle.flush()
            os.fsync(handle.fileno())

    def hooks(self, stack):
        import httpx
        modules = [httpx]
        # SDK 新版本可能选择 httpx2，即使业务代码同时安装了 httpx。
        try:
            import httpx2
        except ImportError:
            pass
        else:
            modules.append(httpx2)

        def wrap_sync(send):
            def guarded(transport, request):
                self.before_send(request)
                return send(transport, request)
            return guarded

        def wrap_async(send):
            async def guarded(transport, request):
                self.before_send(request)
                return await send(transport, request)
            return guarded

        for cls in {module.HTTPTransport for module in modules}:
            stack.enter_context(patch.object(cls, 'handle_request', wrap_sync(cls.handle_request)))
        for cls in {module.AsyncHTTPTransport for module in modules}:
            stack.enter_context(patch.object(cls, 'handle_async_request', wrap_async(cls.handle_async_request)))
        if self.active in {'embedding', 'rerank'}:
            import requests
            requests_send = requests.adapters.HTTPAdapter.send

            def guarded_requests(transport, request, *args, **kwargs):
                self.before_send(request)
                return requests_send(transport, request, *args, **kwargs)

            stack.enter_context(patch.object(requests.adapters.HTTPAdapter, 'send', guarded_requests))


def run_asr(path):
    if not path or hashlib.sha256(path.read_bytes()).hexdigest() != '66c676c1efecfb55064824fec514443262a4df1a340aee89d339d06b5730d0ab':
        raise RuntimeError('ASR 仅使用已核验的 Stage 13 合成语音')
    with wave.open(str(path)) as stream:
        duration = stream.getnframes() / stream.getframerate()
    os.environ.update(OFFLINE_MOCK='false', ASR_PROVIDER='bailian-native', ASR_API_KEY=standard_key(),
                      ASR_BASE_URL=STANDARD + ASR_PATH, ASR_MODEL='qwen-audio-3.0-asr-flash')
    sys.path.insert(0, str(ROOT / '03-live-clipping-agent/backend'))
    from app.services.transcriber import get_transcriber

    async def verify():
        return await asyncio.wait_for(get_transcriber().transcribe(str(path), audio_duration=duration), timeout=65)

    segments = asyncio.run(verify())
    words = ''.join(segment['text'] for segment in segments)
    return {'passed': '保温杯' in words and bool(segments) and all(
        0 <= item['start'] < item['end'] <= duration + 1 for item in segments),
        'seconds': round(duration, 3), 'segments': len(segments)}


def standard_key():
    value = os.environ.get('DASHSCOPE_STANDARD_API_KEY', '').strip()
    if not value:
        raise RuntimeError('缺少标准通道凭据')
    return value


def run_04(channel):
    standard_key()
    os.environ.update(COMMERCE_EMBEDDING_PROVIDER='openai-compatible',
                      COMMERCE_EMBEDDING_MODEL='text-embedding-v3',
                      COMMERCE_EMBEDDING_BASE_URL=STANDARD + '/compatible-mode/v1',
                      COMMERCE_RERANK_BASE_URL=STANDARD + RERANK_PATH,
                      COMMERCE_EMBEDDING_TIMEOUT_SECONDS='25', COMMERCE_RERANK_TIMEOUT_SECONDS='25')
    sys.path.insert(0, str(ROOT / 'shared/ai-sale-suite/backend'))
    if channel == 'embedding':
        from app.services.commerce_embedding import embed_text
        import math
        vector, model = embed_text('合成演示：这款便携保温杯的容量为 500 毫升。')
        return {'passed': len(vector) == 1024 and all(map(math.isfinite, vector)),
                'dimensions': len(vector), 'model': model}
    from app.services.commerce_reranker import rerank
    results = rerank('保温杯容量是多少？', ['便携保温杯容量为 500 毫升。', '售后申请需要提供凭据。'])
    return {'passed': len(results) == 2 and results[0]['index'] == 0, 'ranked': len(results)}


def run_01(run):
    base = os.environ['STAGE1_API_BASE']
    if not base.startswith('http://127.0.0.1:') or not os.environ['STAGE1_DB_NAME'].startswith('ecommerce_ai_interview_'):
        raise RuntimeError('01 真实验收只允许隔离合成数据环境')
    sys.path.insert(0, str(ROOT / '01-ai-customer-service/customer-service'))
    from app.enterprise.application import Application
    from app.enterprise.settings import Settings

    app = Application(Settings(mode='integrated', runtime=run / '01-real', business_url=base,
                               provider='token-plan', allow_paid=True, allow_upload=False,
                               demo=False, embedding_provider='test-hash', max_llm_calls=6, timeout=65))
    try:
        principal = app.security.authenticate(os.environ['INTERVIEW_CS_TOKEN'])
        session = app.store.create('session', principal.id, {'title': '合成面试问答'})['id']
        sku = os.environ['INTERVIEW_CLIP_SKU']
        article = os.environ['INTERVIEW_ARTICLE_ID']
        task = app.new_task(principal, session,
                            f'只根据已发布的商品知识回答：{sku} 的合成视频外观展示覆盖多久？用一句话并引用知识。')
        result = app.run(principal, task['id'])
        reply = result.get('reply', '')
        cited = any(c.startswith(article + '@') for c in result.get('citations', []))
        return {'passed': result.get('complete') is True and cited and ('三十秒' in reply or '30' in reply),
                'complete': result.get('complete'), 'target_cited': cited, 'gaps': result.get('gaps'),
                'metrics': result.get('metrics')}
    finally:
        app.close()


def run_06():
    """在隔离库经既有考核路由生成一题，验证来源和待复核权限。"""
    sys.path.insert(0, str(ROOT / 'shared/ai-sale-suite/backend'))
    os.environ.update(QUIZ_OFFLINE_MODE='false',
                      ASSESSMENT_LLM_API_KEY=os.environ['DASHSCOPE_API_KEY'],
                      ASSESSMENT_LLM_BASE_URL=f'https://{TOKEN_PLAN}/compatible-mode/v1',
                      ASSESSMENT_LLM_MODEL=os.environ.get('LLM_MODEL', 'qwen3.8-flash'),
                      ASSESSMENT_LLM_TIMEOUT_SECONDS='25')
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from app.routers.quiz import router
    app = FastAPI()
    app.include_router(router)
    headers = {'Authorization': 'Bearer ' + os.environ['INTERVIEW_ADMIN_TOKEN']}
    with TestClient(app) as client:
        response = client.post('/api/quiz/generate', headers=headers, json={
            'category': 'product_knowledge', 'count': 1, 'product_code': os.environ['INTERVIEW_PRODUCT_CODE'],
            'title': '合成切片商品知识复核验收',
        })
        if response.status_code == 200:
            detail = client.get(f"/api/quiz/{response.json()['id']}", headers=headers)
        else:
            return {'passed': False, 'http_status': response.status_code}
    if detail.status_code != 200:
        return {'passed': False, 'detail_status': detail.status_code}
    item = detail.json()
    sources_match = any(str(source['knowledge_id']) == os.environ['INTERVIEW_ARTICLE_ID']
                        for source in item['source_refs'])
    return {'passed': item['generation_mode'] == 'llm' and item['review_status'] == 'pending_review'
                      and item['question_count'] == 1 and sources_match,
            'question_count': item['question_count'], 'review_status': item['review_status'],
            'generation_mode': item['generation_mode'], 'source_matches': sources_match}


def run_02(base):
    """在合成商品上验证真实文本工作流，配图明确使用离线替身。"""
    sys.path.insert(0, str(ROOT / '02-content-agent'))
    model = os.environ.get('LLM_MODEL', 'qwen3.8-flash')
    os.environ.update(CONTENT_AGENT_PROVIDER='token-plan', IMAGE_PROVIDER='offline',
                      LLM_API_KEY=os.environ['DASHSCOPE_API_KEY'], LLM_BASE_URL=f'https://{TOKEN_PLAN}/compatible-mode/v1',
                      LLM_MODEL=model, LLM_MODEL_FAST=model, ASSET_CENTER_BASE_URL=base,
                      ASSET_CENTER_USERNAME='svc-content02', ASSET_CENTER_PASSWORD=os.environ['SERVICE_CONTENT02_PASSWORD'])
    from langgraph.checkpoint.memory import MemorySaver
    from langgraph.types import Command
    from app.graph.workflow import build_workflow_graph

    async def verify():
        graph = build_workflow_graph().compile(checkpointer=MemorySaver())
        config = {'configurable': {'thread_id': f'interview-{uuid.uuid4()}'}}
        topics = await graph.ainvoke({'topic_direction': '合成保温杯商品外观展示，禁止虚构材质和保温时长',
                                     'product_id': os.environ['INTERVIEW_PRODUCT_ID'],
                                     'sku_id': os.environ['INTERVIEW_SKU_ID'], 'delivery_version': 1}, config)
        candidates = topics.get('generated_topics', [])
        if not candidates and topics.get('__interrupt__'):
            candidates = topics['__interrupt__'][0].value.get('options', [])
        if not candidates:
            return {'passed': False, 'stage': 'topics'}
        draft = await graph.ainvoke(Command(resume={'selected_topic': candidates[0]}), config)
        if not draft.get('__interrupt__') or not draft.get('article_content'):
            return {'passed': False, 'stage': 'draft'}
        result = await graph.ainvoke(Command(resume={'action': 'approve'}), config)
        return {'passed': bool(result.get('delivery_id')), 'topics': len(candidates),
                'draft_reviewed': True, 'image_mode': 'offline', 'delivery_created': bool(result.get('delivery_id'))}

    return asyncio.run(asyncio.wait_for(verify(), timeout=65))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('channel', choices=CAPS)
    parser.add_argument('--audio', type=Path)
    parser.add_argument('--case', choices=('customer', 'assessment', 'content'), default='customer')
    parser.add_argument('--authorized', action='store_true', required=True)
    args = parser.parse_args()
    RUN_DIR.mkdir(mode=0o700, exist_ok=True, parents=True)
    status = {'channel': args.channel, 'started_at': timestamp(), 'passed': False}
    if args.channel == 'chat':
        status['case'] = args.case
    ledger = RUN_DIR / 'requests.jsonl'
    try:
        with ExitStack() as stack:
            Budget(ledger, args.channel).hooks(stack)
            if args.channel == 'asr':
                status.update(run_asr(args.audio))
            elif args.channel == 'chat':
                base = os.environ['STAGE1_API_BASE']
                if not base.startswith('http://127.0.0.1:') or not os.environ['STAGE1_DB_NAME'].startswith('ecommerce_ai_interview_'):
                    raise RuntimeError('真实业务验收只允许隔离合成数据环境')
                if args.case == 'assessment':
                    status.update(run_06())
                elif args.case == 'content':
                    status.update(run_02(base))
                else:
                    status.update(run_01(RUN_DIR))
            else:
                status.update(run_04(args.channel))
    except Exception as error:
        status['error'] = type(error).__name__
        message = str(error)
        import re
        match = re.search(r'HTTP (\d{3})', message)
        if match:
            status['http_status'] = int(match[1])
        if 'Arrearage' in message:
            status['provider_code'] = 'Arrearage'
    with (RUN_DIR / 'results.jsonl').open('a', encoding='utf-8') as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        handle.write(json.dumps(status, ensure_ascii=False) + '\n')
    print(json.dumps(status, ensure_ascii=False), flush=True)
    return 0 if status['passed'] else 1


if __name__ == '__main__':
    sys.exit(main())
