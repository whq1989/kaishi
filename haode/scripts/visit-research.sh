#!/bin/bash
# visit-research.sh — haode 内置 Web 访问调研工具
# 用法: bash visit-research.sh <URL>
set -euo pipefail

TIMEOUT=30
MAX_BYTES=20971520
OUTPUT_MAX_CHARS=8000

# ── 依赖检查 ──
if ! command -v curl &>/dev/null; then
    echo "[错误] 缺少依赖: curl 未安装或不可用" >&2
    exit 1
fi
PYTHON_BIN=$(command -v python || command -v python3 || echo "")
if [ -z "$PYTHON_BIN" ]; then
    echo "[错误] 缺少依赖: python/python3 未安装或不可用" >&2
    exit 1
fi

# ── 参数 ──
if [ $# -lt 1 ]; then
    echo "用法: bash visit-research.sh <URL>" >&2
    exit 1
fi
URL="$1"

# ── URL 安全校验 ──
if [[ ! "$URL" =~ ^https?:// ]]; then
    echo "[错误] 不支持的 URL 协议，仅允许 http/https: $URL" >&2
    exit 1
fi
HOST=$(echo "$URL" | sed -n 's|^https\?://\([^/:]*\).*|\1|p')
if [[ "$HOST" =~ ^(127\.|10\.|172\.1[6-9]\.|172\.2[0-9]\.|172\.3[0-1]\.|192\.168\.|0\.0\.0\.0|localhost$) ]]; then
    echo "[错误] 拒绝访问内网地址: $HOST" >&2
    exit 1
fi

# ── 创建临时文件 ──
TMP_BODY=$(mktemp)
TMP_META=$(mktemp)
TMP_SCRIPT=$(mktemp).py
trap "rm -f $TMP_BODY $TMP_META $TMP_SCRIPT" EXIT

# ── 网络抓取 ──
HTTP_CODE=0
curl -L -s \
    --max-time "$TIMEOUT" \
    --max-filesize "$MAX_BYTES" \
    --max-redirs 5 \
    -A "Mozilla/5.0 (compatible; HaoDeBot/1.0)" \
    -w "HTTP_CODE:%{http_code}\nCONTENT_TYPE:%{content_type}\nURL:%{url_effective}\n" \
    "$URL" \
    -o "$TMP_BODY" \
    > "$TMP_META" 2>/dev/null || true

# ── 解析元数据 ──
HTTP_CODE=$(grep '^HTTP_CODE:' "$TMP_META" 2>/dev/null | head -1 | cut -d: -f2- | tr -d '\r' || echo "0")
CONTENT_TYPE=$(grep '^CONTENT_TYPE:' "$TMP_META" 2>/dev/null | head -1 | cut -d: -f2- | tr -d '\r' || echo "unknown")
FINAL_URL=$(grep '^URL:' "$TMP_META" 2>/dev/null | head -1 | cut -d: -f2- | tr -d '\r' || echo "$URL")
HTTP_CODE="${HTTP_CODE## }"; HTTP_CODE="${HTTP_CODE:-0}"
CONTENT_TYPE="${CONTENT_TYPE## }"; CONTENT_TYPE="${CONTENT_TYPE:-unknown}"
FINAL_URL="${FINAL_URL## }"; FINAL_URL="${FINAL_URL:-$URL}"

# ── HTTP 状态码处理 ──
if [ "$HTTP_CODE" -ge 400 ] 2>/dev/null; then
    echo "[错误] HTTP $HTTP_CODE — 请求失败" >&2
    echo "URL: $FINAL_URL" >&2
    exit 3
fi
if [ "$HTTP_CODE" = "0" ]; then
    echo "[错误] 无法获取响应，请检查网络连接或 URL 是否正确" >&2
    exit 3
fi

# ── 检查 body 是否为空 ──
BODY_SIZE=$(wc -c < "$TMP_BODY" 2>/dev/null || echo "0")
if [ "$BODY_SIZE" -eq 0 ]; then
    echo "[错误] 响应内容为空" >&2
    exit 3
fi

# ── content-type 检查 ──
CT_LOWER=$(echo "$CONTENT_TYPE" | tr '[:upper:]' '[:lower:]')
if echo "$CT_LOWER" | grep -qE 'image/|audio/|video/|application/pdf|application/zip|application/gzip'; then
    echo "**来源:** $FINAL_URL"
    echo "**类型:** $CONTENT_TYPE (二进制)"
    echo "**大小:** ${BODY_SIZE} bytes"
    echo ""
    echo "[提示] 该 URL 返回二进制内容，不支持文本提取。"
    exit 0
fi

# ── Python HTML→Markdown 转换 ──
cat > "$TMP_SCRIPT" << 'PYEOF'
import sys, os, re
from html.parser import HTMLParser
from html import unescape

class H2M(HTMLParser):
    def __init__(self):
        super().__init__()
        self.o=[]; self.skip=0; self.link=False; self.lh=''; self.lt=''; self.t=''; self.it=False
        self.st={'script','style','svg','canvas','noscript','iframe','nav','footer','header'}
    def handle_starttag(self, t, a):
        a=dict(a)
        if t in self.st: self.skip+=1; return
        if self.skip>0: return
        if t=='title': self.it=True; return
        if t in('h1','h2','h3','h4','h5','h6'): self.o.append('\n'+'#'*int(t[1])+' ')
        elif t=='p': self.o.append('\n\n')
        elif t=='br': self.o.append('\n')
        elif t=='a' and a.get('href'): self.link=True; self.lh=a['href']; self.lt=''
        elif t=='li': self.o.append('\n- ')
        elif t in('b','strong'): self.o.append('**')
        elif t in('i','em'): self.o.append('*')
        elif t=='pre': self.o.append('\n```\n')
        elif t=='code': self.o.append('`')
    def handle_endtag(self, t):
        if t in self.st: self.skip-=1; return
        if self.skip>0: return
        if t=='title': self.it=False; return
        if t=='a' and self.link:
            tx=self.lt if self.lt.strip() else self.lh
            self.o.append('[{}]({})'.format(tx,self.lh)); self.link=False
        if t in('b','strong'): self.o.append('**')
        if t in('i','em'): self.o.append('*')
        if t=='pre': self.o.append('\n```\n')
        if t=='code': self.o.append('`')
    def handle_data(self, d):
        if self.skip>0: return
        if self.it: self.t+=d; return
        t=unescape(d)
        if self.link: self.lt+=t
        self.o.append(t)
    def text(self):
        t=''.join(self.o); t=re.sub(r'\n{3,}','\n\n',t)
        return t.strip()
    def title(self): return self.t.strip()

# 编码检测
def detect_encoding(filepath):
    with open(filepath, 'rb') as f:
        head = f.read(4096)
    m = re.search(rb'<meta[^>]+charset=["\']?([a-zA-Z0-9_-]+)', head)
    if m:
        enc = m.group(1).decode('ascii', errors='replace').lower()
        if enc in ('gbk', 'gb2312', 'gb18030', 'big5', 'shift_jis', 'euc-jp', 'euc-kr'):
            return enc
    return 'utf-8'

fname = sys.argv[1]
encoding = detect_encoding(fname)
try:
    with open(fname, 'r', encoding=encoding, errors='replace') as f:
        html = f.read()
except Exception:
    with open(fname, 'r', encoding='utf-8', errors='replace') as f:
        html = f.read()

p=H2M(); p.feed(html)
title = p.title().strip()
body = p.text()

if not body:
    plain = re.sub(r'<[^>]+>', ' ', html)
    plain = re.sub(r'\s+', ' ', plain).strip()
    body = plain
    if not title:
        title = '(无标题)'

max_chars = int(os.environ.get('HAODE_MAX_CHARS', '8000'))
if len(body) > max_chars:
    body = body[:max_chars] + '\n\n[内容已截断，完整内容请访问原文]'

# Windows 安全输出（避免 GBK 编码错误）
sys.stdout.reconfigure(encoding='utf-8', errors='replace') if hasattr(sys.stdout, 'reconfigure') else None
print(title)
print('---BODY---')
sys.stdout.flush()
# 分块打印避免 GBK 问题
for i in range(0, len(body), 2000):
    chunk = body[i:i+2000]
    try:
        print(chunk)
    except UnicodeEncodeError:
        print(chunk.encode('utf-8', errors='replace').decode('utf-8', errors='replace'))
    sys.stdout.flush()
PYEOF

# 执行转换
export HAODE_MAX_CHARS="${OUTPUT_MAX_CHARS}"
export PYTHONIOENCODING=utf-8
RESULT=$("$PYTHON_BIN" "$TMP_SCRIPT" "$TMP_BODY" 2>&1 || echo "PYTHON_ERROR")
if echo "$RESULT" | grep -q "PYTHON_ERROR"; then
    echo "[错误] 内容转换失败" >&2
    echo "$RESULT" >&2
    exit 4
fi

TITLE=$(echo "$RESULT" | head -1)
BODY=$(echo "$RESULT" | sed '1,/^---BODY---$/d')

echo "**来源:** $FINAL_URL"
echo "**标题:** $TITLE"
echo "**类型:** $CONTENT_TYPE"
echo "**编码:** 已转 UTF-8"
echo "**时间:** $(date '+%Y-%m-%d %H:%M:%S')"
echo ""
echo "---"
echo ""
echo "$BODY"
