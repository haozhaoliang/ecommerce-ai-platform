"""校验已导出数据集的字节摘要、来源清单和跨集合泄漏边界。"""
import argparse
import hashlib
import json
from pathlib import Path


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def verify(root):
    """只读核对三个固定文件；返回不含对话与来源ID的摘要。"""
    manifest=json.loads((root/'manifest.json').read_text())
    splits=('train','validation','test')
    if manifest['format']!='messages-jsonl' or manifest['trained'] is not False:
        raise ValueError('不支持的清单格式')
    file_hashes={}
    sample_splits={}
    counts={}
    for split in splits:
        payload=(root/f'{split}.jsonl').read_bytes()
        file_hashes[split]=sha256(payload)
        rows=payload.splitlines()
        counts[split]=len(rows)
        for raw in rows:
            messages=json.loads(raw)['messages']
            digest=sha256(json.dumps(messages,ensure_ascii=False,sort_keys=True).encode())
            if digest in sample_splits:
                raise ValueError('重复样本')
            sample_splits[digest]=split
    if file_hashes!=manifest['hashes'] or counts!=manifest['counts']:
        raise ValueError('文件摘要或计数与清单不一致')
    if sha256(json.dumps(file_hashes,sort_keys=True).encode())!=manifest['version']:
        raise ValueError('数据集版本与文件摘要不一致')
    groups={}
    declared={}
    for source in manifest['sources']:
        group=source['source_group_sha256']
        split=source['split']
        content=source['content_sha256']
        if groups.setdefault(group,split)!=split:
            raise ValueError('会话跨数据集泄漏')
        if content in declared:
            raise ValueError('来源声明重复')
        declared[content]=split
    if declared!=sample_splits:
        raise ValueError('来源清单与样本不一致')
    return {'version':manifest['version'],'counts':counts,'unique_source_groups':len(groups),'verified':True}


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('dataset',type=Path)
    print(json.dumps(verify(parser.parse_args().dataset),ensure_ascii=False))
