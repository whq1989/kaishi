# schema-version.md — Schema 版本迁移
> 最后更新: 2026-09-20 | 关联代码: frontend/src/engine/serialize/{migration,serializer,validate,index}.ts、shared/types/dashboard-schema.ts
> 上级导航: [c-schema.md](./c-schema.md)
> 用途：DashboardSchema 版本常量与迁移链、migrate 流程、三级迁移规则、凭据剔除、序列化、结构校验的机制精要。涉及数据模型结构/版本迁移/导入导出时读本文件。
> 权威事实归属: F1(Ctr/code, 迁移链) F2(Ctr/code, stripCredentials正则) F3(Arc/design-doc, 五大约束)
> 唯一宿主: 是   ← F1/F2/F3 的全文唯一宿主，他处须 `[别名](schema-version.md#N)` 链接引用，禁止复述
> 权威源: F1/F2→code shared/types/dashboard-schema.ts + engine/serialize/{migration,validate}.ts;  F3→design-doc docs/DESIGN.md §4.3（约定）+ engine/serialize（落地）

## 1. 职责与边界

- 职责：维护 Schema 版本常量与迁移链、实现 `migrate` 升级流程、三个单级迁移函数（v1→v2 / v2→v3 / v3→v4）、深度凭据剔除 `stripCredentials`、序列化/反序列化 `serialize`/`deserialize`、结构校验 `validateSchema`/`isValidSchema`。
- 分界：类型字段的语义契约（如 `Variable`、`ComponentInstance` 各字段含义）详见 types.md §2；迁移由运行页/编辑器加载项目时触发，加载触发时机见 pages-projects.md §2.6。
- 代码模块均为 engine 层纯函数：无 Vue / 无 app 依赖，可被 Node / vitest 直接测试。

## 2. 核心机制

### 2.1 版本与迁移链

- 版本常量 `SCHEMA_VERSION = '4'`（`shared/types/dashboard-schema.ts` 中定义，与 `DashboardSchema.version` 字面量类型同源），`CURRENT_VERSION = SCHEMA_VERSION` 从该常量导入，保证"当前版本号"与类型定义永不失同步。
- 迁移链 `migrations: Record<number, MigrationFn>`，键为源版本号（数值化），值为升级到下一版本的纯函数：`{ 1: migrateV1toV2, 2: migrateV2toV3, 3: migrateV3toV4 }`。
- `MigrationFn = (schema: Record<string, unknown>) => Record<string, unknown>`，单级迁移只把某旧版本升级到下一版本，不做跨级跳跃。

### 2.2 migrate 流程

- `migrate(input: string | unknown): DashboardSchema` 五步流水线：`parseInput`（JSON.parse 为顶层 JSON 对象）→ `stripCredentials`（先剔凭据，DESIGN 4.3 凭据不入任何 JSON）→ 版本检查 → 逐级升级（沿 migrations 链 v → v+1 → … → current）→ `validateSchema` 校验 → 返回 `DashboardSchema`。
- `parseInput`：字符串按 `JSON.parse` 解析（失败抛「非法 JSON」），非字符串直接使用；顶层必须为 JSON 对象（null / 非对象 / 数组均抛「非法 Schema」）。
- 版本为当前版本时直接返回（内容等价）；校验不通过同样抛错，导入一律拒绝、不写入、无降级路径。

### 2.3 版本检查规则

- `version` 必须为非空字符串（缺失或空串抛「非法 Schema：缺少 version 字段」）。
- 字符串数值化后必须为正整数（`Number.isInteger && > 0`），否则抛「未知的 Schema 版本」。
- `versionNum > current`：抛「Schema 版本 X 高于当前版本 Y，无法迁移」。
- 逐级升级途中缺对应单级迁移函数：抛「缺少从版本 v 到 v+1 的迁移函数」。
- 最终 `validateSchema` 返回错误数组非空：抛「Schema 校验失败：…」，导入拒绝。

### 2.4 v1→v2 迁移（COMPONENT-DATA-BINDING 重构）

- 组件 `dataSources[]` 取首个源 → 单数据集 `dataSource`（取 `first.dataset` 字符串，否则 undefined）；首个源的 `processor` 包裹为 `dataProcessor = `return (${first.processor})(resData, { getVariable, setVariable });``。
- 删除 `dataSources` 字段。
- `rewriteDataCalls` 正则改写可视化代码 `optionCode`/`htmlCode`：`dataFrom('组件id','alias')` → `getData('组件id').jsData`；`dataFrom('组件id')` → `getData('组件id').jsData`；`data('alias','raw')` → `resData`；`data('alias')` → `jsData`。

### 2.5 v2→v3 迁移（GLOBAL-VARIABLE 统一单模型）

- `user` 变量 → `{ name, default }`（无 dataSource/processor → 可写，default 保留）。
- `dataset` 变量 → `{ name, dataSource: 原 dataset, default }`（processor 为空 → 值 = 数据集原始数据）。
- `computed` 变量 → `{ name, default }`（原 compute 为白名单 DSL，无法自动转 processor JS，处理器置空 → 变量退化可写、值为原 default，需手动用 JS 重建计算）。
- 移除 `kind/type/compute/dataset` 字段；保留已有 `dataSource`/`processor`（若 v2 已具新形态）；变量名缺失的条目直接跳过。
- 幂等：v3 后再次执行不破坏结构。

### 2.6 v3→v4 迁移（MULTI-PAGE）

- 无 `pages` 时：用根级 `components`/`settings` 包裹为单页 `{ id:'page-1', name:'页 1', components, settings }`；`settings` 缺失时默认 `{ canvas: { width: 1920, height: 1080 } }`。
- 已具 `pages`：原样保留（幂等）。
- 删除根级 `components`/`settings`；`version` 置 `'4'`。

### 2.7 stripCredentials

- `CREDENTIAL_KEY_PATTERN = /secret|pass(word|wd)?|api[_-]?key|token|credential|auth/i`，按键名匹配、大小写不敏感。
- 深度递归剔除匹配键名（数组逐项、对象逐键），返回新对象；纯函数，不改动原输入。
- 设计目的：Schema 本无凭据字段，此步骤保证 round-trip 与迁移绝不引入凭据明文。

### 2.8 serialize/deserialize

- `serialize(schema, space=2) = JSON.stringify(stripCredentials(schema), null, space)`：输出前先剔凭据，保证输出 JSON 不含任何 credential/secret/api_key 明文。
- `deserialize(text)` 仅 `JSON.parse` + 顶层 JSON 对象检查（失败抛错），**不校验、不剔凭据、不迁移**；坏结构等到 `migrate` 或运行时才暴露。

### 2.9 validateSchema

- 返回错误数组，空数组 = 合法；不抛错、不改动输入；`isValidSchema(schema) = validateSchema(schema).length === 0`。
- 校验项：顶层必须为 JSON 对象；`version` 非空字符串；`metadata` 为对象；`variables` 为数组且每项对象、`name` 非空字符串、`name` 全局唯一；`datasets` 为数组；`pages` 为数组且 length ≥ 1；每页 `id` 非空字符串且跨页唯一、`name` 非空字符串、`settings.canvas` 为对象且宽高为正有限数、`components` 为数组且每项含 `id`（非空、跨页全局唯一）`type`（非空）`layout`（x/y/w/h/z 均为有限数值）；`defaultPageId`（undefined 合法，否则非空字符串且指向存在的页面）。
- 组件内部 `props/style/dataProcessor/dataBindings/events` 不校验，仅校验外层骨架。

### 2.10 五大约束（DESIGN §4.3）

- 凭据不入 Schema：`serialize` 与 `migrate` 前均先 `stripCredentials`。
- 编辑只改 Schema：编辑器运行时只维护一个 Schema 对象，不另行复制数据模型。
- Schema 运行时不可变：运行期引擎接口收 `Readonly<DashboardSchema>`（类型层强制）。
- 版本迁移链：旧版本沿 migrations 逐级升级，未知/更高版本一律抛错、绝不静默放行。
- datasets 仅存引用：Schema 内只存数据集 id 与参数绑定，定义在全局数据集库。

## 3. 踩坑与硬约束

- **有损点 1**：v1→v2 迁移中 `dataSources[]` 多别名（>1）仅保留首个源，其余别名引用在改写后的可视化代码中退化（代码注释「已知有损，见 S4 反思」）。
- **有损点 2**：v2→v3 迁移中 computed 变量处理器置空，变量退化可写、值为原 default，需用户手动用 JS 重建计算。
- **迁移函数原地修改**：`migrateV1toV2`/`migrateV2toV3`/`migrateV3toV4` 实际原地修改入参（对数组/对象字段赋值），仅因 `migrate()` 先经 `stripCredentials` 返回新对象，对外才无副作用；单测若直接调用单级函数需注意。
- **stripCredentials 误伤**：按键名正则匹配，业务字段名若含 `auth/token/pass/secret` 等词会被无差别剔除。
- **deserialize 不设防**：坏结构等 `migrate` 或运行时才暴露，导入路径必须走 `migrate` 而非 `deserialize`。
- **新增版本流程**：每升一级版本需在 `migrations` 补一条单级迁移函数并落测试，漏配则迁移时抛「缺少从版本 v 到 v+1 的迁移函数」。
- 严禁 emoji、严禁加载互联网资源；本文件为机制记录，不改代码。

## 4. 与 docs 差异（以当前代码为准）

- **B 类（文档滞后）**：`docs/DESIGN.md` §4.1 为 v1 历史契约（`metadata.title/author/thumbnail`、`variables[].kind/type/compute/dataset`、`settings.background` 为对象），当前代码已演进为 v4（`metadata` 仅 `{ name, createdAt }`、`background` 为字符串 URL，见 `shared/types/dashboard-schema.ts`），以代码为准。
- 完整 v1→v4 迁移链见本文件 §2.4~§2.6；类型字段当前语义见 types.md §2.1~§2.5。
- 老联动机制（linkage 引擎相关）的 A 类差异详见 engine-linkage.md §4。

## 5. docs 权威来源

- `docs/DESIGN.md` §4.1（Schema 契约）/ §4.2（版本策略）/ §4.3（凭据不入 Schema 等约束）/ §4.4 / §7.4
- `docs/ARCHITECTURE.md` §3.8（序列化与版本迁移）/ §1.2 约束 #5/#7
- 代码为唯一事实来源：`frontend/src/engine/serialize/{migration,serializer,validate,index}.ts`、`shared/types/dashboard-schema.ts`

## 6. 任务定位

- 新增 Schema 字段 / 升版本：读 §2.1/§2.3 → 改 `frontend/src/engine/serialize/migration.ts`（补单级迁移 + 升 `SCHEMA_VERSION`）
- 导入旧项目失败排查：读 §2.3/§2.9 → 查 `frontend/src/engine/serialize/migration.ts`、`validate.ts`
- 导出泄漏凭据排查：读 §2.7/§2.8 → 查 `frontend/src/engine/serialize/serializer.ts`
- 校验规则调整：读 §2.9 → 改 `frontend/src/engine/serialize/validate.ts`
- 序列化模块出口（对外 API 面）：`frontend/src/engine/serialize/index.ts`
