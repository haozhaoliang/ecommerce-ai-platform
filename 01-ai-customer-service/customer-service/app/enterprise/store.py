"""SQLite应用存储：所有权、乐观版本和幂等副作用共享同一个事务边界。"""
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import json
import sqlite3
import uuid


def now(): return datetime.now(timezone.utc).isoformat()
def encode(value): return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':'))

class DomainError(ValueError):
    """只携带可安全公开的业务错误码，不泄露底层异常或凭据。

    detail为可选的可执行纠正细节（如失败声明的kind/subject/value），
    由error_payload拼入工具错误反馈，帮助模型一次纠正而非原样重试。
    """
    def __init__(self, code, status=409, detail=None):
        self.code, self.status, self.detail = code, status, detail
        super().__init__(code)

class Store:
    """每次事务使用独立连接；不复用旧data.db或直接访问共享数据库。"""
    def __init__(self,path):
        self.path=str(path)
        with self.connect() as c:
            c.executescript('''
            PRAGMA journal_mode=WAL;
            CREATE TABLE IF NOT EXISTS resources(id TEXT PRIMARY KEY,kind TEXT NOT NULL,owner TEXT NOT NULL,body TEXT NOT NULL,version INTEGER NOT NULL DEFAULT 1,created TEXT NOT NULL,updated TEXT NOT NULL);
            CREATE INDEX IF NOT EXISTS resource_scope ON resources(kind,owner,created);
            CREATE TABLE IF NOT EXISTS effects(owner TEXT,key TEXT, fingerprint TEXT NOT NULL,result TEXT NOT NULL,PRIMARY KEY(owner,key));
            CREATE TABLE IF NOT EXISTS users(username TEXT PRIMARY KEY, password TEXT NOT NULL,role TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS messages(id INTEGER PRIMARY KEY AUTOINCREMENT,session TEXT NOT NULL,owner TEXT NOT NULL,role TEXT NOT NULL,content TEXT NOT NULL,task TEXT,created TEXT NOT NULL, UNIQUE(task,role));
            CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY AUTOINCREMENT,task TEXT NOT NULL,owner TEXT NOT NULL,body TEXT NOT NULL,created TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS leases(task TEXT PRIMARY KEY,expires REAL NOT NULL);
            ''')
    @contextmanager
    def connect(self):
        c=sqlite3.connect(self.path,timeout=10); c.row_factory=sqlite3.Row
        c.execute('PRAGMA busy_timeout=10000')
        try:
            yield c; c.commit()
        except BaseException:
            c.rollback(); raise
        finally: c.close()
    @staticmethod
    def unpack(row):
        if row is None: raise DomainError('not_found',404)
        d=dict(row); d['data']=json.loads(d.pop('body')); return d
    def create(self,kind,owner,body,*,conn=None,identifier=None):
        if conn is None:
            with self.connect() as c: return self.create(kind,owner,body,conn=c,identifier=identifier)
        identifier=identifier or uuid.uuid4().hex; stamp=now()
        conn.execute('INSERT INTO resources VALUES(?,?,?,?,1,?,?)',(identifier,kind,owner,encode(body),stamp,stamp))
        return self.unpack(conn.execute('SELECT * FROM resources WHERE id=?',(identifier,)).fetchone())
    def get(self,identifier,owner,kind=None,*,staff=False,conn=None):
        if conn is None:
            with self.connect() as c: return self.get(identifier,owner,kind,staff=staff,conn=c)
        row=conn.execute('SELECT * FROM resources WHERE id=?',(identifier,)).fetchone()
        if row is None or (not staff and row['owner']!=owner) or (kind and row['kind']!=kind): raise DomainError('not_found',404)
        return self.unpack(row)
    def list(self,kind,owner,*,staff=False,limit=200):
        with self.connect() as c:
            rows=c.execute('SELECT * FROM resources WHERE kind=? AND (? OR owner=?) ORDER BY created DESC LIMIT ?', (kind,int(staff),owner,limit)).fetchall()
            return [self.unpack(r) for r in rows]
    def update(self,identifier,owner,body,version,*,staff=False,conn=None):
        if conn is None:
            with self.connect() as c: return self.update(identifier,owner,body,version,staff=staff,conn=c)
        self.get(identifier,owner,staff=staff,conn=conn)
        cur=conn.execute('UPDATE resources SET body=?,version=version+1,updated=? WHERE id=? AND version=?',(encode(body),now(),identifier,version))
        if cur.rowcount!=1: raise DomainError('version_conflict')
        return self.get(identifier,owner,staff=staff,conn=conn)
    def delete(self,identifier,owner):
        with self.connect() as c:
            self.get(identifier,owner,conn=c)
            c.execute('DELETE FROM resources WHERE id=?',(identifier,))
    def once(self,owner,key,tool,args,operation,chain=()):
        """副作用和返回值在同一SQLite事务提交，崩溃恢复不会重复本地业务操作。

        chain为重新生成任务的前序任务ID链：同指纹副作用已在前序任务提交时，
        回放原结果并登记新key，不重复执行业务操作；不依赖Prompt约束。
        """
        fingerprint=hashlib.sha256(encode([tool,args]).encode()).hexdigest()
        with self.connect() as c:
            c.execute('BEGIN IMMEDIATE')
            row=c.execute('SELECT * FROM effects WHERE owner=? AND key=?',(owner,key)).fetchone()
            if row:
                if row['fingerprint']!=fingerprint: raise DomainError('idempotency_conflict')
                return json.loads(row['result'])
            for ancestor in chain:
                prefix=ancestor+':'
                prior=c.execute('SELECT * FROM effects WHERE owner=? AND fingerprint=? AND substr(key,1,length(?))=?',(owner,fingerprint,prefix,prefix)).fetchone()
                if prior:
                    value={**json.loads(prior['result']),'replayed':True,'replayed_from':prior['key']}
                    c.execute('INSERT INTO effects VALUES(?,?,?,?)',(owner,key,fingerprint,encode(value)))
                    return value
            value=operation(c)
            c.execute('INSERT INTO effects VALUES(?,?,?,?)',(owner,key,fingerprint,encode(value)))
            return value
    def message(self,session,owner,role,content,task=None):
        self.get(session,owner,'session')
        with self.connect() as c:
            c.execute('INSERT OR IGNORE INTO messages(session,owner,role,content,task,created) VALUES(?,?,?,?,?,?)',(session,owner,role,content,task,now()))
    def history(self,session,owner,limit=100):
        self.get(session,owner,'session')
        with self.connect() as c:
            rows=c.execute('SELECT * FROM messages WHERE session=? AND owner=? ORDER BY id DESC LIMIT ?',(session,owner,limit)).fetchall()
            return list(reversed([dict(r) for r in rows]))
    def session_evidence(self,session,owner,*,exclude_task,max_tasks=2,max_entries=12):
        """同会话同owner已完成前序任务的Evidence，供跨轮合法引用。

        只取status=completed且complete=True的任务；保留原始id/tool/observed_at/data，
        附source_task/source_session/source_owner追溯字段。按创建时间倒序最多取
        max_tasks个任务、max_entries条证据；历史聊天文本不在此列，不构成证据。
        """
        self.get(session,owner,'session')
        if max_tasks<=0 or max_entries<=0: return []
        with self.connect() as c:
            rows=c.execute("SELECT * FROM resources WHERE kind='task' AND owner=? ORDER BY created DESC LIMIT 200",(owner,)).fetchall()
        entries={}; conflicts=set(); tasks=0
        for row in rows:
            if row['id']==exclude_task: continue
            data=json.loads(row['body'])
            if data.get('session')!=session or data.get('status')!='completed' or not data.get('complete'): continue
            evidence=data.get('evidence') or []
            if not evidence: continue
            tasks+=1
            for e in evidence:
                eid=e.get('id')
                if not eid: continue
                # F6：原始来源以证据自带source_*为准，连续继承A→B→C不被中间任务覆盖；
                # 最近复用任务用独立reused_by_task字段记录。
                src_task=e.get('source_task') or row['id']
                src_session=e.get('source_session') or session
                src_owner=e.get('source_owner') or owner
                if src_session!=session or src_owner!=owner: conflicts.add(eid); continue
                sig=(e.get('tool'),e.get('observed_at'),encode(e.get('data')),src_task)
                if eid in entries:
                    prev=entries[eid]
                    prev_sig=(prev.get('tool'),prev.get('observed_at'),encode(prev.get('data')),prev.get('source_task'))
                    # F7：同ID内容/来源不一致→双方弃用，不静默择一。
                    if prev_sig!=sig: conflicts.add(eid)
                    continue
                entry={**e,'source_task':src_task,'source_session':src_session,'source_owner':src_owner}
                if row['id']!=src_task: entry['reused_by_task']=row['id']
                entries[eid]=entry
            if tasks>=max_tasks: break
        # 去重与冲突剔除在截断前完成，保证max_entries限额内不重复计数。
        return [e for eid,e in entries.items() if eid not in conflicts][:max_entries]

    def event(self,task,owner,event):
        with self.connect() as c: c.execute('INSERT INTO events(task,owner,body,created) VALUES(?,?,?,?)',(task,owner,encode(event),now()))
    def events(self,task,owner,after=0):
        self.get(task,owner,'task')
        with self.connect() as c:
            return [{'id':r['id'],**json.loads(r['body'])} for r in c.execute('SELECT id,body FROM events WHERE task=? AND owner=? AND id>? ORDER BY id',(task,owner,after))]
    @contextmanager
    def lease(self,task,seconds=90):
        """进程间任务互斥；租约过期允许崩溃后恢复。"""
        import time
        with self.connect() as c:
            c.execute('BEGIN IMMEDIATE'); c.execute('DELETE FROM leases WHERE expires<?',(time.time(),))
            try: c.execute('INSERT INTO leases VALUES(?,?)',(task,time.time()+seconds))
            except sqlite3.IntegrityError: raise DomainError('task_busy')
        try: yield
        finally:
            with self.connect() as c: c.execute('DELETE FROM leases WHERE task=?',(task,))
