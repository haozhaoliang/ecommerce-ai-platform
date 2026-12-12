"""Stage 12C 定向测试：电商知识向量按 model ID + 维度隔离（真实 PostgreSQL）。

业务职责：验证切换 Embedding 模型后旧模型向量不会混入检索结果
（commerce_flow.search_knowledge 的 real_embedding_model/dim 过滤），
即 12A 遗留项「换模型需重嵌入」的机制确实生效。
调用链：临时隔离库建表 → 合成 KnowledgeArticle 行 → 直接调用 search_knowledge
（embed_text/rerank 以合成替身注入，0 网络调用）→ 断言仅当前模型行可见。
异常边界：无 PostgreSQL 凭据/权限时 SkipTest，不污染任何业务库；
测试结束 DROP 自建临时库（仅删除本测试创建的库）。
"""
import os
import sys
import unittest
from pathlib import Path
from unittest import mock
from urllib.parse import urlparse, urlunparse

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

ROOT = Path(__file__).resolve().parents[4]
LOCAL_ID = "local-hash-ngram-1024-v1"


def _database_url() -> str:
    """按 scripts/start_shared_backend.sh 的口径构造连接串，不打印任何值。

    优先使用显式 DATABASE_URL；否则从 .runtime/runtime.env 的
    ECOMMERCE_DB_* 变量拼装（该文件并不含 DATABASE_URL 行）。
    """
    if os.environ.get("DATABASE_URL"):
        return os.environ["DATABASE_URL"]
    env_file = ROOT / ".runtime" / "runtime.env"
    if not env_file.exists():
        return ""
    values = {}
    for line in env_file.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        values[key.strip()] = val.strip().strip('"').strip("'")
    if values.get("DATABASE_URL"):
        return values["DATABASE_URL"]
    required = ("ECOMMERCE_DB_USER", "ECOMMERCE_DB_PASSWORD",
                "ECOMMERCE_DB_HOST", "ECOMMERCE_DB_PORT", "ECOMMERCE_DB_NAME")
    if not all(values.get(k) for k in required):
        return ""
    from urllib.parse import quote_plus
    return ("postgresql://{user}:{pwd}@{host}:{port}/{name}".format(
        user=quote_plus(values["ECOMMERCE_DB_USER"]),
        pwd=quote_plus(values["ECOMMERCE_DB_PASSWORD"]),
        host=values["ECOMMERCE_DB_HOST"],
        port=values["ECOMMERCE_DB_PORT"],
        name=values["ECOMMERCE_DB_NAME"],
    ))


def _with_dbname(url: str, dbname: str) -> str:
    parts = urlparse(url)
    return urlunparse(parts._replace(path="/" + dbname))


class EmbeddingIsolationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        url = _database_url()
        if not url:
            raise unittest.SkipTest("缺少 .runtime/runtime.env DATABASE_URL，跳过真实 PG 隔离测试")
        import psycopg2
        from sqlalchemy import create_engine
        from sqlalchemy.orm import sessionmaker
        # 导入全部模型模块，确保跨表外键（如 knowledge_articles→products）可解析。
        import app.models.catalog  # noqa: F401
        import app.models.commerce_flow  # noqa: F401
        import app.models.rbac  # noqa: F401
        import app.models.user  # noqa: F401
        import app.models.student  # noqa: F401
        from app.models.chat import Base, KnowledgeArticle

        cls._psycopg2 = psycopg2
        cls.temp_db = f"test_12c_iso_{os.getpid()}"
        # 建库/删库管理连接：优先项目自有实例的本地 trust socket（超级用户为当前
        # OS 用户，见 Stage 4 记录），否则回落 TCP + runtime.env 业务凭据。
        socket_dir = ROOT / ".runtime" / "postgres-socket"
        admin_candidates = []
        if socket_dir.exists():
            import getpass
            admin_candidates.append(dict(host=str(socket_dir), user=getpass.getuser(),
                                         dbname="postgres", connect_timeout=5))
        admin_candidates.append(_with_dbname(url, "postgres"))
        conn = None
        for candidate in admin_candidates:
            try:
                if isinstance(candidate, dict):
                    conn = psycopg2.connect(**candidate)
                else:
                    conn = psycopg2.connect(candidate)
                cls._admin_conn_args = candidate
                break
            except Exception:
                continue
        if conn is None:
            raise unittest.SkipTest("PostgreSQL 不可用（socket 与 TCP 均连接失败），跳过")
        conn.autocommit = True
        owner = urlparse(url).username or ""
        try:
            with conn.cursor() as cur:
                if owner:
                    cur.execute(f'CREATE DATABASE "{cls.temp_db}" OWNER "{owner}"')
                else:
                    cur.execute(f'CREATE DATABASE "{cls.temp_db}"')
        except Exception as exc:
            conn.close()
            del cls.temp_db
            raise unittest.SkipTest(f"无建库权限，跳过：{type(exc).__name__}")
        conn.close()
        # pgvector 非 trusted 扩展，需管理连接（超级用户）在临时库内安装；
        # 业务角色仅负责后续读写，保持最小权限不变。
        try:
            if isinstance(cls._admin_conn_args, dict):
                admin_args = dict(cls._admin_conn_args, dbname=cls.temp_db)
                ext_conn = psycopg2.connect(**admin_args)
            else:
                ext_conn = psycopg2.connect(_with_dbname(cls._admin_conn_args, cls.temp_db))
            ext_conn.autocommit = True
            with ext_conn.cursor() as cur:
                cur.execute("CREATE EXTENSION IF NOT EXISTS vector")
            ext_conn.close()
        except Exception as exc:
            cleanup = psycopg2.connect(**cls._admin_conn_args) if isinstance(cls._admin_conn_args, dict) \
                else psycopg2.connect(cls._admin_conn_args)
            cleanup.autocommit = True
            with cleanup.cursor() as cur:
                cur.execute(f'DROP DATABASE IF EXISTS "{cls.temp_db}"')
            cleanup.close()
            del cls.temp_db
            raise unittest.SkipTest(f"vector 扩展不可用，跳过：{type(exc).__name__}")
        cls.engine = create_engine(_with_dbname(url, cls.temp_db))
        Base.metadata.create_all(bind=cls.engine)
        cls.SessionLocal = sessionmaker(bind=cls.engine)
        cls.KnowledgeArticle = KnowledgeArticle

    @classmethod
    def tearDownClass(cls):
        if hasattr(cls, "engine"):
            cls.engine.dispose()
        if hasattr(cls, "temp_db"):
            if isinstance(cls._admin_conn_args, dict):
                conn = cls._psycopg2.connect(**cls._admin_conn_args)
            else:
                conn = cls._psycopg2.connect(cls._admin_conn_args)
            conn.autocommit = True
            with conn.cursor() as cur:
                cur.execute(f'DROP DATABASE IF EXISTS "{cls.temp_db}"')
            conn.close()

    def setUp(self):
        self.db = self.SessionLocal()
        KA = self.KnowledgeArticle
        vec = [0.1] * 1024
        self.rows = {
            "current": KA(scene="当前模型已发布", recommended_response="容量五百毫升", status="published",
                          is_verified=True, real_embedding=vec, real_embedding_model="text-embedding-v3",
                          real_embedding_dim=1024),
            "old_model": KA(scene="旧模型已发布", recommended_response="旧模型内容", status="published",
                            is_verified=True, real_embedding=vec, real_embedding_model="text-embedding-v2",
                            real_embedding_dim=1024),
            # pgvector 列物理维度固定 1024；检索隔离依据登记的 real_embedding_dim
            # 元数据过滤，故用「登记维度 768」模拟旧维度遗留行。
            "wrong_dim": KA(scene="维度不符已发布", recommended_response="维度不符内容", status="published",
                            is_verified=True, real_embedding=vec, real_embedding_model="text-embedding-v3",
                            real_embedding_dim=768),
            "draft": KA(scene="当前模型草稿", recommended_response="草稿内容", status="draft",
                        is_verified=True, real_embedding=vec, real_embedding_model="text-embedding-v3",
                        real_embedding_dim=1024),
            "unverified": KA(scene="当前模型未验证", recommended_response="未验证内容", status="published",
                             is_verified=False, real_embedding=vec, real_embedding_model="text-embedding-v3",
                             real_embedding_dim=1024),
            "local": KA(scene="本地基线已发布", recommended_response="本地基线内容", status="published",
                        is_verified=True, embedding=[0.2] * 1024, embedding_model=LOCAL_ID,
                        embedding_dim=1024),
        }
        self.db.add_all(self.rows.values())
        self.db.commit()

    def tearDown(self):
        # 同一临时库跨用例复用，逐用例清空合成行，避免相互污染。
        self.db.rollback()
        self.db.query(self.KnowledgeArticle).delete()
        self.db.commit()
        self.db.close()

    def _search(self, vector, model_id):
        from app.routers import commerce_flow
        with mock.patch.object(commerce_flow, "embed_text", return_value=(vector, model_id)), \
             mock.patch.object(commerce_flow, "rerank",
                               side_effect=lambda q, docs, model=None: [
                                   {"index": i, "relevance_score": 0.9} for i in range(len(docs))]):
            return commerce_flow.search_knowledge(query="保温杯容量", sku_code=None, limit=5, db=self.db, _=None)

    def test_real_vectors_isolated_by_model_and_dim(self):
        result = self._search([0.1] * 1024, "text-embedding-v3")
        titles = [item["title"] for item in result["items"]]
        self.assertEqual(titles, ["当前模型已发布"])
        self.assertEqual(result["embedding_model"], "text-embedding-v3")

    def test_local_baseline_isolated_from_real(self):
        result = self._search([0.2] * 1024, LOCAL_ID)
        titles = [item["title"] for item in result["items"]]
        self.assertEqual(titles, ["本地基线已发布"])


if __name__ == "__main__":
    unittest.main()
