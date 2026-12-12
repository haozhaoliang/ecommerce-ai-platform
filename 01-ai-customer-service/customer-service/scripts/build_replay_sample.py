"""从用户已授权运行的真实验收报告与隔离DB构建脱敏离线回放样本。

只读打开business.sqlite（mode=ro），不修改真实运行产物；owner/session/task ID
替换为占位符，保留真实工具结构、证据数据、指标与回答文本。不伪造证据、不注入
预期答案；样本用于评分器与完成保护的离线回归，不代表新的真实模型运行。
"""
import argparse,json,sqlite3
from pathlib import Path

def build(report_path,db_path,output):
    report=json.loads(Path(report_path).read_text())
    case=report['cases'][0]
    final_task_id=case['result']['evidence'][0]['id'].split(':')[0] if case['result']['evidence'] else None
    conn=sqlite3.connect('file:'+str(db_path)+'?mode=ro',uri=True); conn.row_factory=sqlite3.Row
    tasks=[dict(r) for r in conn.execute("SELECT * FROM resources WHERE kind='task' ORDER BY created")]
    session_id=None; owner_id=None; turns=[]
    id_map={}
    for row in tasks:
        data=json.loads(row['body'])
        if data.get('status') not in {'completed','failed','cancelled'}: continue
        id_map[row['id']]='task-'+chr(ord('a')+len(id_map))
        session_id=data.get('session'); owner_id=row['owner']
    def redact(value):
        text=json.dumps(value,ensure_ascii=False)
        for original,placeholder in id_map.items(): text=text.replace(original,placeholder)
        if session_id: text=text.replace(session_id,'session-redacted')
        if owner_id: text=text.replace(owner_id,'owner-redacted')
        return json.loads(text)
    for row in tasks:
        if row['id'] not in id_map: continue
        data=json.loads(row['body'])
        events=[json.loads(r['body']) for r in conn.execute('SELECT body FROM events WHERE task=? ORDER BY id',(row['id'],))]
        result={k:data.get(k) for k in ('status','reply','complete','answer_kind','citations','gaps','evidence','metrics')}
        turns.append(redact({'task_id':row['id'],'message':data.get('message'),'result':result,
                             'tool_trace':[e.get('name') for e in events if e.get('type')=='tool']}))
    conn.close()
    sample={'kind':'redacted_real_run_replay','source':str(report_path),'redacted':True,
            'case_id':case['id'],'owner':'owner-redacted','session':'session-redacted',
            'note':'用户已授权真实运行的脱敏回放；仅用于离线评分/完成保护回归，不是新的真实模型运行，也不构成整体验收通过。',
            'turns':turns,'final_score_v3':case['score'],
            'budget_v3':report.get('budget')}
    Path(output).parent.mkdir(parents=True,exist_ok=True)
    Path(output).write_text(json.dumps(sample,ensure_ascii=False,indent=2))
    print(json.dumps({'output':output,'turns':len(turns),'case':case['id']},ensure_ascii=False))

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--report',required=True); parser.add_argument('--db',required=True)
    parser.add_argument('--output',default='evaluations/replay/s02-03-v3.json')
    args=parser.parse_args(); build(args.report,args.db,args.output)
