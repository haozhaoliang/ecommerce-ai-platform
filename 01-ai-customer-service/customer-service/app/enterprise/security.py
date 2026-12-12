"""JWT与RBAC：本地测试身份和共享身份严格分离；身份不来自模型或工具入参。"""
from dataclasses import dataclass,field
from datetime import datetime,timezone,timedelta
import hashlib,hmac,os,secrets
import jwt
import httpx
from .store import DomainError

PERMISSIONS={
 'customer':{'chat','catalog.read','knowledge.public','memory.own','list.own','ticket.own'},
 'employee':{'chat','catalog.read','knowledge.public','knowledge.internal','memory.own','list.own','ticket.own','ticket.manage','knowledge.candidate','playbook.manage','metrics.read'},
 'developer':{'chat','catalog.read','knowledge.public','memory.own','list.own','ticket.own','developer'}
}
@dataclass(frozen=True)
class Principal:
    id:str
    role:str
    permissions:frozenset=field(default_factory=frozenset)
    token:str=field(default='',repr=False)
    def require(self,permission):
        if permission not in self.permissions: raise DomainError('forbidden',403)

def hash_password(password,salt=None):
    salt=salt or secrets.token_hex(16)
    return salt+':'+hashlib.scrypt(password.encode(),salt=salt.encode(),n=16384,r=8,p=1).hex()

class Security:
    def __init__(self,settings,store):
        self.settings,self.store=settings,store
        path=settings.runtime/'jwt.key'
        if settings.mode=='standalone':
            try:
                fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
                with os.fdopen(fd,'w') as f: f.write(secrets.token_hex(32))
            except FileExistsError: pass
            self.key=path.read_text().strip()
            if len(self.key)<32: raise ValueError('JWT signing key too short')
        if settings.demo:
            for role in PERMISSIONS: self.add_user('demo-'+role,'local-demo-only-2026',role,exists_ok=True)
    def add_user(self,username,password,role,exists_ok=False):
        if role not in PERMISSIONS or len(password)<12 or not 1<=len(username)<=60: raise DomainError('invalid_identity',422)
        with self.store.connect() as c:
            if exists_ok and c.execute('SELECT 1 FROM users WHERE username=?',(username,)).fetchone(): return
            c.execute('INSERT INTO users VALUES(?,?,?)',(username,hash_password(password),role))
    def login(self,username,password):
        if self.settings.mode=='integrated':
            try:
                r=httpx.post(self.settings.business_url+'/api/auth/login',json={'username':username,'password':password},timeout=3); r.raise_for_status()
                token=r.json()['access_token']; self.authenticate(token); return token
            except httpx.HTTPError: raise DomainError('login_failed',401) from None
        with self.store.connect() as c: row=c.execute('SELECT * FROM users WHERE username=?',(username,)).fetchone()
        if not row or not hmac.compare_digest(row['password'],hash_password(password,row['password'].split(':')[0])): raise DomainError('login_failed',401)
        return jwt.encode({'sub':username,'iss':'cs-standalone','aud':'cs-workspace','exp':datetime.now(timezone.utc)+timedelta(hours=8)},self.key,algorithm='HS256')
    def authenticate(self,token):
        if self.settings.mode=='integrated':
            try:
                r=httpx.get(self.settings.business_url+'/api/auth/me',headers={'Authorization':'Bearer '+token},timeout=3); r.raise_for_status(); data=r.json()
            except (httpx.HTTPError,ValueError): raise DomainError('shared_identity_unavailable',401) from None
            # 现有/me不具备完整权限契约；禁止猜测或从客户端角色推导共享权限。
            if 'permissions' not in data or 'systems' not in data or 'customer_service' not in data['systems']: raise DomainError('shared_identity_contract_missing',503)
            role=data.get('customer_service_role')
            if role not in PERMISSIONS: raise DomainError('shared_role_missing',403)
            return Principal(str(data['id']),role,frozenset(data['permissions'])&PERMISSIONS[role],token)
        try: data=jwt.decode(token,self.key,algorithms=['HS256'],audience='cs-workspace',issuer='cs-standalone',options={'require':['sub','exp','aud','iss']})
        except jwt.PyJWTError: raise DomainError('unauthorized',401) from None
        with self.store.connect() as c: row=c.execute('SELECT * FROM users WHERE username=?',(data['sub'],)).fetchone()
        if not row: raise DomainError('unauthorized',401)
        return Principal(row['username'],row['role'],frozenset(PERMISSIONS[row['role']]),token)
