# v0.1.0 — First public portfolio release

This snapshot packages eight e-commerce AI modules, the shared catalog and role-based workflows, and a local guided demonstration built around synthetic data.

- The 02 and 03 delivery paths link generated content and exported clips to a SKU. Asset review in 05 and knowledge publication in 04 make approved knowledge available to customer service in 01.
- Sales assessment supports draft review, question/source preview for authorized reviewers, and separation from the candidate view.
- The first-run script starts 01, 03, 04, 05 and 06 with temporary credentials and isolated local stores. The bilingual README includes architecture, workflow diagrams, screenshots and the [dependency setup](https://github.com/haozhaoliang/ecommerce-ai-platform/blob/v0.1.0/README.md#quickstart).
- The [source manifest](https://github.com/haozhaoliang/ecommerce-ai-platform/blob/v0.1.0/docs/SOURCE_MANIFEST.md) records code origins and reuse scope. This snapshot retains the RTC notice and omits the optional RTC implementation and bundled media.

```bash
bash scripts/interview_demo.sh
```

Before packaging, a browser run from a clean source archive passed seven workflow checks using existing dependencies. The targeted 01 regression passed 19 tests, and four demo frontends passed TypeScript checks. Earlier selected live-provider runs used synthetic data. This preparation reused those results and made zero new model requests.

02 and 07 require separate setup. 08 provides offline utilities and reference scripts. The latest live ASR attempt returned `Arrearage` from the provider. GPU training, cloud RTC, live image generation, production-scale load and multi-host deployment remain outside verified scope. No GitHub Actions runs are available for this snapshot.

## 中文摘要

v0.1.0 提供八模块源码与合成数据演示。首次体验覆盖 01、03、04、05、06，支持从视频交付到知识发布、客服引用和考核草稿预览。补充的英文与中文说明记录了依赖、实际验收范围及真实模型模式的限制。
