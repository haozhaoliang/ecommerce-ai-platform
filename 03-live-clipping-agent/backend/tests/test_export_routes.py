import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'backend'))

from app.main import app


class ExportRoutesTests(unittest.TestCase):
    def test_legacy_export_routes_are_not_registered(self):
        # FastAPI 0.128 用 _IncludedRouter 延迟展开路由，测试需读取有效路由上下文。
        route_paths = {
            context.path_format
            for route in app.routes
            for context in (route.effective_route_contexts() if hasattr(route, "effective_route_contexts") else ())
        }
        route_paths.update(getattr(route, "path", None) for route in app.routes)

        self.assertNotIn('/api/tasks/{task_id}/export/clips', route_paths)
        self.assertNotIn('/api/tasks/{task_id}/export/jianying', route_paths)
        self.assertNotIn('/api/tasks/{task_id}/export/srt', route_paths)
        self.assertNotIn('/api/tasks/{task_id}/export/captions', route_paths)


if __name__ == '__main__':
    unittest.main()
