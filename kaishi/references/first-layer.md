# 数据模型分类导航（c-schema）

> 最后更新: 2026-09-20 | 关联代码: shared/types, engine/schema, engine/serialize
> 用途：第一层分类导航。涉及数据模型/Schema/序列化/迁移的任务，先读本文件定位到细节文件。轻量，不含机制细节。
> 权威引用声明：本文件不承载事实正文，仅含责任与导航；机制细节唯一宿主在第二层文件，一律链接引用、禁止复述数值/正则/规则。

## 分类职责

本分类负责：**DashboardSchema 结构契约、Schema 版本演进与迁移、序列化、共享类型定义**。改动 `shared/types/`、`engine/schema/`、`engine/serialize/` 的任务归此。

## 第二层细节文件导航

| 文件 | 职责 | 何时读（按锚点命中即下钻，读完即止） |
|------|------|--------|
| `schema-version.md` | Schema 契约/版本(1→4)/迁移(有损规则)/序列化 | 版本/迁移/序列化 → `schema-version.md#2.1`~`#2.6`；凭据剔除 → `#2.7` |
| `types.md` | 共享类型定义（dashboard-schema/component/dataset/project/shared-component） | 类型契约 → `types.md#2`；不涉及类型时可只读上面 #2.1-2.6 即止 |

> 2 个第二层文件均已填充（2026-09-20）。权威源 = `docs/DESIGN.md` §4/§5（契约/版本）+ `docs/ARCHITECTURE.md` §3.8（序列化｜admin 迁移）；代码为唯一事实来源：`shared/types/dashboard-schema.ts` + `engine/serialize/`。
