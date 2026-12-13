"""用固定合成对话复验 08 清单、拆分和已有预测指标，不运行推理。"""
import importlib.util
import json
from pathlib import Path
import tempfile

ROOT=Path(__file__).resolve().parents[2]


def load(name):
    spec=importlib.util.spec_from_file_location(name,ROOT/'08-model-finetuning'/f'{name}.py')
    module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def run():
    dataset=load('prepare_sft')
    verifier=load('verify_dataset')
    evaluate=load('evaluate_predictions')
    base={'status':'approved','labeled_by':'synthetic-reviewer','labeled_at':'fixture'}
    rows=[dict(base,id=i,session_id=f'group-{i//2}',conversation_json=[
        {'role':'user','content':f'合成问题{i} 联系 example@example.test'},
        {'role':'assistant','content':f'合成回复{i}'}]) for i in range(60)]
    rows.extend([dict(rows[0],id=61),dict(rows[1],id=62,status='pending')])
    with tempfile.TemporaryDirectory() as directory:
        path=Path(directory)/'dataset'
        manifest=dataset.build(rows,path)
        summary=verifier.verify(path)
        assert not any('example@example.test' in p.read_text() for p in path.glob('*.jsonl'))
        with (path/'train.jsonl').open('ab') as target:
            target.write(b'\n')
        try:
            verifier.verify(path)
        except ValueError:
            tamper_rejected=True
        else:
            raise AssertionError('tampered dataset was accepted')
    scores=evaluate.evaluate([{'reference':'容量500毫升','prediction':'容量500毫升'},
                              {'reference':'容量500毫升','prediction':'容量750毫升'},
                              {'reference':'无货','prediction':'可购买'}])
    return {'input_rows':len(rows),'rejected':len(manifest['rejected']),'manifest_check':summary,
            'tamper_rejected':tamper_rejected,'synthetic_prediction_metrics':scores,'external_model_calls':0}


if __name__=='__main__':
    print(json.dumps(run(),ensure_ascii=False,indent=2))
