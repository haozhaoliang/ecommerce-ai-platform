"""业务端口与确定性计算：Product/SKU分离，动态事实仅来自当前业务调用。"""
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation, localcontext, ROUND_CEILING
from urllib.parse import quote as urlquote
import httpx
from ..budget import remaining_timeout
from .store import DomainError

PRODUCTS = [
 {'product_id':'coffee-light','sku':'COFFEE-LIGHT-10','name':'晨光浅烘焙挂耳咖啡','category':'咖啡 coffee','description':'浅烘焙 light roast，花果香，挂耳 drip coffee','attributes':{'roast':'light','packs_per_box':10},'amount':'89.00','available':120},
 {'product_id':'tea-peach','sku':'TEA-PEACH-10','name':'蜜桃冷泡茶','category':'茶 tea','description':'蜜桃 peach cold brew tea，冷泡袋泡茶','attributes':{'flavor':'peach','packs_per_box':10},'amount':'49.00','available':80},
 {'product_id':'coffee-dark','sku':'COFFEE-DARK-10','name':'深烘焙挂耳咖啡','category':'咖啡 coffee','description':'深烘焙 dark roast，醇厚巧克力香','attributes':{'roast':'dark','packs_per_box':10},'amount':'79.00','available':0},
 {'product_id':'coffee-medium','sku':'COFFEE-MEDIUM-10','name':'中烘焙挂耳咖啡','category':'咖啡 coffee','description':'中烘焙 medium roast，坚果香','attributes':{'roast':'medium','packs_per_box':10},'amount':'85.00','available':60}
]

def number(value):
    try:
        if len(str(value))>40: raise ValueError()
        n=Decimal(str(value))
        if not n.is_finite() or abs(n)>Decimal('1e12') or n.as_tuple().exponent < -12: raise ValueError()
        return n
    except (InvalidOperation,ValueError): raise DomainError('invalid_decimal',422)

def calculate(operation,values):
    """限制运算与输入规模，使用Decimal；不执行模型提交的Python表达式。"""
    if not 1<=len(values)<=100: raise DomainError('invalid_operands',422)
    nums=[number(x) for x in values]
    with localcontext() as ctx:
        ctx.prec=40
        if operation=='add': result=sum(nums,Decimal(0))
        elif operation=='multiply':
            result=Decimal(1)
            for n in nums: result*=n
        elif operation=='subtract' and len(nums)>=2:
            # 多操作数减法按左结合折叠（如300-89-89-89）：确定性运算，减少模型无效拆分重试。
            result=nums[0]
            for n in nums[1:]: result-=n
        elif operation in {'divide','ratio','ceil_divide'} and len(nums)==2:
            if nums[1]==0: raise DomainError('division_by_zero',422)
            result=nums[0]/nums[1]
            if operation=='ratio': result*=100
            if operation=='ceil_divide': result=result.to_integral_value(rounding=ROUND_CEILING)
        else: raise DomainError('invalid_operation',422)
        if not result.is_finite() or abs(result)>Decimal('1e24'): raise DomainError('calculation_limit',422)
        return {'operation':operation,'operands':list(map(str,nums)),'result':format(result.normalize(),'f'),'source':'decimal'}

class SyntheticCommerce:
    """明确标注的合成测试目录；每次查询生成新观测时间，不模拟真实企业接通。"""
    def search(self,query,limit=10):
        # 商品检索采用与查询相同的双字/词分词，非Agent业务路由。
        from .rag import tokenize
        terms=set(tokenize(query)); ranked=[]
        for p in PRODUCTS:
            score=len(terms & set(tokenize(p['name']+' '+p['category']+' '+p['description'])))
            if score: ranked.append((score,p))
        return {'items':[self.product(p['sku']) for _,p in sorted(ranked,key=lambda x:-x[0])[:limit]],'source':'synthetic','synthetic':True}
    def product(self,sku):
        row=next((p for p in PRODUCTS if p['sku']==sku),None)
        if row is None: raise DomainError('sku_not_found',404)
        return {k:v for k,v in row.items() if k not in {'amount','available'}} | {'source':'synthetic','synthetic':True}
    def facts(self,sku):
        product=self.product(sku); row=next(p for p in PRODUCTS if p['sku']==sku)
        return {**product,'amount':row['amount'],'available':row['available'],'currency':'CNY','observed_at':datetime.now(timezone.utc).isoformat()}

class IntegratedCommerce:
    """只调用04业务API，鉴权/网络/缺少契约均显式失败，不读取共享数据库。"""
    def __init__(self,settings,token): self.settings,self.token=settings,token
    def request(self,path,params=None,method='GET',body=None):
        try:
            r=httpx.request(method,self.settings.business_url.rstrip('/')+path,params=params,json=body,headers={'Authorization':'Bearer '+self.token},timeout=remaining_timeout(3))
            if r.status_code==404: raise DomainError('shared_contract_unavailable',503)
            if r.status_code in {401,403}: raise DomainError('shared_permission_denied',403)
            r.raise_for_status(); return r.json()
        except (httpx.HTTPError,ValueError) as e:
            if isinstance(e,DomainError): raise
            raise DomainError('shared_api_unavailable',503) from None
    def search(self,query,limit=10):
        result=self.request('/api/catalog/products/search',{'query':query,'limit':limit})
        if not isinstance(result.get('items'),list): raise DomainError('shared_contract_invalid',503)
        return result|{'source':'04-api','synthetic':False}
    def product(self,sku):
        row=self.request('/api/catalog/skus/'+urlquote(sku,safe=''))
        return {'sku':row['sku_code'],'product_id':row['product']['id'],'name':row['name'],'attributes':row['attributes'],'description':row['product']['description'],'source':'04-api','synthetic':False}
    def facts(self,sku):
        """独立保留有效售价；旧库存只返回未知状态，不进入事实数值。"""
        def fresh_stamp(raw):
            try:
                dt=datetime.fromisoformat(raw); dt=dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
                age=(datetime.now(timezone.utc)-dt).total_seconds()
                if not -5<=age<=self.settings.live_ttl: raise ValueError()
                return dt
            except (ValueError,TypeError): raise DomainError('stale_business_evidence',503)

        prefix='/api/catalog/skus/'+urlquote(sku,safe=''); product=self.product(sku)
        price=self.request(prefix+'/effective-price')
        price_stamp=fresh_stamp(price.get('observed_at'))
        if number(price['amount'])<0: raise DomainError('invalid_business_fact',503)
        facts={**product,'amount':price['amount'],'currency':price['currency'],'observed_at':price_stamp.isoformat()}

        inv=self.request(prefix+'/availability')
        locations=inv.get('locations',[])
        if not locations: raise DomainError('inventory_evidence_missing',503)
        if not isinstance(inv.get('available'),int) or inv['available']<0: raise DomainError('invalid_business_fact',503)
        try:
            stock_stamp=min(fresh_stamp(location.get('observed_at')) for location in locations)
        except DomainError as error:
            return {**facts,'available':None,'inventory_error':error.code}
        return {**facts,'available':inv['available'],'observed_at':min(price_stamp,stock_stamp).isoformat()}

def purchasable_facts(catalog,sku):
    """报价和采购规划需要有效库存，售价部分证据不能用于承诺可售。"""
    fact=catalog.facts(sku)
    if fact.get('inventory_error'):
        raise DomainError(fact['inventory_error'],503)
    return fact

def quote(catalog,items,budget=None):
    """每次重新获取当前价格/库存；清单不保存历史价格作为下一次购买依据。"""
    if not 1<=len(items)<=30: raise DomainError('invalid_items',422)
    merged={}
    for item in items:
        q=item['quantity']
        if isinstance(q,bool) or not isinstance(q,int) or not 1<=q<=10000: raise DomainError('invalid_quantity',422)
        merged[item['sku']]=merged.get(item['sku'],0)+q
    lines=[]; total=Decimal(0); currencies=set()
    for sku,quantity in merged.items():
        fact=purchasable_facts(catalog,sku); price=number(fact['amount']); subtotal=price*quantity
        packs=fact.get('attributes',{}).get('packs_per_box')
        line={**fact,'quantity':quantity,'subtotal':format(subtotal,'.2f'),'in_stock':quantity<=fact['available']}
        if packs is not None and number(packs)>0: line['unit_price']=format(price/number(packs),'.2f')
        lines.append(line); total+=subtotal; currencies.add(fact['currency'])
    if len(currencies)!=1: raise DomainError('mixed_currency',422)
    if budget is not None and number(budget)<0: raise DomainError('invalid_budget',422)
    return {'lines':lines,'total':format(total,'.2f'),'currency':currencies.pop(),'budget':budget,'within_budget':budget is None or total<=number(budget),'remaining':None if budget is None else format(number(budget)-total,'.2f'),'in_stock':all(x['in_stock'] for x in lines),'transaction':False}
