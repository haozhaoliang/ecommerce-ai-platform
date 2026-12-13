# 架构

采用Ports & Adapters模块化单体：FastAPI/RBAC → 应用服务/SQLite → 唯一LangGraph → Context/Provider/Registry/Executor → 本地业务、04 HTTP、MCP、统一RAG。

app.enterprise.settings控制模式/授权/预算；store负责事务、所有权、版本和副作用幂等；security验证JWT或04身份；commerce提供合成与HTTP端口；rag提供语义父子分块、FAISS/BM25Plus/RRF、Rerank与版本切换；memory负责四层记忆；tools统一Schema/权限/副作用；agent负责图、预算、检查点/审批；api提供工作台应用契约。

复用app.llm的OpenAI-compatible适配、app.budget的Deadline与app.context的有界历史组装。旧关键词路由/固定回答和Legacy入口冻结退出正式链。

同一张图：model → execute → model；request_plan改变任务阶段，Deliberative使用相同模型/工具/上下文与核验。执行逐工具持久化，审批在副作用前interrupt；resume重新绑定当前身份、拒绝跨用户、重新读取动态事实。

SQLite业务事务原子写入副作用和幂等结果；LangGraph SqliteSaver单独文件。任务锁避免同任务并发恢复。所有者由认证依赖提供，禁止客户端自报用户ID。Developer只看指标、Schema、脱敏事件，不查看其他客户私聊或完整检查点。

RAG持久化不可变版本与校验清单，先构建/验证后原子切换CURRENT；检索前过滤权限，返回前检查状态/版本。Integrated同步失败不能继续使用可能撤回的旧知识。Integrated 使用共享后端的已发布知识快照接口。同步失败时不以旧索引继续回答可信知识问题。见[公共架构与知识流](../../docs/public/ARCHITECTURE.md)。
