#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
kb.py — 知识库工具族（零外部依赖，仅 Python 标准库）

设计分工：确定性工作(结构化生成/去重扫描/检索/校验)由本脚本承担，
语义提炼与判断(判 role/authority、裁决归属冲突、写正文)由 LLM 完成。

子命令：
  kb.py validate                     # 去重/悬挂链接/锚点/权威载体/扇出 校验
  kb.py query "关键词或代码路径"       # 检索 → file#anchor + 修改协议钩子
  kb.py init --manifest manifest.json # 从 事实清单 生成 INDEX.md/facts.yaml/骨架
  kb.py ingest --haode FILE|DIR       # 通道A：解析 haode 任务产物 → candidates.json
  kb.py ingest --chat FILE --out DIR  # 通道B：原文切块 → chunks（供 LLM 提炼）
  kb.py plan --candidates C.json      # 候选去重/归类/宿主建议 → plan.json + 报告
  kb.py apply --plan plan.json        # 确定性部分落库：facts.yaml + INDEX 引用刷新
"""
import argparse
import json
import os
import re
import sys
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

KB_DIR_NAME = "knowledge"
FACTS_NAME = "facts.yaml"
INDEX_NAME = "INDEX.md"
KB_SUBDIR = ".kb"          # 临时中间产物目录
CHUNK_BYTES = 12000        # 通道B切块近似预算（约 3~4k tokens）
FACTS_COLUMNS = {"id", "role", "authority", "host", "aliases", "referenced_by"}
AUTHORITY_KINDS = {"code", "design-doc", "contract-doc", "req-source", "config", "infra"}
ROLES = {"Req", "Dom", "Arc", "Ctr", "Imp", "Std", "Ops"}
FANOUT_LIMIT = 5           # 单分类第二层细节文件数阈值


def detect_kb_dir(root=None):
    """从 root（默认 CWD）向上/本级探测 .claude/knowledge 目录。"""
    start = Path(root or os.getcwd())
    for base in [start, start / ".claude", start / ".claude" / KB_DIR_NAME]:
        pass
    cand = start / ".claude" / KB_DIR_NAME
    if cand.is_dir():
        return cand
    # 也接受直接传入一个已含 knowledge 的路径
    if start.name == KB_DIR_NAME and start.is_dir():
        return start
    raise FileNotFoundError(f"未找到知识库目录（期望 {start}/.claude/knowledge）")


# ───────────────────────── 事实库 (facts.yaml 子集解析/写入) ─────────────────────────

def parse_scalar(v):
    v = v.strip()
    if not v:
        return ""
    if v.startswith('"') and v.endswith('"'):
        return v[1:-1]
    if v.startswith("'") and v.endswith("'"):
        return v[1:-1]
    if v.startswith('[') and v.endswith(']'):
        inner = v[1:-1]
        if inner.strip() == "":
            return []
        return [x.strip().strip('"').strip("'") for x in inner.split(",")]
    return v


def parse_flow_list(line):
    m = re.match(r"^\s*-\s+(.*)$", line)
    if not m:
        return None
    return parse_scalar(m.group(1))


def load_facts(path):
    """解析本项目 facts.yaml 子集（映射/列表/标量），返回 facts 列表。

    基于缩进深度 + 上下文状态，兼容行内列表与换行列表两种写法。
    """
    path = Path(path)
    if not path.exists():
        return []
    facts, cur = [], None
    in_auth = False          # 处于 authority 子映射
    list_ctx = None          # "aliases" | "referenced_by" | None（换行列表模式）
    for raw in path.read_text(encoding="utf-8").splitlines():
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        # 列表项行（换行列表）：`      - item` 或 `  - id: F`
        li = re.match(r"^(\s*)-\s+(.+)$", raw)
        if li:
            indent, rest = len(li.group(1)), li.group(2).strip()
            kv = re.match(r"^([\w-]+):\s*(.*)$", rest)
            if kv and kv.group(1) == "id":
                if cur is not None:
                    facts.append(cur)
                cur = {"id": parse_scalar(kv.group(2))}
                in_auth, list_ctx = False, None
                continue
            if kv and kv.group(1) in ("kind", "locus") and in_auth:
                cur.setdefault("authority", {})[kv.group(1)] = parse_scalar(kv.group(2))
                continue
            if cur is not None and list_ctx:
                cur.setdefault(list_ctx, []).append(parse_scalar(rest))
                continue
            continue
        km = re.match(r"^(\s+)([\w-]+):\s*(.*)$", raw)
        if not km or cur is None:
            continue
        indent, key, val = len(km.group(1)), km.group(2), km.group(3)
        if key == "authority" and val.strip() == "":
            in_auth, list_ctx = True, None
            cur.setdefault("authority", {})
            continue
        if in_auth and key in ("kind", "locus"):
            cur.setdefault("authority", {})[key] = parse_scalar(val)
            continue
        if key in ("aliases", "referenced_by"):
            list_ctx = key
            if val.strip():
                v = parse_scalar(val)
                cur[key] = v if isinstance(v, list) else [v]
            else:
                cur[key] = []
            continue
        if list_ctx:
            continue
        if key in ("id", "role", "host", "name"):
            cur[key] = parse_scalar(val)
        if key == "authority" and val.strip():
            cur["authority"] = {"kind": "", "locus": ""}
            in_auth = True
    if cur is not None and cur.get("id"):
        facts.append(cur)
    return facts


def dump_facts(facts, path):
    """把 facts 列表写成 facts.yaml（本项目格式）。"""
    lines = ["# 事实指纹库（facts.yaml）", "# 每事实必标：role(7角色) × authority(6载体)，host 为唯一宿主角点", "facts:"]
    for f in facts:
        lines.append(f"  - id: {f.get('id','')}")
        lines.append(f"    role: {f.get('role','')}")
        auth = f.get("authority") or {}
        lines.append("    authority:")
        lines.append(f"      kind: {auth.get('kind','')}")
        lines.append(f"      locus: {auth.get('locus','')}")
        lines.append(f"    host: {f.get('host','')}")
        al = f.get("aliases") or []
        lines.append("    aliases:" + (f" [{', '.join(al)}]" if al else " []"))
        rb = f.get("referenced_by") or []
        lines.append("    referenced_by:" + (f" [{', '.join(rb)}]" if rb else " []"))
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def guess_anchor(path, anchor):
    """断言文件存在且含锚点（如 #2.1 → ### 2.1 / ## 2.1 / 2.1）。"""
    p = Path(path)
    if not p.exists():
        return False, "文件不存在"
    anum = anchor.lstrip("#").split(" ")[0].strip()
    if not anum:
        return True, "文件存在（无数字锚点，跳过）"
    text = p.read_text(encoding="utf-8")
    pat = re.compile(rf"^#+\s+{re.escape(anum)}\b|^\s*{re.escape(anum)}\b", re.M)
    return bool(pat.search(text)), ("锚点命中" if bool(pat.search(text)) else f"锚点 {anum} 未找到")


# ───────────────────────── validate ─────────────────────────

def cmd_validate(args):
    kb = detect_kb_dir(args.root)
    facts_file = kb / FACTS_NAME
    facts = load_facts(facts_file)
    problems, warns, stats = [], [], {}
    # 1. facts.yaml schema
    if not facts:
        problems.append(f"facts.yaml 为空或格式错误（{facts_file}）")
    seen_ids = set()
    for f in facts:
        fid = f.get("id")
        if not fid or fid in seen_ids:
            problems.append(f"事实 id 缺失或重复：{fid!r}")
        seen_ids.add(fid)
        role = f.get("role", "")
        if role not in ROLES:
            problems.append(f"[{fid}] role 非法：{role!r}（应为 {"|".join(sorted(ROLES))}）")
        akind = (f.get("authority") or {}).get("kind", "")
        if akind not in AUTHORITY_KINDS:
            problems.append(f"[{fid}] authority.kind 非法：{akind!r}")
        host = f.get("host", "")
        if not host:
            problems.append(f"[{fid}] host 缺失")
    # 2. 宿主锚点 + 权威载体一致性
    code_locus_checked = 0
    for f in facts:
        host = f.get("host", "")
        if host:
            if "#" not in host:
                problems.append(f"[{f.get('id')}] host 需带锚点 file#§：{host}")
                continue
            fp, an = host.rsplit("#", 1)
            path = kb / fp if not (kb / fp).exists() else kb / fp
            ok, why = guess_anchor(path, "#" + an)
            if not ok:
                problems.append(f"[{f.get('id')}] 宿主引用失效：{host}（{why}）")
        akind = (f.get("authority") or {}).get("kind", "")
        locus = (f.get("authority") or {}).get("locus", "") or ""
        if akind in ("code", "contract-doc", "config") and locus:
            code_locus_checked += 1
            missing = [x for x in re.split(r"[+;,\s]+", locus) if x and not (kb / x).exists()
                       and not Path(x).exists() and Path(x).name not in os.listdir(kb)]
            if missing:
                warns.append(f"[{f.get('id')}] 权威载体 locus 缺失（可能存在但脚本未探测到）：{missing}")
    stats["权威载体已校验"] = code_locus_checked
    # 3. 去重扫描：alias 出现在非宿主实体文件（疑似复述）
    md_files = list(kb.glob("*.md"))
    dup_hits = []
    for f in facts:
        host_base = (f.get("host", "").split("#", 1)[0]) if f.get("host") else ""
        refs = set(f.get("referenced_by") or [])
        al = (f.get("aliases") or []) + [f.get("name", "")] if f.get("name") else (f.get("aliases") or [])
        for alias in [a for a in al if isinstance(a, str) and len(a) >= 2]:
            for md in md_files:
                if md.name == host_base or md.name in refs or md.name == FACTS_NAME:
                    continue
                try:
                    text = md.read_text(encoding="utf-8")
                except Exception:
                    continue
                # 排除纯链接引用行
                lines = [ln for ln in text.splitlines()
                         if alias in ln and not re.search(rf"\[[^\]]*{re.escape(alias)}[^\]]*\]\([^)]*\.md", ln)]
                if lines:
                    dup_hits.append((f.get("id"), alias, md.name, lines[0].strip()[:48]))
    seen = set()
    for fid, alias, md, line in dup_hits:
        key = (fid, md)
        if key not in seen:
            seen.add(key)
            warns.append(f"[{fid}] 疑似复述“{alias}”于 {md}：{line}")
    stats["疑似复述文件对"] = len(seen)
    # 4. 悬挂链接：INDEX/c-*.md/正文 内链接目标
    linked = []
    for md in md_files:
        text = md.read_text(encoding="utf-8")
        linked += re.findall(r"\]\(([^)#]+)(?:#[^)]*)?\)", text)
    linked = [x for x in linked if x.endswith(".md") or x.endswith(".yaml")]
    for target in set(linked):
        p = kb / target
        if not p.exists() and not (kb.parent / target).exists() and not Path(target).exists():
            problems.append(f"悬挂链接目标不存在：{target}")
    # 5. 扇出审计
    for c in kb.glob("c-*.md"):
        text = c.read_text(encoding="utf-8")
        rows = re.findall(r"`([\w-]+\.md)`", text)
        detail = [r for r in rows if not r.startswith("c-")]
        if len(detail) > FANOUT_LIMIT:
            warns.append(f"{c.name} 第二层扇出 {len(detail)} > 阈值 {FANOUT_LIMIT}，建议拆分")
    print(f"✅ kb validate —— 知识库：{kb}")
    print(f"   事实数: {len(facts)} | 库文件: {len(md_files)}")
    print(f"   权威载体已校验(含locus): {stats.get('权威载体已校验',0)}")
    for w in warns:
        print(f"  ⚠️ {w}")
    for p in problems:
        print(f"  ❌ {p}")
    print(f"结论: {'通过' if not problems else f'失败({len(problems)} 项阻塞) - 需修复后重跑'}")
    return 1 if problems else 0


# ───────────────────────── query ─────────────────────────

def cmd_query(args):
    kb = detect_kb_dir(args.root)
    term = (args.terms or "").lower()
    facts = load_facts(kb / FACTS_NAME)
    hits = []
    for f in facts:
        hay = " ".join([str(f.get(k, "")) for k in ("name", "role", "host", "id")])
        hay += " " + " ".join(f.get("aliases") or [])
        lbl = " ".join(f.get("aliases") or [] + [f.get("name", ""), f.get("host", "")]).lower()
        score = 0
        for tok in re.split(r"[\s/]+", term):
            tok = tok.strip().lower()
            if not tok:
                continue
            if tok in lbl:
                score += 2
            elif tok in hay.lower():
                score += 1
        if score > 0 or (term and term in lbl):
            hits.append((score, f))
    hits.sort(key=lambda x: -x[0])
    if not hits:
        print(f"无命中：{term}（提示：可改试 INDEX.md 触及条件关键词，或具体代码路径）")
        return 0
    hook = {"code": "改代码→同步宿主摘录", "contract-doc": "改契约(类型/文档)，实现代码随动",
            "design-doc": "改架构文档约定；若引发代码偏离保留 A 类差异",
            "req-source": "改需求源，宿主记实现状态", "config": "改配置文件",
            "infra": "改部署/运维清单"}
    print(f"🔍 kb query —— {args.terms}")
    top = hits[: (args.top if args.top else 8)]
    for score, f in top:
        auth = f.get("authority") or {}
        print(f"  [{f.get('id')}] role={f.get('role','-')} score={score}")
        print(f"      宿主: {f.get('host','-')}")
        print(f"      权威: {auth.get('kind','-')} → {hook.get(auth.get('kind'),'')}")
        print(f"      别名: {', '.join(f.get('aliases') or [])}")
        if f.get("referenced_by"):
            print(f"      referenced_by: {', '.join(f.get('referenced_by'))}（改动需同步）")
    return 0


# ───────────────────────── init ─────────────────────────

def cmd_init(args):
    manifest = json.loads(Path(args.manifest).read_text(encoding="utf-8"))
    kb = detect_kb_dir(args.root)
    facts = manifest.get("facts") or manifest.get("facts_manifest") or []
    index_rows = manifest.get("index") or []
    # facts.yaml
    dump_facts(facts, kb / FACTS_NAME)
    # INDEX.md
    lines = ["# 知识库索引（INDEX）",
             f"> 最后更新: {manifest.get('updated_at', '')} | 用法: 命中触及条件→第一层→按读完即止停止",
             "", "## 分类路由表", "| 分类 | 第一层导航 | 触及条件（可判定） | 读完即止声明 |",
             "|------|-----------|-------------------|--------------|"]
    for r in index_rows:
        lines.append(f"| {r.get('category','')} | {r.get('first_layer','')} | {r.get('conds','')} | {r.get('stop','')} |")
    (kb / INDEX_NAME).write_text("\n".join(lines) + "\n", encoding="utf-8")
    # 骨架：每分类生成 c-*.md（若不存在）
    for r in index_rows:
        fl = kb / r.get("first_layer", f"c-{r.get('category','x')}.md")
        if not fl.exists():
            fl.write_text(f"# {r.get('category','')}分类导航（{fl.stem}）\n\n> 最后更新: {manifest.get('updated_at','')} | 填充状态: 骨架\n> 用途: 第一层导航。\n\n## 分类职责\n（待填）\n\n## 第二层细节文件导航\n| 文件 | 职责 | 何时读 |\n|------|------|--------|\n",
                          encoding="utf-8")
    print(f"✅ kb init —— 已生成/刷新: {kb}")
    print(f"   facts.yaml: {len(facts)} 事实 | INDEX.md: {len(index_rows)} 分类")
    print("   提示：事实正文（第二层 .md）由 LLM 按 facts 清单与 load-bundle 写，脚本只建骨架与索引")
    return 0


# ───────────────────────── ingest ─────────────────────────

def _parse_haode_task(path):
    """通道A：解析单个 haode 任务产物（JSON 或 MD），提取候选事实。"""
    p = Path(path)
    text = p.read_text(encoding="utf-8")
    if p.suffix.lower() == ".json":
        try:
            d = json.loads(text)
        except json.JSONDecodeError:
            return {"source": str(p), "error": "JSON 解析失败"}
        cand = []
        target = d.get("target", "")
        if target:
            cand.append({"statement": target, "from_field": "target"})
        for item in d.get("completed_items", []) or []:
            cand.append({"statement": item, "from_field": "completed_items"})
        ss = d.get("step_summaries", {}) or {}
        for k in ("S6a", "S6b"):
            v = ss.get(k, "")
            if v:
                cand.append({"statement": v, "from_field": f"step_summaries.{k}"})
        return {"source": str(p), "route": d.get("route"),
                "stage": d.get("current_stage"), "candidates": cand}
    # MD 产物
    cand = []
    for m in re.finditer(r"^## S6[a-b]?\b.*?$", text, re.M):
        pass
    for sec in ("S3 方案", "S6a 实施", "S6b 验证"):
        m = re.search(rf"^## {re.escape(sec)}.*?(?=\n## |\Z)", text, re.M | re.S)
        if m:
            cand.append({"statement": m.group(0)[:600], "from_field": sec})
    if not cand and text.strip():
        cand.append({"statement": text[:600], "from_field": "整文"})
    return {"source": str(p), "candidates": cand}


def cmd_ingest(args):
    kb = detect_kb_dir(args.root)
    cache = kb / KB_SUBDIR
    cache.mkdir(parents=True, exist_ok=True)
    if args.haode:
        src = Path(args.haode)
        items = [src] if src.is_file() else list(src.glob("haode-*.json")) + list(src.glob("haode-*.md"))
        out = []
        for it in items:
            parsed = _parse_haode_task(it)
            out.append(parsed)
        (cache / "candidates_raw.json").write_text(json.dumps(out, ensure_ascii=False, indent=2),
                                                   encoding="utf-8")
        print(f"✅ kb ingest 通道A —— 解析 {len(items)} 个 haode 产物 → {cache}/candidates_raw.json")
        print("   提示：此为未判断的原始候选；下一步 `kb.py plan` 做去重/归类/宿主建议。")
        print("   role/authority 由 LLM 依据 S2 V2 双维判定后回填 candidates.json 再 plan。")
        return 0
    if args.chat:
        src = Path(args.chat)
        text = src.read_text(encoding="utf-8")
        out_dir = Path(args.out) if args.out else cache / "chunks"
        out_dir.mkdir(parents=True, exist_ok=True)
        lines = text.splitlines()
        n, buf_lines, chunk_no = len(lines), [], 1
        def flush():
            nonlocal buf_lines, chunk_no
            if buf_lines:
                (out_dir / f"chunk_{chunk_no:03d}.md").write_text(
                    "\n".join(buf_lines), encoding="utf-8")
                chunk_no += 1
                buf_lines = []
        budget = 0
        for i, ln in enumerate(lines):
            # 近似按行字节预算切块
            buf_lines.append(ln)
            budget += len(ln.encode("utf-8"))
            if budget >= CHUNK_BYTES or (ln.startswith("#") and chunk_no > 1):
                flush()
                budget = 0
        flush()
        (out_dir / "_chunk_index.json").write_text(json.dumps(
            {"total_chunks": chunk_no - 1, "source": str(src), "total_lines": n},
            ensure_ascii=False, indent=2), encoding="utf-8")
        # 生成块级决策记录骨架
        tmpl = ["# 对话压缩：块级决策记录", f"> 源对话: {src.name} | 切块数: {chunk_no - 1} | 生成: kb.py",
                "", "## 提炼规则", "- 保留：最终决策、结论、定义、数字/正则/契约、达成一致的变更、明确争议与待办。",
                "- 丢弃：讨论过程、尝试/失败路径、被否方案、表述重复、寒暄。", "- 每条必须带证据锚点（回到 chunk 原行号）。",
                "", "## 决策记录", "| chunk | 证据锚点(行) | 决策/结论 | 变更点 | 争议/遗留 |", "|---|---|---|---|---|"]
        (out_dir / "conversation_summary.md").write_text("\n".join(tmpl) + "\n", encoding="utf-8")
        print(f"✅ kb ingest 通道B —— 切块完成 {chunk_no - 1} 块 → {out_dir}")
        print("   下一步：LLM 按每块填 conversation_summary.md（提炼），再 `kb.py plan`。")
        return 0
    print("用法：kb.py ingest --haode <文件|目录>  或  kb.py ingest --chat <对话文件> [--out 目录]")
    return 2


# ───────────────────────── plan ─────────────────────────

def cmd_plan(args):
    kb = detect_kb_dir(args.root)
    facts = load_facts(kb / FACTS_NAME)
    cand_path = Path(args.candidates)
    raw = json.loads(cand_path.read_text(encoding="utf-8"))
    # raw 可能是 [{candidates:[...]}]（通道A 原始）或 [ {statement,role,...} ]（已回填）
    items = []
    for it in raw:
        if it.get("candidates"):
            items += it["candidates"]
        else:
            items.append(it)
    plan = []
    existing = {a.lower() for f in facts for a in f.get("aliases") or []}
    existing |= {f.get("host", "").split("#")[0].lower() for f in facts}
    for it in items:
        stmt = str(it.get("statement", ""))
        role = it.get("role") or ""
        alias_guess = re.sub(r"[^\w]+", " ", stmt[:24]).strip() or stmt[:16]
        low = stmt.lower()
        if any(alias in low for alias in existing):
            action = "update"
        elif role and role in ROLES:
            action = "new"
        else:
            action = "need_role"  # 需 LLM 判 role
        # 宿主建议：按 INDEX 分类中 role 关键词近似
        plan.append({"statement": stmt, "role": role, "action": action,
                     "suggest_alias": alias_guess,
                     "host_hint": f"待定（{role or '判 role 后'} 归类）",
                     "source": it.get("from_field", "-")})
    out = plan
    (kb / KB_SUBDIR / "plan.json").write_text(json.dumps(out, ensure_ascii=False, indent=2),
                                              encoding="utf-8")
    print(f"✅ kb plan —— {len(plan)} 条候选")
    for p in plan:
        print(f"  [{p['action']} ] ({p['role'] or '?'}) {p['statement'][:48]}")
    print(f"  计划已写 {kb / KB_SUBDIR / 'plan.json'}；LLM 裁决 role/归属后回填再 apply。")
    return 0


# ───────────────────────── apply ─────────────────────────

def cmd_apply(args):
    kb = detect_kb_dir(args.root)
    plan = json.loads(Path(args.plan).read_text(encoding="utf-8"))
    facts = load_facts(kb / FACTS_NAME)
    # 确定性部分：仅登记 need_role 已判定为 new 且带 role/host 的条目进 facts.yaml 骨架
    n_new = 0
    for i, p in enumerate(plan):
        if p.get("action") == "new" and p.get("role") in ROLES and p.get("host"):
            fid = f"F{len(facts) + 1}" if not p.get("id") else p["id"]
            facts.append({"id": fid, "role": p.get("role"),
                          "authority": p.get("authority") or {"kind": "code", "locus": ""},
                          "host": p.get("host"), "aliases": [p.get("suggest_alias", "")],
                          "referenced_by": p.get("referenced_by", [])})
            n_new += 1
    dump_facts(facts, kb / FACTS_NAME)
    print(f"✅ kb apply —— 已登记 {n_new} 条新事实到 facts.yaml")
    print("   ⚠️ 宿主文件正文与 authority.locus 由 LLM 按 host 锚点写入，脚本不代写正文。")
    return 0


def main():
    ap = argparse.ArgumentParser(prog="kb.py", description="知识库工具族")
    ap.add_argument("--root", default=None, help="项目根或 knowledge 目录（默认 CWD 探测）")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p_v = sub.add_parser("validate", help="去重/悬链/锚点/载体/扇出校验")
    p_v.add_argument("--root", default=None)
    p_v.set_defaults(func=cmd_validate)
    p_q = sub.add_parser("query", help="检索 → file#anchor + 修改钩子")
    p_q.add_argument("terms", nargs="?")
    p_q.add_argument("--top", type=int, default=8)
    p_q.add_argument("--root", default=None)
    p_q.set_defaults(func=cmd_query)
    p_i = sub.add_parser("init", help="从 manifest 生成骨架")
    p_i.add_argument("--manifest", required=True)
    p_i.add_argument("--root", default=None)
    p_i.set_defaults(func=cmd_init)
    p_ing = sub.add_parser("ingest", help="双通道：haode 产物解析 / 对话切块")
    p_ing.add_argument("--haode", default=None)
    p_ing.add_argument("--chat", default=None)
    p_ing.add_argument("--out", default=None)
    p_ing.add_argument("--root", default=None)
    p_ing.set_defaults(func=cmd_ingest)
    p_pl = sub.add_parser("plan", help="候选去重/归类/宿主建议")
    p_pl.add_argument("--candidates", required=True)
    p_pl.add_argument("--root", default=None)
    p_pl.set_defaults(func=cmd_plan)
    p_ap = sub.add_parser("apply", help="确定性部分落库")
    p_ap.add_argument("--plan", required=True)
    p_ap.add_argument("--root", default=None)
    p_ap.set_defaults(func=cmd_apply)
    args = ap.parse_args()
    args.root = args.root or args.__dict__.get("root")
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())