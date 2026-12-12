"""离线评估已生成预测，不调用模型；EM/F1不代替业务事实与人工验收。"""
import argparse
import json
from collections import Counter
from pathlib import Path


def evaluate(rows):
    if not rows:
        raise ValueError('评估样本不能为空')
    scores = []
    for row in rows:
        reference = ''.join(row['reference'].split())
        prediction = ''.join(row['prediction'].split())
        overlap = sum((Counter(reference) & Counter(prediction)).values())
        f1 = 2 * overlap / (len(reference) + len(prediction)) if reference or prediction else 1.0
        scores.append((reference == prediction, f1))
    return {'samples': len(rows), 'exact_match': sum(item[0] for item in scores) / len(scores),
            'character_f1': sum(item[1] for item in scores) / len(scores)}


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('predictions', type=Path, help='JSONL: id/reference/prediction/model_version')
    args = parser.parse_args()
    print(json.dumps(evaluate([json.loads(line) for line in args.predictions.read_text().splitlines() if line.strip()])))
