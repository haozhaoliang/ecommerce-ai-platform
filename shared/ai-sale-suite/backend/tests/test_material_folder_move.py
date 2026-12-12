"""素材文件夹移动契约测试（进程内 SQLite）。

Stage 11 修复：Stage 1 起 materials 路由默认拒绝未认证请求；本测试复用真实
seed_rbac/has_permission，供给 operator 角色测试用户并仅覆盖 get_current_user
（模拟已登录），权限判定本身不放宽、不 Mock。
"""
import os
import sys
import unittest

from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from app.deps import get_current_user
from app.models.chat import Material
from app.models.database import Base, get_db
from app.models.rbac import Role, UserRole
from app.models.user import User
from app.routers.materials import router
from app.services.rbac import seed_rbac

TEST_USERNAME = "material-move-tester"


class MaterialFolderMoveTests(unittest.TestCase):
    def setUp(self):
        engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(bind=engine)
        self.SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
        self.db = self.SessionLocal()
        seed_rbac(self.db)
        user = User(username=TEST_USERNAME, hashed_password="not-used", role="user")
        self.db.add(user)
        self.db.commit()
        # operator 角色自带 materials.read/materials.write，走真实权限矩阵。
        role = self.db.query(Role).filter_by(name="operator").one()
        self.db.add(UserRole(user_id=user.id, role_id=role.id))
        self.db.commit()

        def override_get_db():
            db = self.SessionLocal()
            try:
                yield db
            finally:
                db.close()

        def build_app(authenticated=True):
            app = FastAPI()
            app.include_router(router)
            app.dependency_overrides[get_db] = override_get_db
            if authenticated:
                def override_user(db=Depends(get_db)):
                    # 仅替代“已登录”这一事实；require_permission 仍查真实 RBAC 表。
                    return db.query(User).filter_by(username=TEST_USERNAME).one()
                app.dependency_overrides[get_current_user] = override_user
            return app

        self._build_app = build_app
        self.client = TestClient(build_app())

    def tearDown(self):
        self.client.close()
        self.db.close()

    def _create_material(self, *, category="report", file_type="image/png", folder_id=None, filename="report.png"):
        material = Material(
            filename=filename,
            stored_name=f"stored-{filename}",
            file_size=1234,
            file_type=file_type,
            category=category,
            title=filename,
            description="",
            tags=[],
            uploaded_by="tester",
            download_count=0,
            folder_id=folder_id,
        )
        self.db.add(material)
        self.db.commit()
        self.db.refresh(material)
        return material

    def test_unauthenticated_move_rejected(self):
        """未登录移动素材必须 401，锁定 Stage 1 鉴权行为不被放宽。"""
        material = self._create_material(category="report")
        with TestClient(self._build_app(authenticated=False)) as anonymous:
            response = anonymous.put(f"/api/materials/{material.id}/move", json={"folder_id": None})
        self.assertEqual(response.status_code, 401)

    def test_move_report_material_to_folder_success(self):
        folder = self._create_material(category="report", file_type="folder", filename="喜报文件夹")
        material = self._create_material(category="report")

        response = self.client.put(f"/api/materials/{material.id}/move", json={"folder_id": folder.id})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["id"], material.id)
        self.assertEqual(response.json()["folder_id"], folder.id)

        self.db.expire_all()
        moved = self.db.query(Material).filter(Material.id == material.id).first()
        self.assertEqual(moved.folder_id, folder.id)

    def test_move_report_material_to_root_success(self):
        folder = self._create_material(category="report", file_type="folder", filename="喜报文件夹")
        material = self._create_material(category="report", folder_id=folder.id)

        response = self.client.put(f"/api/materials/{material.id}/move", json={"folder_id": None})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["folder_id"], None)

        self.db.expire_all()
        moved = self.db.query(Material).filter(Material.id == material.id).first()
        self.assertIsNone(moved.folder_id)

    def test_reject_move_for_non_report_material(self):
        folder = self._create_material(category="course", file_type="folder", filename="课程文件夹")
        material = self._create_material(category="course", filename="course.pdf", file_type="application/pdf")

        response = self.client.put(f"/api/materials/{material.id}/move", json={"folder_id": folder.id})

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["detail"], "仅支持移动喜报素材")

    def test_reject_move_for_folder_material(self):
        source_folder = self._create_material(category="report", file_type="folder", filename="源文件夹")
        target_folder = self._create_material(category="report", file_type="folder", filename="目标文件夹")

        response = self.client.put(f"/api/materials/{source_folder.id}/move", json={"folder_id": target_folder.id})

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["detail"], "文件夹素材不支持移动")

    def test_reject_move_to_same_folder(self):
        folder = self._create_material(category="report", file_type="folder", filename="喜报文件夹")
        material = self._create_material(category="report", folder_id=folder.id)

        response = self.client.put(f"/api/materials/{material.id}/move", json={"folder_id": folder.id})

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["detail"], "素材已在当前目录")

    def test_reject_move_to_folder_in_other_category(self):
        folder = self._create_material(category="course", file_type="folder", filename="课程文件夹")
        material = self._create_material(category="report")

        response = self.client.put(f"/api/materials/{material.id}/move", json={"folder_id": folder.id})

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["detail"], "不能移动到其他分类的文件夹")


if __name__ == "__main__":
    unittest.main()
