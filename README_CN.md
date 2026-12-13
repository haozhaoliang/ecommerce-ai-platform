# 电商 AI 智能运营平台

![电商 AI 智能运营平台](docs/design/assets/platform.svg)

[English](README.md) · [打开在线作品集](https://haozhaoliang.github.io/ecommerce-ai-platform/zh/) · [关于开发者](https://haozhaoliang.github.io/ecommerce-ai-platform/zh/about/) · [最新发布](https://github.com/haozhaoliang/ecommerce-ai-platform/releases/latest)

由八个模块组成的电商 AI 工程作品集。运营文案和直播切片经素材审核和知识发布，供客服引用。客服通过业务 API 查询实时售价和库存，销售考核可依据已发布知识生成草稿并保留人工复核。

## 总体架构

![八项目业务总图](docs/portfolio/artwork/platform-zh.svg)

统一门户和共享身份连接模块入口。素材交付与知识发布分别审核。07 提供 MCP 工具与模型网关，08 负责离线数据工程与评估。

[详细架构与源码图册](docs/public/ARCHITECTURE.md) · [图表清单](docs/public/DIAGRAM_REVIEW.md)

## 八个项目

| ID | 项目 | 主要职责 | 作品集 |
| --- | --- | --- | --- |
| 01 | [可信商品客服 Agent](docs/projects/01-grounded-commerce-support/README_CN.md) | 有出处的商品知识与实时事实 | [Pages](https://haozhaoliang.github.io/ecommerce-ai-platform/zh/01-grounded-commerce-support/) |
| 02 | [人机协同内容运营](docs/projects/02-content-operations-agent/README_CN.md) | 人工审稿与可恢复生成 | [Pages](https://haozhaoliang.github.io/ecommerce-ai-platform/zh/02-content-operations-agent/) |
| 03 | [直播视频分析与切片](docs/projects/03-livestream-clipping/README_CN.md) | 时间戳切片计划与浏览器导出 | [Pages](https://haozhaoliang.github.io/ecommerce-ai-platform/zh/03-livestream-clipping/) |
| 04 | [商品知识治理](docs/projects/04-knowledge-governance/README_CN.md) | 商品知识审核、发布与撤回 | [Pages](https://haozhaoliang.github.io/ecommerce-ai-platform/zh/04-knowledge-governance/) |
| 05 | [数字素材管理与交付](docs/projects/05-sku-asset-delivery/README_CN.md) | SKU 回执与幂等入库 | [Pages](https://haozhaoliang.github.io/ecommerce-ai-platform/zh/05-sku-asset-delivery/) |
| 06 | [AI 销售培训与考核](docs/projects/06-sales-assessment/README_CN.md) | 带来源出题与权限隔离 | [Pages](https://haozhaoliang.github.io/ecommerce-ai-platform/zh/06-sales-assessment/) |
| 07 | [MCP 工具与模型网关](docs/projects/07-mcp-tool-gateway/README_CN.md) | 项目级工具、检索与记忆 | [Pages](https://haozhaoliang.github.io/ecommerce-ai-platform/zh/07-mcp-tool-gateway/) |
| 08 | [SFT 数据与离线评估](docs/projects/08-sft-data-and-evaluation/README_CN.md) | 已审数据导出与完整性核验 | [Pages](https://haozhaoliang.github.io/ecommerce-ai-platform/zh/08-sft-data-and-evaluation/) |

## 工程证据

- 隔离浏览器链路覆盖 03 素材交付、05 审核、04 发布、01 引用与 06 考生权限。
- 检索实验覆盖 120 条合成查询和八种配置。数据夹具记录清单验证、篡改拒绝与离线预测指标。
- 托管 CI 执行锁定依赖下的离线契约测试、五个前端构建和核心 Compose 检查。历史本地运行与真实 Provider 验收单独记录。

[操作与真实截图](docs/screenshots/README.md) · [合成检索结果](docs/evaluation/RETRIEVAL.md) · [验收范围](docs/public/VERIFICATION.md) · [CI](https://github.com/haozhaoliang/ecommerce-ai-platform/actions/workflows/verification.yml)

## 首次体验

1. **在线浏览。** 打开公开作品集查看图表、已捕获的运行结果及配置说明。Pages 提供静态展示。
2. **运行五模块离线演示。** 克隆后按安装指南准备锁定依赖，运行下方检查和启动命令。演示使用独立数据库、临时账号和合成素材。使用 Ctrl+C 关闭。
3. **配置八模块开发环境。** 逐项按模块说明配置，按需启动共享服务。只有需要测试的 Provider 才单独配置。

```bash
git clone https://github.com/haozhaoliang/ecommerce-ai-platform.git
cd ecommerce-ai-platform
bash scripts/interview_demo.sh --check
bash scripts/interview_demo.sh
```

[安装、验证、关闭与排障](docs/deployment/LOCAL_DEVELOPMENT.md) · [运行手册](docs/operations/RUNBOOK.md)

## 许可证与来源

仓库中适用的原创和授权部分遵循 MIT。已记录的上游组件保留各自许可与署名。

[MIT](LICENSE) · [源码来源清单](docs/SOURCE_MANIFEST.md) · [工程贡献](docs/portfolio/CONTRIBUTIONS.md)
