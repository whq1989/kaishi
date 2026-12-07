# 知识库索引（INDEX）
> 最后更新: 2026-09-20 | 用法: 先在本表按『触及条件』命中分类 → 进第一层导航 → 按『读完即止』停止

## 分类路由表

| 分类 | 第一层导航 | 触及条件（代码路径/关键词/期望角色，可判定） | 读完即止声明 |
|------|-----------|------------------------------------|--------------|
| schema | c-schema.md | shared/types、engine/schema\|serialize、migrate/version、SCHEMA_VERSION | 读 schema-version.md §2.1-2.6 即止；仅查类型契约才读 types.md |
| engine | c-engine.md | engine/{linkage,sandbox,expression,command,render}、联动、沙箱 | 各读对应主题 §2 即止，不整读 |
| components | c-components.md | components/、manifest、预置组件、共享组件 | 预置 vs 共享各读对应文件 §2 即止 |
| editor | c-editor.md | app/editor/、画布、面板、交互 | 读 editor 相关主题文件 §2 即止 |
| server | c-server.md | server/src/、接口、鉴权、凭据、数据集 | 按接口/安全各读对应文件 §2 即止 |
| pages | c-pages.md | app/{页面}/、项目列表、设置、账号 | 按页面各读对应文件 §2 即止 |
| standard | c-standard.md | DEV-STANDARD、UI-STANDARD、规范、命名 | 规范类全局可读，不快下钻 |

> 命中判定方式：任务关键词 / 改动代码路径 → 上表触及条件（可判定布尔判断）→ 进第一层导航 → 按「读完即止」停止。细节一律 `[别名](宿主#锚点)` 锚点深读，不整读、不全量并行读。

## 交叉引用

- 跨分类共享事实归独立宿主（如 security）：`shared-auth.md`。各端只锚点引用，不各自复述。
- 权威源冲突判定：code 落后以代码为准(B 类)；design-doc 代码偏离为 A 类差异，文档滞后为 B 类；req-source 权威在项目外需求源；config/infra 以配置/环境清单为准。