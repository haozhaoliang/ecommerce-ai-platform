"""Stage 12C 定向测试：04 Reranker 百炼原生协议契约（离线，0 网络调用）。

覆盖：原生端点推导与完整端点覆盖、请求体 input/parameters 结构、
响应 output.results 映射、非 200 与缺 results 的 fail-closed、缺 Key 报错。
"""
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from app.services import commerce_reranker as cr


class FakeResponse:
    def __init__(self, status_code=200, payload=None, text=""):
        self.status_code = status_code
        self._payload = payload or {}
        self.text = text

    def json(self):
        return self._payload


class RerankerNativeTests(unittest.TestCase):
    def setUp(self):
        self.env = mock.patch.dict(os.environ, {"DASHSCOPE_STANDARD_API_KEY": "test-key"}, clear=False)
        self.env.start()
        self.addCleanup(self.env.stop)

    def test_endpoint_derived_from_base_host(self):
        with mock.patch.dict(os.environ, {"COMMERCE_RERANK_BASE_URL": "https://dashscope.aliyuncs.com/compatible-mode/v1"}):
            self.assertEqual(
                cr._resolve_endpoint(),
                "https://dashscope.aliyuncs.com/api/v1/services/rerank/text-rerank/text-rerank",
            )

    def test_full_native_endpoint_override(self):
        url = "https://other.example/api/v1/services/rerank/text-rerank/text-rerank"
        with mock.patch.dict(os.environ, {"COMMERCE_RERANK_BASE_URL": url}):
            self.assertEqual(cr._resolve_endpoint(), url)

    def test_request_body_and_response_mapping(self):
        captured = {}

        def fake_post(url, headers=None, json=None, timeout=None):
            captured.update(url=url, json=json, headers=headers)
            return FakeResponse(payload={"output": {"results": [{"index": 2, "relevance_score": 0.9}]}, "usage": {}})

        with mock.patch.object(cr.requests, "post", side_effect=fake_post):
            results = cr.rerank("查询", ["a", "b", "c"])
        self.assertEqual(results, [{"index": 2, "relevance_score": 0.9}])
        self.assertTrue(captured["url"].endswith("/api/v1/services/rerank/text-rerank/text-rerank"))
        body = captured["json"]
        self.assertEqual(body["input"], {"query": "查询", "documents": ["a", "b", "c"]})
        self.assertEqual(body["parameters"], {"return_documents": False, "top_n": 3})
        self.assertNotIn("query", body)  # 兼容模式旧 body 结构不得残留
        self.assertEqual(captured["headers"]["Authorization"], "Bearer test-key")

    def test_non_200_raises(self):
        with mock.patch.object(cr.requests, "post", return_value=FakeResponse(404, text="")):
            with self.assertRaises(RuntimeError):
                cr.rerank("q", ["a"])

    def test_missing_output_results_raises(self):
        with mock.patch.object(cr.requests, "post", return_value=FakeResponse(payload={"results": []})):
            with self.assertRaises(RuntimeError):
                cr.rerank("q", ["a"])

    def test_missing_key_raises(self):
        with mock.patch.dict(os.environ, {"DASHSCOPE_STANDARD_API_KEY": ""}):
            with self.assertRaises(RuntimeError):
                cr.rerank("q", ["a"])


if __name__ == "__main__":
    unittest.main()
