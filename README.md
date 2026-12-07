# kaishi — 针对代码项目的轻量指挥官

为任意状态的代码项目构建 harness 三件套的 **skill 插件**：

- `kaishi/` — 初始化/补齐 CLAUDE.md 任务路由 + 分层知识库 + haode 方法路由的构建器
- `haode/` — 按风险自适应处理任务的方法路由 skill（风险评分 → 最短安全路径 → 验证后才完成）

## 安装

```bash
bash install.sh
```

安装后两个 skill 会出现在 `~/.claude/skills/`（或 `CLAUDE_SKILLS_DIR` 指定目录）。

> 其他 agent 平台：将本仓库 `kaishi/`、`haode/` 两个目录复制到对应平台的 skills 目录即可（各平台路径见其文档）。

## 更新

```bash
bash install.sh update
```

只此一条命令，从 GitHub 拉取最新版本覆盖本地副本。

## 版本

见 `VERSION`。`haode` 版本跟随 `kaishi`（单一事实源）。

## 跨平台

`skills/` 结构是社区事实标准（SKILL.md 目录），各 agent 平台用各自的加载机制读取同一份源。

## 开发与贡献

- `kaishi/SKILL.md` — 构建器主 skill
- `kaishi/references/` — 生成格式样例（含 INDEX.md / 权威字段规范）
- `kaishi/scripts/kb.py` — 知识库工具（validate/query/init/ingest）

详见 `kaishi/SKILL.md` 的 P1-P7 范式与工作流。