"""唯一正式Web入口：三个工作台共享企业客服Agent；Legacy不再提供路由。"""
from .enterprise.api import create_app
app=create_app()
