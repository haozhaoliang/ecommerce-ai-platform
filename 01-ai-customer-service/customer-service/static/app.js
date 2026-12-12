/* 企业客服工作台：所有权限以服务端为准；模型文本先转义，禁止原始HTML执行。 */
'use strict';
const $=id=>document.getElementById(id);
let token=sessionStorage.getItem('cs-token')||'', me=null, session=null, task=null, basket=[], editingList=null, editingMemory=null, editingPlaybook=null, busy=false;
const escapeHTML=s=>String(s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const STATUS_TEXT={queued:'排队中',running:'执行中',completed:'已完成',failed:'未完成',cancelled:'已停止',awaiting_approval:'等待确认'};
const TOOL_TEXT={product_search:'搜索商品',product_facts:'查询商品事实',calculator:'数值计算',purchase_quote:'采购报价',purchase_plan:'采购规划',knowledge_search:'检索知识',playbook_recall:'召回员工流程',memory_recall:'召回个人记忆',memory_save:'保存个人记忆',memory_forget:'删除个人记忆',list_read:'读取虚拟清单',list_save:'保存虚拟清单',list_delete:'删除虚拟清单',ticket_create:'登记人工工单',ticket_read:'查询工单',request_plan:'升级任务规划',finish:'提交最终回答',mcp_business:'MCP业务调用'};
const ERROR_TEXT={cancelled:'任务已停止',deadline_exhausted:'处理超时，已安全停止',budget_exhausted:'Token预算已用尽',llm_budget_exhausted:'模型调用次数达到上限',context_token_budget_exhausted:'上下文超出Token预算',tool_budget_exhausted:'工具调用次数达到上限',model_output_truncated:'模型输出被截断',empty_model_response:'模型返回空内容',model_api_failed:'模型服务调用失败',correction_limit_exhausted:'多次纠正仍未通过证据校验',execution_failed:'系统执行异常',session_has_active_task:'当前会话还有正在执行的任务',task_busy:'任务正在执行中',not_awaiting_approval:'该任务不在等待确认状态',task_not_finished:'任务尚未结束，不能重新生成',task_already_finished:'任务已结束，无需恢复；如需新回答请使用重新生成',version_conflict:'数据已被更新，请刷新后重试',version_required:'请刷新后重试（缺少版本号）',unauthorized:'登录已过期，请重新登录',forbidden:'当前身份无权执行此操作',invalid_tool_input:'工具参数不符合要求',unknown_tool:'未知工具',paid_api_not_authorized:'真实模型调用未授权（当前为离线模式）',debug_write_forbidden:'开发者调试仅允许只读工具',standalone_does_not_write_shared:'Standalone模式不写入共享平台',shared_candidate_submission_contract_pending:'共享审核契约待验证，暂不能提交',invalid_ticket_transition:'工单状态流转不合法',ticket_closed:'工单已关闭',active_session_cannot_delete:'会话内还有进行中的任务，不能删除',idempotency_conflict:'重复操作参数不一致，已拒绝'};
const friendlyError=code=>ERROR_TEXT[code]?ERROR_TEXT[code]+'（'+code+'）':code;
const TICKET_TEXT={open:'待处理',in_progress:'处理中',waiting_customer:'等待客户',resolved:'已解决',closed:'已关闭'};
function stepsBox(){const welcome=$('messages').querySelector('.welcome');if(welcome)welcome.remove();const box=document.createElement('details');box.className='run-steps';box.open=true;box.append(text('summary','执行过程'));const list=document.createElement('div');list.className='step-list';box.append(list);$('messages').append(box);return box;}
function jsonDetails(summary,obj){if(obj===undefined||obj===null)return null;const d=document.createElement('details');d.className='step-io';d.append(text('summary',summary));const pre=document.createElement('pre');pre.textContent=typeof obj==='string'?obj:JSON.stringify(obj,null,2);d.append(pre);return d;}
function stepRow(box,cls,label){const row=document.createElement('div');row.className='step '+cls;row.append(text('span',label,'step-label'));box.querySelector('.step-list').append(row);$('messages').scrollTop=$('messages').scrollHeight;return row;}
function applyEvent(box,event){const t=event.type;
if(t==='route')stepRow(box,'route','执行模式：'+(event.route==='deliberative'?'规划执行（Deliberative）':'即时执行（Reactive）'));
else if(t==='llm')stepRow(box,'llm','模型调用 #'+event.call+(event.purpose&&event.purpose!=='main'?'（检索增强·'+event.purpose+'）':'')+' · '+(event.latency_ms??'—')+'ms · Token '+(event.tokens??'约'+event.estimated_tokens));
else if(t==='tool'){const label=(TOOL_TEXT[event.name]||event.name)+(event.status==='reused'?' · 复用缓存（去重）':event.status==='error'?' · 失败':'')+(event.latency_ms!=null&&event.status!=='reused'?' · '+event.latency_ms+'ms':'');const row=stepRow(box,'tool-'+event.status,label);const io=document.createElement('div');io.className='step-io-group';const inp=jsonDetails('输入',event.input),out=jsonDetails('输出',event.output);if(inp)io.append(inp);if(out)io.append(out);if(event.status==='error')io.append(text('p',friendlyError(event.code)+(event.message?'：'+event.message:''),'step-error'));if(io.childNodes.length)row.append(io);}
else if(t==='rag')stepRow(box,'rag','知识检索（RAG）· 快照 '+String(event.snapshot||'').slice(0,8)+' · 查询 '+event.query_count+' 条 · 候选块 '+event.eligible_chunks+' · 命中 '+event.hits+' · 融合 '+event.fusion+' · 重排 '+event.rerank+(event.enhancement&&event.enhancement!=='none'?' · 增强 '+event.enhancement:''));
else if(t==='memory')stepRow(box,'memory','个人记忆 · '+(event.action==='recall'?'召回（策略 '+event.strategy+'，命中 '+event.matches+'）':event.action==='save'?'保存成功':'删除成功'));
else if(t==='error')stepRow(box,'error','执行错误：'+friendlyError(event.code));
else if(t==='status'&&event.status&&event.status!=='running')stepRow(box,'status','任务状态：'+(STATUS_TEXT[event.status]||event.status));}
function traceNode(ev){const d=document.createElement('details');d.className='trace-node trace-'+(ev.status||ev.type);let label;
if(ev.type==='tool')label=(TOOL_TEXT[ev.name]||ev.name)+' · '+(ev.status==='ok'?'成功':ev.status==='reused'?'复用（去重）':'失败')+(ev.latency_ms!=null?' · '+ev.latency_ms+'ms':'');
else if(ev.type==='rag')label='RAG检索 · 命中 '+ev.hits+' · 候选块 '+ev.eligible_chunks+' · 增强 '+ev.enhancement+' · 重排 '+ev.rerank;
else if(ev.type==='memory')label='Memory · '+(ev.action==='recall'?'召回':ev.action==='save'?'保存':'删除')+(ev.strategy?' · 策略 '+ev.strategy:'')+(ev.matches!=null?' · 命中 '+ev.matches:'');
else if(ev.type==='error')label='错误/守卫纠正 · '+friendlyError(ev.code);
else if(ev.type==='route')label='路由 · '+(ev.route==='deliberative'?'规划执行':'即时执行')+'（'+ev.reason+'）';
else if(ev.type==='status')label='状态 · '+(STATUS_TEXT[ev.status]||ev.status);
else label=ev.type;
d.append(text('summary',label));
if(ev.message)d.append(text('p',ev.message,'step-error'));
const inp=jsonDetails('输入',ev.input),out=jsonDetails('输出',ev.output);
if(inp)d.append(inp);if(out)d.append(out);
if(ev.type==='status'&&ev.metrics)d.append(jsonDetails('指标',ev.metrics));
if(!inp&&!out&&!ev.message&&ev.type!=='status')d.append(text('pre',JSON.stringify(ev,null,2)));
return d;}
async function renderTrace(tid){const events=await api('/api/developer/tasks/'+tid+'/trace');const root=$('trace-tree');root.replaceChildren();root.hidden=false;$('developer-trace').hidden=true;if(!events.length){root.append(text('p','暂无执行事件'));return;}let group=null;
for(const ev of events){
if(ev.type==='llm'){group=document.createElement('details');group.className='trace-group';group.open=true;group.append(text('summary','模型调用 #'+ev.call+(ev.purpose&&ev.purpose!=='main'?'（检索增强·'+ev.purpose+'）':'')+' · '+(ev.latency_ms??'—')+'ms · Token '+(ev.tokens??'约'+ev.estimated_tokens)+(ev.tool_names&&ev.tool_names.length?' · 请求工具：'+ev.tool_names.map(n=>TOOL_TEXT[n]||n).join('、'):' · 直接回答')));root.append(group);}
else if(ev.type==='tool'||ev.type==='rag'||ev.type==='memory'||ev.type==='error'){const node=traceNode(ev);(group||root).append(node);if(ev.type==='error'||ev.status==='error')node.classList.add('correction');}
else{root.append(traceNode(ev));group=null;}}}
function notice(text){$('notice').textContent=friendlyError(text);clearTimeout(notice.timer);notice.timer=setTimeout(()=>$('notice').textContent='',6000);}
async function api(path,method='GET',body){const r=await fetch(path,{method,headers:{'Authorization':'Bearer '+token,...(body!==undefined?{'Content-Type':'application/json'}:{})},body:body===undefined?undefined:JSON.stringify(body)});const data=await r.json();if(!r.ok){const error=data.error||data.detail||r.status;throw Error(typeof error==='string'?error:JSON.stringify(error));}return data;}
const action=fn=>async e=>{try{await fn(e);}catch(error){notice(error.message);}};
function button(label,fn){const b=document.createElement('button');b.textContent=label;b.onclick=action(fn);return b;}
function text(tag,value,cls){const node=document.createElement(tag);node.textContent=value;if(cls)node.className=cls;return node;}
function dump(id,value){$(id).textContent=JSON.stringify(value,null,2);}
function markdown(raw){const lines=escapeHTML(String(raw)).split('\n');let html='',i=0,list=null,inQuote=false,para=[];
const inline=s=>s.replace(/`([^`]+)`/g,'<code>$1</code>').replace(/\*\*([^*]+)\*\*/g,'<strong>$1</strong>').replace(/(^|[^*])\*([^*\s][^*]*)\*(?!\*)/g,'$1<em>$2</em>').replace(/\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g,'<a href="$2" target="_blank" rel="noopener noreferrer">$1</a>');
const flushPara=()=>{if(para.length){html+='<p>'+inline(para.join(' '))+'</p>';para=[];}};
const closeList=()=>{if(list){html+='</'+list+'>';list=null;}};
const closeQuote=()=>{if(inQuote){html+='</blockquote>';inQuote=false;}};
while(i<lines.length){const line=lines[i];
if(/^```/.test(line.trim())){flushPara();closeList();closeQuote();const code=[];i++;while(i<lines.length&&!/^```/.test(lines[i].trim())){code.push(lines[i]);i++;}i++;html+='<pre class="code-block"><code>'+code.join('\n')+'</code></pre>';continue;}
if(/^\s*\|.*\|\s*$/.test(line)){flushPara();closeList();closeQuote();const rows=[];while(i<lines.length&&/^\s*\|.*\|\s*$/.test(lines[i])){rows.push(lines[i].trim());i++;}const hasHeader=/^\|[\s:|\-]+\|$/.test(rows[1]||'');html+='<table>';rows.forEach((r,idx)=>{if(/^\|[\s:|\-]+\|$/.test(r))return;const tag=(idx===0&&hasHeader)?'th':'td';html+='<tr>'+r.slice(1,-1).split('|').map(c=>'<'+tag+'>'+inline(c.trim())+'</'+tag+'>').join('')+'</tr>';});html+='</table>';continue;}
const heading=line.match(/^(#{1,6})\s+(.*)$/);if(heading){flushPara();closeList();closeQuote();const level=Math.min(6,Math.max(3,heading[1].length));html+='<h'+level+'>'+inline(heading[2])+'</h'+level+'>';i++;continue;}
if(/^\s*(---+|\*\*\*+)\s*$/.test(line)){flushPara();closeList();closeQuote();html+='<hr>';i++;continue;}
const quote=line.match(/^&gt;\s?(.*)$/);if(quote){flushPara();closeList();if(!inQuote){html+='<blockquote>';inQuote=true;}html+='<p>'+inline(quote[1])+'</p>';i++;continue;}
closeQuote();
const ul=line.match(/^\s*[-*]\s+(.*)$/),ol=line.match(/^\s*\d+[.)]\s+(.*)$/);
if(ul||ol){flushPara();const kind=ul?'ul':'ol';if(list!==kind){closeList();html+='<'+kind+'>';list=kind;}html+='<li>'+inline((ul||ol)[1])+'</li>';i++;continue;}
closeList();
if(!line.trim()){flushPara();i++;continue;}
para.push(line.trim());i++;}
flushPara();closeList();closeQuote();return html;}
function message(role,content){const welcome=$('messages').querySelector('.welcome');if(welcome)welcome.remove();const m=document.createElement('div');m.className='msg '+(role==='user'?'user':'bot');if(role==='user')m.textContent=content;else m.innerHTML=markdown(content);$('messages').append(m);$('messages').scrollTop=$('messages').scrollHeight;return m;}
function panel(name){for(const n of ['service','employee','developer'])$(n+'-panel').hidden=n!==name;document.querySelectorAll('[data-panel]').forEach(b=>b.classList.toggle('selected',b.dataset.panel===name));if(name==='employee')loadEmployee().catch(e=>notice(e.message));if(name==='developer')loadDeveloper().catch(e=>notice(e.message));}
function toolPanel(name){for(const n of ['catalog','lists','memory','tickets'])$(n+'-tool').hidden=n!==name;document.querySelectorAll('[data-tool]').forEach(b=>b.classList.toggle('selected',b.dataset.tool===name));if(name==='lists')loadLists();if(name==='memory')loadMemories();if(name==='tickets')loadTickets();}
async function login(){const result=await api('/api/auth/login','POST',{username:$('username').value,password:$('password').value});token=result.access_token;sessionStorage.setItem('cs-token',token);await enter();}
async function enter(){me=await api('/api/auth/me');$('login-panel').hidden=true;$('workspace').hidden=false;$('logout').hidden=false;$('identity').textContent=me.id+' · '+me.role;$('workspace-name').textContent={customer:'客户工作台',employee:'员工工作台',developer:'开发者工作台'}[me.role];$('employee-tab').hidden=me.role!=='employee';$('developer-tab').hidden=me.role!=='developer';$('execution-mode').hidden=me.role!=='developer';await loadSessions();if(!session)await newSession();panel('service');}
async function loadSessions(){const rows=await api('/api/sessions');$('session-list').replaceChildren();for(const row of rows){const b=button(row.data.title,()=>selectSession(row.id));b.className='session-item'+(session===row.id?' selected':'');$('session-list').append(b);}if(!session&&rows.length)await selectSession(rows[0].id);}
async function newSession(){if(busy)throw Error('请先停止当前生成');const row=await api('/api/sessions','POST',{title:'新会话'});await selectSession(row.id);}
async function selectSession(id){if(busy&&session!==id)throw Error('请先停止当前生成');session=id;const data=await api('/api/sessions/'+id);$('messages').replaceChildren();$('chat-title').textContent=data.session.data.title;$('session-title').value=data.session.data.title;const taskData=new Map(data.tasks.map(row=>[row.id,row.data]));for(const m of data.messages){const node=message(m.role,m.content);const result=taskData.get(m.task);if(m.role==='assistant'&&result)renderEvidence(node,result.evidence||[],result.citations||[]);}task=data.tasks[0]?.id||null;$('approval').hidden=true;if(data.tasks[0]?.data.status==='awaiting_approval')showApproval(data.tasks[0]);await loadSessions();}
function setBusy(value){busy=value;$('send').disabled=value;$('stop').hidden=!value;$('regenerate').disabled=value;}
async function submit(){if(!session)await newSession();const content=$('message').value.trim();if(!content)return;message('user',content);$('message').value='';const row=await api('/api/tasks','POST',{session,message:content,mode:$('execution-mode').value});task=row.id;await watch(row.id);}
async function watch(tid){setBusy(true);$('run-status').textContent='正在处理…';let draft=null,gotResult=false;const box=stepsBox();try{const response=await fetch('/api/tasks/'+tid+'/events',{headers:{Authorization:'Bearer '+token}});if(!response.ok)throw Error('无法读取执行事件');const reader=response.body.getReader(), decoder=new TextDecoder();let buffer='';while(true){const {value,done}=await reader.read();if(done)break;buffer+=decoder.decode(value,{stream:true});let index;while((index=buffer.indexOf('\n\n'))>=0){const frame=buffer.slice(0,index);buffer=buffer.slice(index+2);if(!frame.startsWith('data: '))continue;const event=JSON.parse(frame.slice(6));if(event.type==='delta'){if(!draft){draft=message('assistant','');draft.classList.add('tentative');draft.dataset.final='false';}draft.textContent+=event.text;$('messages').scrollTop=$('messages').scrollHeight;}else if(event.type==='stream_end'){$('run-status').textContent='事件流结束（超时）；未收到最终验证结果，暂定内容不作为最终答案';}else if(event.type==='result'){gotResult=true;const result=event.task.data;if(draft)draft.remove();const failed=result.status==='failed'||result.status==='cancelled';const reply=result.reply||(failed?friendlyError((result.gaps||[])[0]||'execution_failed'):'');if(reply){const node=message('assistant',reply);node.dataset.final='true';if(failed)node.classList.add('failed');renderEvidence(node,result.evidence||[],result.citations||[]);}if(result.status==='awaiting_approval')showApproval(event.task);const m=result.metrics||{};const summary=(STATUS_TEXT[result.status]||result.status)+(result.test_provider?' · 离线替身 ':' · 模型 ')+(m.llm_calls||0)+' 次 · 工具 '+(m.tool_calls||0)+' 次 · 耗时 '+((m.elapsed_ms||0)/1000).toFixed(1)+'s'+(result.test_provider?' · 外部模型请求 0 次':' · Token '+(m.tokens||0));$('run-status').textContent=summary;box.querySelector('summary').textContent='执行过程 · '+summary;box.open=false;}else applyEvent(box,event);}}if(!gotResult&&draft){draft.classList.add('tentative');draft.dataset.final='false';$('run-status').textContent='连接结束但未收到最终验证结果；暂定内容不作为最终答案';}}finally{setBusy(false);}}
function showApproval(row){$('approval').hidden=false;$('approval').replaceChildren(text('p','确认保存长期个人记忆：'+(row.data.approval?.proposal?.text||'')));for(const [label,approved] of [['确认保存',true],['拒绝',false]])$('approval').append(button(label,async()=>{await api('/api/tasks/'+row.id+'/resume','POST',{approved});$('approval').hidden=true;await watch(row.id);}));}
// 任务的 citations 是最终回答绑定的知识引用。每个证据组仍可包含多条检索命中。
function renderEvidence(node,evidence,citations){
  if(!evidence.length)return;
  const hits=new Map(), otherEvidence=[];
  for(const e of evidence){
    if(e.tool==='knowledge_search'){
      for(const item of e.data?.items||[])if(item.citation&&!hits.has(item.citation))hits.set(item.citation,item);
    }else otherEvidence.push(e);
  }
  const citedSet=new Set(citations);
  const cited=[...citedSet].filter(id=>hits.has(id));
  const uncited=[...hits.keys()].filter(id=>!citedSet.has(id));
  const counts=[];
  if(hits.size)counts.push('最终引用 '+cited.length+' 条','检索命中 '+hits.size+' 条');
  if(otherEvidence.length)counts.push('业务证据 '+otherEvidence.length+' 组');
  if(!counts.length)return;
  const box=document.createElement('details');
  box.className='evidence-cards';
  box.append(text('summary','查看业务证据与知识来源（'+counts.join(' · ')+'）'));
  function citationCard(id){
    const item=hits.get(id);
    const card=document.createElement('div');
    card.className='citation-card';
    card.append(text('h4',item.title||item.document_id||'知识片段'),
      text('p',String(item.content||'').slice(0,300)),
      text('div','知识 '+(item.document_id||id)+(item.version!=null?' · v'+item.version:'')+' · 来源 '+(item.source||'已发布知识快照'),'metadata'));
    return card;
  }
  if(hits.size)box.append(text('h4',cited.length?'最终引用（'+cited.length+'）':'本次回答没有绑定知识引用'),...cited.map(citationCard));
  if(uncited.length){
    const group=document.createElement('details');
    group.append(text('summary','其他检索命中（未引用，'+uncited.length+' 条）'),...uncited.map(citationCard));
    box.append(group);
  }
  for(const e of otherEvidence){const d=e.data||{};
if(e.tool==='product_facts')box.append(productCard(d));
else if(e.tool==='purchase_quote'||e.tool==='purchase_plan'){const card=document.createElement('div');card.className='quote-card';card.append(text('h4',e.tool==='purchase_plan'?'采购规划方案':'采购报价'));if(e.tool==='purchase_plan')card.append(text('span',d.feasible?'满足分组需求与库存':'不可行：'+(d.gap||'库存不足'),'badge'));for(const p of d.lines||[])card.append(productCard(p));const sum=document.createElement('div');sum.className='quote-summary';sum.append(text('span','合计 ¥'+(d.total??'—'),'product-price'),text('span','预算 '+(d.budget??'未设置')+' · '+(d.within_budget?'预算内':'超预算')+' · '+(d.in_stock?'库存充足':'库存不足')+(d.remaining!=null?' · 剩余 ¥'+d.remaining:''),'metadata'));card.append(sum);box.append(card);}
else if(e.tool==='calculator'){const card=document.createElement('div');card.className='calc-card';const op={add:'+',subtract:'−',multiply:'×',divide:'÷',ratio:'%',ceil_divide:'÷⌈'}[d.operation]||d.operation;card.append(text('h4','数值计算'),text('p',(d.operands||[]).join(' '+op+' ')+' = '+d.result),text('div','Decimal精确计算 · 证据 '+e.id,'metadata'));box.append(card);}
else if(d.lines)for(const p of d.lines)box.append(productCard(p));
else box.append(text('p',(TOOL_TEXT[e.tool]||e.tool)+' · '+e.observed_at));}node.append(box);}
function productCard(p){const c=document.createElement('div');c.className='product-card';c.append(text('span',p.synthetic?'合成示例商品':'04业务API','badge'),text('h3',p.name),text('p',p.description||''));if(p.amount!==undefined)c.append(text('div','¥'+p.amount,'product-price'),text('div',(p.inventory_error?'库存暂无法确认':'可售 '+p.available)+' · 每盒 '+(p.attributes?.packs_per_box||'—')+' 包','metadata'));c.append(text('div',p.sku+(p.observed_at?' · '+p.observed_at:''),'metadata'));c.append(button('加入虚拟清单',async()=>{const current=basket.find(x=>x.sku===p.sku);if(current)current.quantity++;else basket.push({sku:p.sku,name:p.name,quantity:1});renderBasket();toolPanel('lists');}));return c;}
async function searchProducts(){const result=await api('/api/catalog/search?query='+encodeURIComponent($('product-query').value));$('products').replaceChildren();if(!result.items.length)$('products').append(text('p','没有找到匹配商品，可以换个名称或属性。','hint'));for(const item of result.items){const p=await api('/api/catalog/'+encodeURIComponent(item.sku||item.sku_code));$('products').append(productCard(p));}}
function renderBasket(){$('basket').replaceChildren();for(const item of basket){const row=document.createElement('div');row.className='basket-row';row.append(text('span',item.name||item.sku));const qty=document.createElement('input');qty.type='number';qty.min='1';qty.max='10000';qty.value=item.quantity;qty.setAttribute('aria-label',item.sku+' 数量');qty.onchange=()=>{item.quantity=Number(qty.value);};row.append(qty,button('移除',()=>{basket=basket.filter(x=>x!==item);renderBasket();}));$('basket').append(row);}}
function basketBody(){return {items:basket.map(x=>({sku:x.sku,quantity:x.quantity})),budget:$('list-budget').value||null};}
function renderQuote(data){$('quote-result').replaceChildren();const card=document.createElement('div');card.className='quote-total';card.append(text('p','当前商品金额'),text('strong','¥'+data.total),text('p',(data.within_budget?'符合预算':'超出预算')+' · '+(data.in_stock?'库存满足':'库存不足')));for(const l of data.lines)card.append(text('p',l.name+' × '+l.quantity+' = ¥'+l.subtotal+(l.unit_price?'，每包 ¥'+l.unit_price:'')));$('quote-result').append(card);}
async function loadLists(){try{const rows=await api('/api/lists');$('saved-lists').replaceChildren();for(const r of rows){const c=document.createElement('div');c.className='item-card';c.append(text('h3',r.data.name),text('p',r.data.items.length+' 种商品 · 版本 '+r.version),button('恢复 / 调整',()=>{editingList=r;basket=r.data.items.map(x=>({...x}));$('list-name').value=r.data.name;$('list-budget').value=r.data.budget||'';renderBasket();}),button('重新计价',async()=>renderQuote(await api('/api/lists/'+r.id+'/quote','POST'))),button('删除',async()=>{await api('/api/lists/'+r.id,'DELETE');await loadLists();}));$('saved-lists').append(c);}}catch(e){notice(e.message);}}
async function loadMemories(){try{const rows=await api('/api/memories');$('memories').replaceChildren();for(const r of rows){const c=document.createElement('div');c.className='item-card';c.append(text('p',r.data.text),text('small','个人记忆 · 版本 '+r.version),button('修改',()=>{editingMemory=r;$('memory-text').value=r.data.text;}),button('遗忘',async()=>{await api('/api/memories/'+r.id,'DELETE');await loadMemories();}));$('memories').append(c);}}catch(e){notice(e.message);}}
function ticketCard(r,staff=false){const card=document.createElement('div');card.className='ticket-card';card.append(text('span',TICKET_TEXT[r.data.status]||r.data.status,'badge'),text('p',r.data.summary),text('small','工单 '+r.id.slice(0,8)));for(const reply of r.data.replies)card.append(text('p','人工回复：'+reply.text));if(staff){const status=document.createElement('select');status.setAttribute('aria-label','工单状态');for(const s of ['open','in_progress','waiting_customer','resolved','closed']){const o=document.createElement('option');o.value=s;o.textContent=TICKET_TEXT[s]||s;status.append(o);}status.value=r.data.status;const reply=document.createElement('textarea');reply.placeholder='编辑并确认人工回复';reply.setAttribute('aria-label','人工回复');card.append(status,reply,button('确认更新并回复',async()=>{await api('/api/tickets/'+r.id,'PATCH',{status:status.value,reply:reply.value,version:r.version});await loadEmployee();}),button('AI辅助草稿',async()=>{const t=await api('/api/tickets/'+r.id+'/assist','POST');panel('service');await selectSession(t.data.session);task=t.id;await watch(t.id);}),button('提取候选',()=>{$('candidate-ticket').value=r.id;$('candidate-title').value=r.data.summary.slice(0,100);$('candidate-content').value=r.data.replies.map(x=>x.text).join('\n');notice('请人工核对并补充候选内容后保存。');}));}return card;}
async function loadTickets(){try{$('my-tickets').replaceChildren(...(await api('/api/tickets')).map(r=>ticketCard(r)));}catch(e){notice(e.message);}}
async function loadEmployee(){const [tickets,metrics,candidates,playbooks]=await Promise.all(['/api/tickets','/api/metrics','/api/candidates','/api/playbooks'].map(p=>api(p)));$('employee-tickets').replaceChildren(...tickets.map(r=>ticketCard(r,true)));$('employee-metrics').textContent='工单 '+metrics.tickets+' · 反馈 '+metrics.feedback_samples+' · 平均满意度 '+(metrics.mean_rating??'暂无')+' · '+Object.entries(metrics.status_counts||{}).map(([k,v])=>(TICKET_TEXT[k]||k)+' '+v).join(' · ');$('candidates').replaceChildren();for(const r of candidates){const c=document.createElement('div');c.className='item-card';c.append(text('h3',r.data.title),text('span','待审核 · 不可信知识','badge'),text('p',r.data.content),button('提交共享审核',async()=>{await api('/api/candidates/'+r.id+'/submit','POST');notice('已提交');}));$('candidates').append(c);}$('playbooks').replaceChildren();for(const r of playbooks){const c=document.createElement('div');c.className='item-card';c.append(text('h3',r.data.title),text('p',r.data.content),text('span',r.data.active?'已人工启用':'草稿','badge'),button('编辑',()=>{editingPlaybook=r;$('playbook-title').value=r.data.title;$('playbook-content').value=r.data.content;$('playbook-active').checked=r.data.active;}),button('删除',async()=>{await api('/api/playbooks/'+r.id,'DELETE');await loadEmployee();}));$('playbooks').append(c);}}
async function loadDeveloper(){const [tasks,tools]=await Promise.all([api('/api/tasks'),api('/api/developer/tools')]);$('developer-tasks').replaceChildren();for(const r of tasks){const c=document.createElement('div');c.className='item-card';const m=r.data.metrics||{};c.append(text('span',STATUS_TEXT[r.data.status]||r.data.status,'badge'),text('p',r.id.slice(0,8)+' · '+String(r.data.message||'').slice(0,60)),text('small','模型 '+(m.llm_calls||0)+' 次 · 工具 '+(m.tool_calls||0)+' 次 · Token '+(m.tokens||0)+' · 耗时 '+((m.elapsed_ms||0)/1000).toFixed(1)+'s'));c.append(button('执行轨迹树',async()=>{await renderTrace(r.id);}),button('原始JSON',async()=>{$('trace-tree').hidden=true;$('developer-trace').hidden=false;dump('developer-trace',await api('/api/developer/tasks/'+r.id+'/trace'));}),button('检查任务',()=>{$('trace-tree').hidden=true;$('developer-trace').hidden=false;dump('developer-trace',{status:r.data.status,metrics:r.data.metrics,route:r.data.route,plan:r.data.plan,evidence:(r.data.evidence||[]).map(e=>({id:e.id,tool:e.tool,observed_at:e.observed_at}))});}),button('恢复任务',async()=>{await api('/api/tasks/'+r.id+'/recover','POST');notice('已请求恢复');}));$('developer-tasks').append(c);}$('tool-name').replaceChildren();for(const t of tools){const o=document.createElement('option');o.value=t.name;o.textContent=t.name;$('tool-name').append(o);}dump('prompts-result',{tools});}
$('selfcheck').onclick=action(async()=>{const t=await api('/api/developer/selfcheck','POST');panel('service');await selectSession(t.data.session);task=t.id;await watch(t.id);notice('链路自检完成；可回到开发者工作台查看该任务的执行轨迹树');});
$('login-form').onsubmit=action(async e=>{e.preventDefault();await login();});
$('logout').onclick=()=>{sessionStorage.removeItem('cs-token');location.reload();};
document.querySelectorAll('[data-demo]').forEach(b=>b.onclick=action(async()=>{$('username').value='demo-'+b.dataset.demo;$('password').value='local-demo-only-2026';await login();}));
document.querySelectorAll('[data-panel]').forEach(b=>b.onclick=()=>panel(b.dataset.panel));
document.querySelectorAll('[data-tool]').forEach(b=>b.onclick=()=>toolPanel(b.dataset.tool));
$('new-session').onclick=action(newSession);
$('rename-session').onclick=action(async()=>{await api('/api/sessions/'+session,'PATCH',{title:$('session-title').value});await selectSession(session);});
$('delete-session').onclick=action(async()=>{await api('/api/sessions/'+session,'DELETE');session=null;task=null;await loadSessions();if(!session)await newSession();});
$('consolidate').onclick=action(async()=>{const t=await api('/api/sessions/'+session+'/consolidate','POST');task=t.id;await watch(t.id);});
$('chat-form').onsubmit=action(async e=>{e.preventDefault();await submit();});
$('message').onkeydown=e=>{if(e.key==='Enter'&&!e.shiftKey&&!e.isComposing){e.preventDefault();if(!busy)$('chat-form').requestSubmit();}};
$('stop').onclick=action(async()=>{if(task)await api('/api/tasks/'+task+'/cancel','POST');$('run-status').textContent='已请求停止；正在结束当前有界调用';});
$('regenerate').onclick=action(async()=>{if(!task)throw Error('请先完成一轮咨询');const t=await api('/api/tasks/'+task+'/regenerate','POST');task=t.id;await watch(t.id);});
async function feedback(category){if(!task)throw Error('请先完成一轮咨询');await api('/api/feedback','POST',{task,rating:Number($('rating').value),category,comment:$('feedback-comment').value});notice('已记录反馈');}
$('feedback').onclick=action(()=>feedback('satisfaction'));$('report-error').onclick=action(()=>feedback('error'));
$('search-form').onsubmit=action(async e=>{e.preventDefault();await searchProducts();});
$('quote-basket').onclick=action(async()=>renderQuote(await api('/api/quote','POST',basketBody())));
$('save-basket').onclick=action(async()=>{await api('/api/lists','POST',{...basketBody(),name:$('list-name').value,...(editingList?{identifier:editingList.id,version:editingList.version}:{})});editingList=null;await loadLists();notice('已保存虚拟清单');});
$('clear-basket').onclick=()=>{basket=[];editingList=null;renderBasket();$('quote-result').replaceChildren();};
$('memory-form').onsubmit=action(async e=>{e.preventDefault();await api('/api/memories','POST',{text:$('memory-text').value,...(editingMemory?{identifier:editingMemory.id,version:editingMemory.version}:{})});editingMemory=null;$('memory-text').value='';await loadMemories();});
$('ticket-form').onsubmit=action(async e=>{e.preventDefault();await api('/api/tickets','POST',{summary:$('ticket-summary').value});$('ticket-summary').value='';await loadTickets();});
$('refresh-tickets').onclick=action(loadTickets);$('employee-refresh').onclick=action(loadEmployee);
$('candidate-form').onsubmit=action(async e=>{e.preventDefault();await api('/api/candidates','POST',{title:$('candidate-title').value,content:$('candidate-content').value,product_code:$('candidate-product').value,source_ticket:$('candidate-ticket').value||null});await loadEmployee();});
$('playbook-form').onsubmit=action(async e=>{e.preventDefault();await api('/api/playbooks'+(editingPlaybook?'/'+editingPlaybook.id:''),editingPlaybook?'PUT':'POST',{title:$('playbook-title').value,content:$('playbook-content').value,active:$('playbook-active').checked,version:editingPlaybook?.version||null});editingPlaybook=null;await loadEmployee();});
$('conflict-assist').onclick=action(async()=>{const t=await api('/api/knowledge/conflicts/assist','POST');panel('service');await selectSession(t.data.session);task=t.id;await watch(t.id);});
$('knowledge-health').onclick=action(async()=>dump('knowledge-health-result',await api('/api/knowledge/health')));
$('load-tasks').onclick=action(loadDeveloper);$('rag-search').onclick=action(async()=>dump('rag-result',await api('/api/developer/rag','POST',{query:$('rag-query').value})));
$('debug-memory').onclick=action(async()=>dump('rag-result',await api('/api/developer/memory?query='+encodeURIComponent($('rag-query').value))));
$('tool-test').onclick=action(async()=>dump('tool-result',await api('/api/developer/tools/test','POST',{name:$('tool-name').value,arguments:JSON.parse($('tool-arguments').value)})));
$('mcp-discover').onclick=action(async()=>dump('mcp-result',await api('/api/developer/mcp','POST',{operation:'discover',transport:$('mcp-transport').value})));
$('mcp-call').onclick=action(async()=>dump('mcp-result',await api('/api/developer/mcp','POST',{operation:'call',transport:$('mcp-transport').value,arguments:{options:[{name:'月度饮品方案',amount:'365.00'},{name:'备选方案',amount:'530.00'}],budget:'500'}})));
$('evaluate').onclick=action(async()=>dump('evaluation-result',await api('/api/developer/evaluations','POST')));
$('load-prompts').onclick=action(async()=>dump('prompts-result',await api('/api/developer/prompts')));
(async()=>{try{const h=await api('/health');$('environment').textContent=(h.mode==='standalone'?'Standalone · 合成示例商品与知识':'Integrated · 共享平台契约待验证')+'  /  '+(h.test_provider?'离线测试模型，不代表真实AI效果':h.provider+(h.paid_api_authorized?' · 已显式启用真实调用':' · 真实调用未授权'));$('demo-logins').hidden=!h.demo_identities;if(token)await enter();}catch(e){notice(e.message);sessionStorage.removeItem('cs-token');}})();
