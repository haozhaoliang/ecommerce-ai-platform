"""先固定核心业务边界；所有数据使用临时SQLite和合成目录。"""
from decimal import Decimal
import pytest
from app.enterprise.store import Store, DomainError
from app.enterprise.commerce import SyntheticCommerce, calculate, quote


def test_amount_and_unit_price():
    assert calculate('multiply', ['89', '3'])['result'] == '267'
    assert calculate('divide', ['89', '10'])['result'] == '8.9'
    for values in [['NaN','1'], ['Infinity','2'], ['1e9999','3']]:
        with pytest.raises((ValueError, DomainError)): calculate('multiply',values)
    with pytest.raises((ValueError, DomainError)): calculate('divide',['1','0'])


def test_budget_and_current_quote():
    catalog = SyntheticCommerce()
    result = quote(catalog, [{'sku':'COFFEE-LIGHT-10','quantity':3}, {'sku':'TEA-PEACH-10','quantity':2}], '500')
    assert result['total'] == '365.00'
    assert result['within_budget'] and result['in_stock']
    assert result['lines'][0]['unit_price'] == '8.90'
    assert quote(catalog,[{'sku':'COFFEE-LIGHT-10','quantity':3}], '200')['within_budget'] is False


def test_resource_ownership_and_optimistic_version(tmp_path):
    store = Store(tmp_path/'test.db')
    item = store.create('list', 'alice', {'items': []})
    with pytest.raises(DomainError): store.get(item['id'], 'bob', 'list')
    store.update(item['id'],'alice',{'items':[1]},1)
    with pytest.raises(DomainError): store.update(item['id'],'alice',{'items':[]},1)
    store.delete(item['id'],'alice')
    with pytest.raises(DomainError): store.get(item['id'],'alice')


def test_atomic_idempotent_side_effect(tmp_path):
    store=Store(tmp_path/'test.db')
    def act(conn): return store.create('ticket','alice',{'status':'open'},conn=conn)
    a=store.once('alice','task:call','ticket',{'summary':'x'},act)
    b=store.once('alice','task:call','ticket',{'summary':'x'},act)
    assert a==b and len(store.list('ticket','alice'))==1
    with pytest.raises(DomainError): store.once('alice','task:call','ticket',{'summary':'changed'},act)
