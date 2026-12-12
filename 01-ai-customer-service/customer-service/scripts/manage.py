"""本地身份管理CLI：密码交互输入，避免出现在命令行或日志中。"""
import argparse,getpass,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from app.enterprise.application import Application
parser=argparse.ArgumentParser(); parser.add_argument('username'); parser.add_argument('--role',choices=['customer','employee','developer'],default='customer')
args=parser.parse_args(); app=Application()
if app.settings.mode!='standalone': raise SystemExit('Integrated身份由共享平台管理')
password=getpass.getpass('新账号密码（至少12位）：'); app.security.add_user(args.username,password,args.role); print('本地账号已创建')
