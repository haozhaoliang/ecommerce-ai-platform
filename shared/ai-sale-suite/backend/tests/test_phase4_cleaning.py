"""回归中文紧邻号码脱敏与清洗来源追踪，不访问任何模型接口。"""
import unittest
from app.services.training_data import DataCleaner, TrainingDataPipeline, DataQuality


class CleaningGovernanceTests(unittest.TestCase):
    def test_chinese_adjacent_phone_is_masked(self):
        cleaner = DataCleaner()
        self.assertNotIn('13800138000', cleaner.clean('手机号13800138000请联系我'))
        self.assertIn('138001380001', cleaner.clean('序列号138001380001请核对'))

    def test_source_ids_survive_cleaning(self):
        messages = [
            {'id': 501, 'timestamp': 1, 'content': '我想了解商品课程服务的售后保障有哪些？', 'is_sender': False},
            {'id': 502, 'timestamp': 2, 'content': '您好，可以依据审核后的服务条款了解售后保障，购买后请保留凭证。', 'is_sender': True},
        ]
        result = TrainingDataPipeline(min_quality=DataQuality.LOW).process_session('synthetic', messages)
        self.assertEqual(result[0].metadata['source_ids'], [501, 502])
        self.assertEqual(messages[0]['id'], 501)
