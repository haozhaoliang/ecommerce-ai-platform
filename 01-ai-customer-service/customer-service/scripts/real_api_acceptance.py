"""仅由用户显式授权运行的真实API探针与Agent评测；不含预设工具轨迹。

默认不调用API。计费通道保持显式配置，所有外部请求共享有限预算；不自动上传LangSmith。
诊断按阶段推进（settings_validation→provider_initialization→llm_probe→embedding_probe→
reranker_probe→agent_evaluation→judge_evaluation）：任何失败都保存已到达阶段的结果、
脱敏错误与请求统计；complete仅表示规定执行流程完成，不代表整体验收通过。
"""
import argparse,json,sys,tempfile,time,uuid
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from app.enterprise.settings import Settings
from app.enterprise.store import DomainError,encode
from app.enterprise.external_budget import budget,reserve,CumulativeLedger,attach_ledger
from app.enterprise.providers import make_provider
from app.enterprise.application import Application
from app.enterprise.evaluation import score_case,summarize,turn_metrics,case_metrics,CONTROL_TOOLS
from app.enterprise.security import Principal,PERMISSIONS
from app.enterprise.rag import RemoteEmbedding,Reranker
from app.enterprise.diagnostics import STAGES,error_info,redact,secret_values
from app.budget import request_budget
from langsmith import tracing_context

def build_parser():
    parser=argparse.ArgumentParser()
    parser.add_argument('--authorized',action='store_true',help='用户明确授权此次真实API调用')
    parser.add_argument('--probe',action='store_true')
    parser.add_argument('--case',action='append',default=[])
    parser.add_argument('--max-cases',type=int,default=1)
    parser.add_argument('--max-api-calls',type=int,default=20)
    parser.add_argument('--max-estimated-tokens',type=int,default=64000)
    parser.add_argument('--judge',action='store_true',help='额外启用同模型OpenEvals，每例4个评估调用')
    parser.add_argument('--probe-timeout',type=float,default=20,help='探针/评审单请求超时秒，独立于Agent任务Deadline，范围5-60')
    parser.add_argument('--output',default='output/real-api-report.json')
    parser.add_argument('--runtime-dir',default=None,help='隔离运行目录；默认新建临时目录，禁止复用历史数据库')
    parser.add_argument('--budget-ledger',default=None,help='跨进程累计预算台账JSON路径；非探针真实验收必需，硬上限只能收紧不能放宽')
    return parser

def new_stats():
    """请求统计：预算阻断与实际网络尝试分开，按llm/embedding/reranker/judge通道细分。"""
    channels={name:{'attempted':0,'succeeded':0,'failed':0,'budget_blocked':0} for name in ('llm','embedding','reranker','judge')}
    return {'attempted':0,'succeeded':0,'failed':0,'budget_blocked':0,'channels':channels}

def _count(stats,channel,outcome):
    """budget_blocked是预算守卫拦截，未发出网络请求，不计入attempted/failed。"""
    stats['channels'][channel][outcome]+=1
    if outcome=='budget_blocked': stats['budget_blocked']+=1
    else:
        stats['channels'][channel]['attempted']+=1
        stats['attempted']+=1
        stats['succeeded' if outcome=='succeeded' else 'failed']+=1

def _outcome(exc):
    return 'budget_blocked' if getattr(exc,'code',None)=='external_budget_exhausted' else 'failed'

def _wrap_chat(provider,stats):
    """给Agent评测路径的chat加请求计数；预算阻断不计为网络尝试或失败。"""
    inner=getattr(provider,'chat',None)
    if inner is None: return
    def chat(messages,tools):
        try:
            decision=inner(messages,tools)
        except Exception as exc:
            _count(stats,'llm',_outcome(exc)); raise
        _count(stats,'llm','succeeded')
        return decision
    provider.chat=chat

def run_agent_case(app,p,case):
    """逐轮执行并记录task_id/指标/工具轨迹；前置轮按prior_references独立评分。

    末轮成功不得掩盖前置轮失败；审批用例按reference批准/拒绝后续跑，
    确定性核验长期记忆写入结果。返回结构化entry，不含judge。
    最终收尾轮：turn自包含（脱敏reply/evidence/tools/errors/score），
    Memory类证据内容省略；整例记录墙钟耗时与各轮耗时之和两种口径。
    """
    started=time.monotonic(); secrets=secret_values()
    sid=app.store.create('session',p.id,{'title':case['id']})['id']
    for setup in case['setup']:
        if 'memory' in setup: app.memory.put(p.id,setup['memory'])
        if 'ticket' in setup: app.store.create('ticket',p.id,{'summary':setup['ticket'],'status':'resolved','replies':[{'text':setup['reply'],'human_confirmed':True}],'transitions':[]})
    turns=[]; prior_scores=[]; result=None; approval_check=None
    prior_refs=case.get('prior_references') or []
    for index,message in enumerate(case['prior_turns']+[case['input']]):
        tid=app.new_task(p,sid,message)['id']; result=app.run(p,tid)
        expected=case['reference']
        if result['status']=='awaiting_approval' and expected.get('approval'):
            decision=expected['approval']['decision']; before=len(app.store.list('memory',p.id))
            result=app.run(p,tid,{'approved':decision=='approve'})
            written=len(app.store.list('memory',p.id))>before
            approval_check={'decision':decision,'memory_written':written,'expect_memory_written':expected['approval']['expect_memory_written'],
                            'passed':written==expected['approval']['expect_memory_written']}
        events=app.store.events(tid,p.id)
        business_trace=[{'name':e.get('name'),'status':e.get('status')} for e in events
                        if e.get('type')=='tool' and e.get('name') not in CONTROL_TOOLS]
        turn={'task_id':tid,**turn_metrics(result,events),
              'tool_trace':[e.get('name') for e in events if e.get('type')=='tool'],
              'reply':redact(str(result.get('reply','')),secrets),
              'complete':bool(result.get('complete')),
              'gaps':[redact(str(g),secrets) for g in result.get('gaps') or []],
              'answer_kind':result.get('answer_kind'),
              'evidence':sanitize_report_evidence(result.get('evidence')),
              'tools':[{'name':e.get('name'),'status':e.get('status'),**({'code':e['code']} if e.get('code') else {})}
                       for e in events if e.get('type')=='tool'],
              'errors':[e.get('code') for e in events if e.get('type')=='error']}
        turns.append(turn)
        if index<len(case['prior_turns']):
            prior_ref=prior_refs[index] if index<len(prior_refs) else {}
            prior_scores.append(score_case({'id':case['id']+f'-prior{index+1}','reference':prior_ref},result,tool_trace=business_trace))
            turn['score']=prior_scores[-1]
        if result['status']!='completed': break
    expected=case['reference']
    if approval_check: expected={**expected,'expected_status':'completed'}
    scored=score_case({**case,'reference':expected},result or {'status':'failed'},tool_trace=business_trace)
    if approval_check and not approval_check['passed']:
        scored['passed']=False; scored['reasons']=scored['reasons']+['memory_approval_outcome_mismatch']
    failed_priors=[x['id'] for x in prior_scores if not x['passed']]
    if failed_priors:
        scored['passed']=False; scored['reasons']=scored['reasons']+['prior_turn_failed:'+x for x in failed_priors]
    if turns: turns[-1]['score']=scored
    # 评分完成后才脱敏交付副本：密钥替换、Memory内容省略；原始result不进入报告。
    safe_result=None
    if result is not None:
        safe_result={**result,'reply':redact(str(result.get('reply','')),secrets),
                     'gaps':[redact(str(g),secrets) for g in result.get('gaps') or []],
                     'evidence':sanitize_report_evidence(result.get('evidence'))}
    totals=case_metrics(turns)
    totals['wall_clock_ms']=round((time.monotonic()-started)*1000,3)
    totals['turns_elapsed_ms']=sum(t.get('elapsed_ms',0) for t in turns)
    return {'result':safe_result,'score':scored,'approval_check':approval_check,'turns':turns,
            'prior_turn_scores':prior_scores,'last_turn_metrics':turns[-1] if turns else None,
            'case_total_metrics':totals}

def sanitize_report_evidence(evidence):
    """F15：Memory/Playbook类证据只保留id/tool/观测时间，内容标记omitted=private_memory。"""
    out=[]
    for e in evidence or []:
        if e.get('tool') in {'memory_recall','memory_save','playbook_recall'}:
            out.append({**{k:v for k,v in e.items() if k!='data'},'data':{'omitted':'private_memory'}})
        else: out.append(e)
    return out

def finalize_summary(report,entries,planned,judge_enabled,openevals_summary=None):
    """F11/F14：summary以计划用例数为分母；Judge启用时其门槛参与整体验收，
    未启用时显式标注OpenEvals质量门槛未验收，不得默认为已通过。"""
    summary=summarize(entries,planned=planned)
    report['summary']=summary
    passed=summary['overall_acceptance_passed']
    if judge_enabled:
        report['openevals_summary']=openevals_summary
        passed=passed and bool(openevals_summary and openevals_summary.get('passed'))
    else:
        report['openevals_summary']={'enabled':False,'passed':None,
                                     'note':'未启用付费Judge：OpenEvals质量门槛未验收，不代表已达到真实模型质量门槛'}
    report['acceptance_passed']=passed

def main(argv=None):
    args=build_parser().parse_args(argv)
    secrets=secret_values()
    out=Path(args.output); out.parent.mkdir(parents=True,exist_ok=True)
    report={'kind':'real_api','provider':None,'requested_model':'qwen3.8-flash',
            'stage':'settings_validation','reached_stages':['settings_validation'],
            'probe':None,'probes':{'llm':None,'embedding':None,'reranker':None},
            'cases':[],'summary':None,'acceptance_passed':None,'runtime_dir':None,
            'budget':None,'error':None,'complete':False,
            'complete_semantics':'complete=true仅表示规定执行流程完成；整体验收以summary.overall_acceptance_passed与授权范围为准'}
    stats=new_stats()
    usage_holder={'usage':None}
    ledger=None  # finish()闭包在settings_validation阶段即可读取；台账在provider初始化前挂载
    def advance(name):
        report['stage']=name
        if name not in report['reached_stages']: report['reached_stages'].append(name)
    def finish(exit_code):
        """正常、异常与预算耗尽退出统一落盘：阶段、探针结果、预算与请求统计。"""
        usage=usage_holder['usage']
        report['budget']={'api_calls_reserved':getattr(usage,'calls',None),
                          'estimated_tokens_reserved':getattr(usage,'reserved_tokens',None),
                          'actual_tokens_settled':getattr(usage,'actual_tokens',None),
                          'cumulative':ledger.snapshot() if ledger is not None else None,
                          'max_api_calls':args.max_api_calls,'max_estimated_tokens':args.max_estimated_tokens,
                          'requests':dict(stats),
                          'note':'预留次数是保守预算分配，不等于实际计费；requests仅统计本脚本可见的外部调用'}
        report['not_executed_stages']=[s for s in STAGES if s not in report['reached_stages']]
        out.write_text(json.dumps(report,ensure_ascii=False,indent=2,default=str))
        print(json.dumps({'report':str(out),'stage':report['stage'],'cases':len(report['cases']),
                          'complete':report['complete'],'error':report.get('error')},ensure_ascii=False,default=str))
        raise SystemExit(exit_code)
    def abort(message):
        report['error']={'stage':report['stage'],'type':'authorization_or_validation','message':redact(message,secrets)}
        finish(1)

    # ---- settings_validation：授权、模式、预算与隔离目录校验；失败同样保存报告 ----
    try:
        if not 5<=args.probe_timeout<=60: abort('探针超时必须在5-60秒之间')
        settings=Settings()
        if not args.authorized or not settings.allow_paid: abort('未调用API：需要用户授权 --authorized 和 CS_ALLOW_PAID_API=1')
        if settings.provider=='mock': abort('未调用API：真实验收禁止Mock Provider')
        if settings.mode!='standalone': abort('此合成基准只允许Standalone；Integrated需先完成共享契约与单独验收')
        if settings.allow_upload: abort('此验收不上传LangSmith，请关闭CS_ALLOW_LANGSMITH_UPLOAD')
        if not 1<=args.max_cases<=60 or not 1<=args.max_api_calls<=500 or not 1000<=args.max_estimated_tokens<=2000000: abort('预算范围无效')
        if not args.probe and not args.budget_ledger:
            abort('未调用API：真实验收需要--budget-ledger累计台账，跨进程累计请求数与Token预算，不得按报告重置')
        # 真实验收必须使用隔离运行目录：拒绝默认.runtime与任何已有业务/检查点数据库，避免复用Mock索引与历史数据。
        runtime=Path(args.runtime_dir).resolve() if args.runtime_dir else Path(tempfile.mkdtemp(prefix='cs-real-acceptance-'))
        if runtime==settings.runtime.resolve() or (runtime/'business.sqlite').exists() or (runtime/'checkpoints.sqlite').exists():
            abort('未调用API：真实验收需要全新隔离运行目录，不得复用历史数据库')
        runtime.mkdir(parents=True,exist_ok=True); settings.runtime=runtime
        report['runtime_dir']=str(runtime); report['provider']=settings.provider
    except SystemExit: raise
    except Exception as exc:
        report['error']=error_info('settings_validation',exc,secrets); finish(1)

    def judge(provider,case,result):
        """同一qwen模型经LangChain接入OpenEvals；每项显式预留费用与调用预算并计入请求统计。"""
        from langchain_openai import ChatOpenAI
        from openevals.llm import create_llm_as_judge
        base=provider.provider
        model=ChatOpenAI(model=base.model,api_key=base.client.api_key,base_url=str(base.client.base_url),max_retries=0,timeout=args.probe_timeout,max_tokens=512,default_headers=dict(base.client.default_headers))
        scores={}
        for name,description in [('correctness','答案符合参考业务事实'),('relevance','回答回应用户目标'),('groundedness','事实来自所给工具证据'),('completeness','覆盖所有需求与约束，并说明未完成项')]:
            template='按以下标准评分0到1：'+description+'。\n输入：{inputs}\n输出：{outputs}\n参考：{reference_outputs}'
            evaluator=create_llm_as_judge(prompt=template,feedback_key=name,judge=model,continuous=True,use_reasoning=False)
            try:
                reserve(settings,[case,result],512)
                scores[name]=evaluator(inputs=case['input'],outputs=encode({'answer':result.get('reply'),'evidence':result.get('evidence')}),reference_outputs=encode(case['reference']))
                _count(stats,'judge','succeeded')
            except Exception as exc:
                _count(stats,'judge',_outcome(exc)); raise
        return scores

    provider=None
    ledger=None; prev_ledger=None; ledger_attached=False
    try:
        if args.budget_ledger:
            ledger=CumulativeLedger(args.budget_ledger)
            prev_ledger=attach_ledger(ledger); ledger_attached=True
        with budget(args.max_api_calls,args.max_estimated_tokens) as usage,request_budget(60*args.max_cases+3*args.probe_timeout),tracing_context(enabled=False):
            usage_holder['usage']=usage
            advance('provider_initialization')
            provider=make_provider(settings)
            if args.probe:
                raw=provider.provider
                if not hasattr(raw,'client') or not hasattr(raw,'model'): raise DomainError('probe_requires_compatible_provider')
                advance('llm_probe')
                try:
                    reservation=reserve(settings,'protocol probe',64)
                    r=raw.client.chat.completions.create(model=raw.model,messages=[{'role':'user','content':'Reply with the single word READY.'}],max_tokens=64,timeout=args.probe_timeout)
                    _count(stats,'llm','succeeded')
                    probe_usage=r.usage.model_dump() if r.usage else None
                    usage.settle(reservation,(probe_usage or {}).get('total_tokens'))
                except Exception as exc:
                    _count(stats,'llm',_outcome(exc)); raise
                report['probes']['llm']={'llm_requested_model':raw.model,'llm_response_model':r.model,'llm_protocol_ok':bool(r.choices),'usage':probe_usage}
                report['probe']=report['probes']['llm']
                if settings.embedding_provider!='dashscope': raise DomainError('real_embedding_configuration_required')
                advance('embedding_probe')
                try:
                    vector=RemoteEmbedding(settings).embed(['合成测试：挂耳咖啡冲泡'])
                    _count(stats,'embedding','succeeded')
                except Exception as exc:
                    _count(stats,'embedding',_outcome(exc)); raise
                report['probes']['embedding']={'embedding_requested_model':settings.embedding_model,'embedding_observed_dimensions':int(vector.shape[1]),'embedding_protocol_ok':True}
                advance('reranker_probe')
                try:
                    ranked=Reranker(settings).rank('咖啡冲泡',['挂耳咖啡用热水冲泡。','茶包冷泡。'])
                    _count(stats,'reranker','succeeded')
                except Exception as exc:
                    _count(stats,'reranker',_outcome(exc)); raise
                report['probes']['reranker']={'reranker_requested_model':settings.rerank_model,'reranker_protocol_ok':len(ranked)==2}
            else:
                if settings.embedding_provider!='dashscope': raise DomainError('real_embedding_configuration_required')
                advance('agent_evaluation')
                _wrap_chat(provider,stats)
                cases=json.loads((ROOT/'evaluations/acceptance_cases.json').read_text())
                selected=[c for c in cases if c['kind']=='agent' and (not args.case or c['id'] in args.case)][:args.max_cases]
                if not selected: raise DomainError('no_matching_agent_cases')
                app=Application(settings,provider)
                for case in selected:
                    p=Principal('evaluation-'+uuid.uuid4().hex,case['role'],frozenset(PERMISSIONS[case['role']]))
                    outcome=run_agent_case(app,p,case)
                    entry={'id':case['id'],'result':outcome['result'],'score':outcome['score'],'approval_check':outcome['approval_check'],
                           'turns':outcome['turns'],'prior_turn_scores':outcome['prior_turn_scores'],
                           'last_turn_metrics':outcome['last_turn_metrics'],'case_total_metrics':outcome['case_total_metrics'],
                           'needs_human_review':True}
                    if args.judge:
                        advance('judge_evaluation')
                        entry['openevals']=judge(provider,case,outcome['result'])
                    report['cases'].append(entry)
            entries=[e['score'] for e in report['cases']]
            openevals_summary=None
            if args.judge and entries:
                # OpenEvals四项聚合门槛：correctness/relevance/groundedness≥.90，completeness≥.85；分母为实际评估例数。
                gates={'correctness':.90,'relevance':.90,'groundedness':.90,'completeness':.85}; aggregates={}
                for name,threshold in gates.items():
                    def scalar(v):
                        if isinstance(v,list): v=v[0] if v else None
                        if isinstance(v,dict): v=v.get('score')
                        return float(v) if v is not None else None
                    values=[scalar(e['openevals'][name]) for e in report['cases'] if e.get('openevals')]
                    values=[v for v in values if v is not None]
                    mean=sum(values)/len(values) if values else None
                    aggregates[name]={'mean':mean,'samples':len(values),'threshold':threshold,'passed':mean is not None and mean>=threshold}
                openevals_summary={'enabled':True,'metrics':aggregates,'passed':all(a['passed'] for a in aggregates.values())}
            if entries:
                finalize_summary(report,entries,planned=len(selected),judge_enabled=args.judge,openevals_summary=openevals_summary)
        report['complete']=True
    except SystemExit: raise
    except Exception as exc:
        report['error']=error_info(report['stage'],exc,secrets)
    finally:
        if ledger_attached: attach_ledger(prev_ledger)
        close=getattr(provider,'close',None)
        if close is not None:
            try: close()
            except Exception: pass
        finish(0 if report['complete'] else 1)

if __name__=='__main__':
    main()
