#!/usr/bin/env bash
# kaishi — 跨平台安装 / 更新脚本（唯一命令）
#
# 用法:
#   bash install.sh           # 安装（或更新到最新）kaishi + haode skills
#   bash install.sh update    # 更新到最新
#   bash install.sh --dry     # 只打印将要操作，不实际写入
#
# 安装目标:
#   CLAUDE_SKILLS_DIR 环境变量或默认 $HOME/.claude/skills
#   其他 agent 平台：复制本仓库根 kaishi/、haode/ 两个目录到对应平台的 skills 目录，
#   或在项目根创建 .claude/skills/ 软链。
set -euo pipefail

REPO="whq1989/kaishi"
BRANCH="main"
DEST="${CLAUDE_SKILLS_DIR:-$HOME/.claude/skills}"
DRY=0
MODE="${1:-install}"

if [[ "$MODE" == "--dry" ]]; then DRY=1; MODE="${2:-install}"; fi
if [[ "$MODE" == "update" ]]; then MODE="install"; fi

# ── 准备临时克隆目录 ──
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

run() {
    if [[ $DRY -eq 1 ]]; then echo "  (dry) $*"; return 0; fi
    "$@"
}

echo "== kaishi install =="
echo "  源: github.com/$REPO@$BRANCH"
echo "  目标: $DEST"
echo "  模式: $MODE"

# 获取源仓库：dry 模式用本目录（仓库根）作源校验；实际安装才 clone 远端
if [[ $DRY -eq 1 ]]; then
    REPO_DIR="$PWD"
else
    if command -v git >/dev/null 2>&1; then
        git clone --depth 1 --branch "$BRANCH" "https://github.com/$REPO.git" "$TMP/repo" >/dev/null 2>&1 \
            || { echo "❌ git clone 失败"; exit 1; }
        REPO_DIR="$TMP/repo"
    else
        echo "❌ 需要 git（或用 curl 手动下载 https://github.com/$REPO/archive/refs/heads/$BRANCH.tar.gz）"
        exit 1
    fi
fi

# 校验 VERSION
VERSION=$(cat "$REPO_DIR/VERSION" 2>/dev/null || echo unknown)
echo "  版本: $VERSION"

# 安装两个 skill 目录
mkdir -p "$DEST"
for skill in kaishi haode; do
    if [[ ! -d "$REPO_DIR/$skill" ]]; then
        echo "  ⚠️ 仓库中缺少 $skill/，跳过"; continue
    fi
    echo "  安装: $skill -> $DEST/$skill"
    run rm -rf "$DEST/$skill"
    run cp -r "$REPO_DIR/$skill" "$DEST/$skill"
done

echo ""
echo "✅ 完成。已安装 kaishi 与 haode（版本 $VERSION）"
echo "   已装本地副本（开发/运行）如需联到仓库，可按原运行方式使用。"