# 项目配置

> **第一准则：严禁你在没有我的要求下进行 git 保存操作！**（含 commit/push/checkout 等一切 git 操作）

## 测试环境启动

启动测试环境需**同时启动三个服务**（各自独立终端）：

1. **后端 API 服务**（端口 3000，纯 API 无页面，`GET /` 返回 404 属正常）：在 `server/` 下执行 `npm run dev`
2. **数据集 mock 数据服务**（独立端口 4000，供数据集测试接入）：在 `server/` 下执行 `npm run dev:mock`
3. **前端页面服务**（Vite，自动选端口 5173/5174）：在 `frontend/` 下执行 `npm run dev`

**浏览器访问的是前端 Vite 端口（5173）**，登录走同源 `/api/v1`，经 Vite proxy 转发到 3000。

mock 数据服务接口 `POST /dataset`（参数兼容 URL query 与 JSON body）：

| 参数 | 类型 | 默认 | 说明 |
|------|------|------|------|
| `count` | number | 12 | 返回条数（1~500） |
| `dimension` | string | `month` | name 词表：`province`/`product`/`channel`/`month` |
| `start`/`end` | date `YYYY-MM-DD` | 无 | 提供时 name 按时间序列（逐月）生成，覆盖 dimension |
| `min`/`max` | number | 10/100 | value 随机区间 |

返回：`[{ "name": "...", "value": 42 }, ...]`（proxy 后 `ds_xxx` 即为该数组）。

## 沟通

- 使用中文对话
- 回答简洁直接，不啰嗦
- 严禁在没有我明确指示"进行git操作"的情况下进行任何 git 操作（commit/push/checkout 等一律禁止）
- **禁止使用 Claude Code 的记忆功能（auto-memory）**。项目知识统一存放于 `.claude/knowledge/` 下分层文件，相关任务前按下方「知识路由」分层披露读取（第一层 c-*.md → 需细节再下钻第二层）。
- 严禁传输图片作为LLM服务的输入！


## 执行原则（强制执行）

- **有执行必有反馈** — 任何代码变更、脚本运行、数据操作都必须有对应的验证步骤
- **方案必须包含测试** — 提方案时同步给出测试验证设计，否则方案不完整
- **先验证后结论** — 执行结果出来后，必须跑测试验证，全部通过才能反馈"完成"
- **不通过不交差** — 验证失败则修复后重新验证，循环直到通过


## 任务路由（分层定位）

> 目的：按任务类型先定位知识文件与代码目录，再精准读取，避免每次加载整个项目。
> 工作流：**判断任务类型 → 查下表定位知识文件 → 读对应文档章节 → 定位代码目录 → 读相关代码 → 实施**。

### 知识体系索引（分层披露）

**分层披露核心**：先查 INDEX 命中分类 → 读第一层分类导航 `c-*.md`（轻量，决定是否下钻）→ 需要细节才读第二层细节文件。**绝大多数任务只读到第一层即够定位，第二层按需才读，上下文不膨胀。**

| 层次 | 文件 | 职责 |
|------|------|------|
| 唯一入口 | `.claude/knowledge/INDEX.md` | 分类路由表（触及条件 + 读完即止），禁止绕开直接枚举 |
| 第一层 | `.claude/knowledge/c-{分类}.md` | 各分类导航（轻量，职责+导航表，不含事实正文） |
| 第二层 | `.claude/knowledge/{theme}.md` | 各机制/领域细节文件（事实唯一宿主，锚点 `#§` 深读） |
| 指纹库 | `.claude/knowledge/facts.yaml` | 事实→宿主锚点映射（去重/校验依据） |

> 记忆读取原则：新任务开始按 `kb.py query "<关键词/代码路径>"` 命中事实（返回 `file#anchor` + 修改钩子）→ 无工具或想人工定位时进 INDEX → 对应第一层 `c-*.md` → 需细节才按锚点下钻。**只读本次需要的文件，锚点深读，不整读、不全量并行读**。用户说「更新知识库」时经 `kb.py ingest`（haode 产物优先）增量更新，第一层文件头部 `最后更新` 同步刷新。

### 任务 → 知识文件 + 代码位置

| 任务类型 | 主知识导航（第一层） | 主代码位置 |
|---------|-----------|-----------|
| 画布/编辑交互功能 | c-editor | `frontend/src/app/editor/` + `editor/` |
| 核心引擎（联动/沙箱/表达式/命令/事件/渲染） | c-engine | `frontend/src/engine/` |
| 数据模型/Schema/序列化/Migration | c-schema | `shared/types/` + `engine/{schema,serialize}` |
| 组件系统（manifest/预置/共享） | c-components | `frontend/src/components/` |
| 服务端接口/存储/鉴权/转发 | c-server | `server/src/` |
| 页面级功能（项目/数据集/共享/设置/账号） | c-pages | `frontend/src/app/{页面}/` |
| UI/视觉/交互/页面改造 | c-standard（→ui-standard） | `frontend/src/styles/` + `frontend/src/components/ui/` + `frontend/src/layout/` |
| 桌面化（Tauri sidecar） | c-server | `server/` + Tauri 配置 |
| 开发规范/命名/接口/异常 | c-standard（→dev-standard） | 全局必读 |
| 数据联动/变量/表达式求值 | c-engine（→engine-linkage/expression） | `engine/{runtime,linkage,expression}` |
| 凭据/用户隔离/安全 | c-server（→server-security） | `server/` + `shared/constants` |

### 代码目录定位（按 DEV-STANDARD 第 3 章预定）

- **前端页面**：`frontend/src/app/{login|project-list|editor|run|datasets|components|settings|profile}/`
- **核心引擎**：`frontend/src/engine/{linkage|expression|sandbox|analyzer|command|render|dataset|serialize}/`
- **编辑器层**：`frontend/src/editor/`；预置组件：`frontend/src/components/`；适配层：`frontend/src/shell/`
- **服务端**：`server/src/{routes|services|repositories|middleware|errors|utils}/` + `prisma/`
- **共享类型**：`shared/types/` + `shared/constants/`

### 关键定位原则

- **核心引擎**改动读 `ARCHITECTURE 3.x` 对应小节，代码在 `engine/` 对应子目录。
- **任何 UI/视觉/交互改动**必读 `UI-STANDARD`，遵守其硬性约束（严禁 emoji 图标、严禁加载互联网 js/css/icon 资源，资源须下载到本地）。
- **持久化/外部能力**改动必读 `DESIGN 11`（PlatformShell），改 `shell/`（前端）或 `server/`（服务端）。
- **凭据/用户隔离/安全**改动必读 `ARCHITECTURE 5.3`，遵守 IMPLEMENTATION-PLAN 第 5 章「禁止降级清单」。
- **写任何代码前**先读 `DEV-STANDARD` 对应章节（接口/命名/目录/状态/异常）。
- 知识文件冲突时，以 DESIGN/ARCHITECTURE 为权威；需改文档则同步更新并注明来源。

