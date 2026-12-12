"""通过正式HTTP应用调用唯一Agent核心；CLI不维护Legacy或独立会话实现。"""
import argparse,getpass,httpx
p=argparse.ArgumentParser();p.add_argument('--url',default='http://127.0.0.1:8000');p.add_argument('--username',required=True);args=p.parse_args()
with httpx.Client(base_url=args.url,timeout=90) as client:
    r=client.post('/api/auth/login',json={'username':args.username,'password':getpass.getpass('密码：')});r.raise_for_status()
    client.headers['Authorization']='Bearer '+r.json()['access_token']
    session=client.post('/api/sessions',json={'title':'CLI会话'}).json()['id']
    while True:
        message=input('你> ').strip()
        if message in {'exit','quit'}: break
        if not message: continue
        r=client.post('/api/tasks',json={'session':session,'message':message});r.raise_for_status();task=r.json()['id']
        import json
        with client.stream('GET','/api/tasks/'+task+'/events') as stream:
            for line in stream.iter_lines():
                if not line.startswith('data: '): continue
                event=json.loads(line[6:])
                if event['type']=='result':
                    data=event['task']['data']; print('助手>',data.get('reply') or data.get('approval') or data['status'])
                    if data['status']=='awaiting_approval':
                        approve=input('保存长期记忆？[yes/no] ')
                        client.post('/api/tasks/'+task+'/resume',json={'approved':approve=='yes'}).raise_for_status()
