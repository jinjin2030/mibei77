#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
米贝分享(mibei77.com) 免费节点订阅自动抓取

流程：
  1. 打开首页，找出标题带日期的最新一篇《xxxx年xx月xx日免费精选节点...》文章
  2. 打开文章，定位「二、免费节点数据」段落
  3. 取该段里的 .txt(v2ray/小火箭/winxray 订阅) 与 .yaml(Clash Meta 订阅) 链接
  4. txt 内容为 base64，解码后存 mibei-v2raytxt；yaml 原样存 mibei-clash.yaml

只依赖 Python 标准库，GitHub Actions 里无需 pip 安装。
"""

import base64
import gzip
import io
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import zlib
from datetime import datetime
from pathlib import Path

HOME_URL = "https://www.mibei77.com/"
BASE_URL = "https://www.mibei77.com"
OUT_DIR = Path(__file__).resolve().parent
OUT_V2RAY = OUT_DIR / "mibei-v2raytxt"
OUT_CLASH = OUT_DIR / "mibei-clash.yaml"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
    "Connection": "close",
}


def log(msg):
    print(f"[{datetime.now().strftime('%H:%M:%S')}] {msg}", flush=True)


def fetch(url, retries=3, timeout=40):
    """带重试的 GET，返回 bytes；自动处理 gzip/deflate。"""
    last = None
    for i in range(1, retries + 1):
        try:
            req = urllib.request.Request(url, headers=HEADERS)
            with urllib.request.urlopen(req, timeout=timeout) as r:
                data = r.read()
                enc = (r.headers.get("Content-Encoding") or "").lower()
                if "gzip" in enc:
                    data = gzip.decompress(data)
                elif "deflate" in enc:
                    try:
                        data = zlib.decompress(data)
                    except zlib.error:
                        data = zlib.decompress(data, -zlib.MAX_WBITS)
                return data
        except Exception as e:  # noqa: BLE001
            last = e
            log(f"  第 {i} 次请求失败：{url} -> {e}")
            if i < retries:
                time.sleep(3 * i)
    raise RuntimeError(f"请求失败：{url}（{last}）")


def to_text(data):
    for enc in ("utf-8", "gb18030"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", "ignore")


def strip_tags(s):
    s = re.sub(r"<script.*?</script>", " ", s, flags=re.S | re.I)
    s = re.sub(r"<style.*?</style>", " ", s, flags=re.S | re.I)
    s = re.sub(r"<[^>]+>", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def find_latest_article(home_html):
    """返回 (日期, url, 标题)，取标题含「免费精选节点」且带日期的最新一篇。"""
    pattern = re.compile(r'<a[^>]+href="([^"]+)"[^>]*>(.*?)</a>', re.S)
    items, seen = [], set()
    for m in pattern.finditer(home_html):
        href, title = m.group(1), strip_tags(m.group(2))
        if "免费精选节点" not in title:
            continue
        dm = re.search(r"(\d{4})\s*年\s*(\d{1,2})\s*月\s*(\d{1,2})\s*日", title)
        if not dm:
            continue
        url = urllib.parse.urljoin(BASE_URL, href)
        if url in seen:
            continue
        seen.add(url)
        try:
            dt = datetime(int(dm.group(1)), int(dm.group(2)), int(dm.group(3)))
        except ValueError:
            continue
        items.append((dt, url, title))
    if not items:
        return None
    items.sort(key=lambda x: x[0], reverse=True)
    return items[0]


def extract_section(html, start_kw="二、免费节点数据", end_kws=("三、", "三，", "Clash Meta下载地址")):
    """截取「二、免费节点数据」到「三、」之间的 HTML 片段。"""
    idx = html.find(start_kw)
    if idx < 0:
        idx = html.find("免费节点数据")
    if idx < 0:
        return ""
    tail = html[idx:]
    end = len(tail)
    for kw in end_kws:
        p = tail.find(kw)
        if p > 0:
            end = min(end, p)
    return tail[:end]


def pick_links(segment, full_html):
    """优先在「二、免费节点数据」段里找 txt / yaml，找不到再全文兜底。"""

    def grab(block):
        urls = re.findall(r'https?://[^\s"\'<>()（），。；、“”]+', block)
        txt = next((u for u in urls if u.lower().endswith(".txt")), None)
        yml = next((u for u in urls if u.lower().endswith((".yaml", ".yml"))), None)
        return txt, yml

    txt, yml = grab(segment)
    if not txt or not yml:
        t2, y2 = grab(full_html)
        txt = txt or t2
        yml = yml or y2
    return txt, yml


def decode_base64_sub(raw):
    """txt 订阅内容一般是整段 base64；若是明文则原样返回。"""
    text = to_text(raw).strip()
    compact = re.sub(r"\s+", "", text)
    if compact and re.fullmatch(r"[A-Za-z0-9+/=_-]+", compact):
        try:
            decoded = base64.b64decode(compact + "=" * (-len(compact) % 4))
            plain = decoded.decode("utf-8")
            if "://" in plain:
                return plain, True
        except Exception:  # noqa: BLE001
            pass
    return text, False


def write_file(path, content):
    """统一换行、utf-8 无 BOM 写入。"""
    content = content.replace("\r\n", "\n").replace("\r", "\n")
    if not content.endswith("\n"):
        content += "\n"
    old = path.read_text(encoding="utf-8") if path.exists() else None
    path.write_text(content, encoding="utf-8", newline="\n")
    return old != content


def main():
    log("抓取首页 …")
    home = to_text(fetch(HOME_URL))
    if "免费精选节点" not in home:
        log("首页未找到目标文章，可能被 Cloudflare 拦截或站点结构变化")
        return 1

    latest = find_latest_article(home)
    if not latest:
        log("解析不到带日期的文章标题，退出")
        return 1
    date, url, title = latest
    log(f"最新文章：{date:%Y-%m-%d}  {title[:60]}…")
    log(f"文章地址：{url}")
    if date.date() != datetime.now().date():
        log(f"提示：该文章不是今天的（今天 {datetime.now():%Y-%m-%d}），站点尚未更新，沿用最新一篇")

    log("打开文章页 …")
    post = to_text(fetch(url))

    segment = extract_section(post)
    if not segment:
        log("未定位到「二、免费节点数据」段落，改为全文搜索链接")
    txt_url, yaml_url = pick_links(segment, post)
    if not txt_url or not yaml_url:
        log(f"链接提取失败：txt={txt_url} yaml={yaml_url}")
        return 1
    log(f"v2ray 订阅：{txt_url}")
    log(f"Clash 订阅：{yaml_url}")

    log("下载 v2ray txt …")
    raw = fetch(txt_url)
    plain, was_b64 = decode_base64_sub(raw)
    nodes = [ln for ln in plain.splitlines() if ln.strip() and not ln.strip().startswith("#")]
    if not nodes:
        log("解码后节点为空，写入中止（保留旧文件）")
        return 1
    changed1 = write_file(OUT_V2RAY, plain)
    log(f"  base64 解码：{'是' if was_b64 else '否（本身就是明文）'}，节点/行数 {len(nodes)}，大小 {len(plain)} 字节")

    log("下载 Clash yaml …")
    yaml_text = to_text(fetch(yaml_url))
    if "proxies" not in yaml_text[:5000] and "proxy-groups" not in yaml_text:
        log("警告：yaml 内容不像 Clash 配置，仍照常保存")
    changed2 = write_file(OUT_CLASH, yaml_text)
    log(f"  大小 {len(yaml_text)} 字节")

    log(f"完成：mibei-v2raytxt {'已更新' if changed1 else '无变化'}；"
        f"mibei-clash.yaml {'已更新' if changed2 else '无变化'}")
    log(f"输出目录：{OUT_DIR}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:  # noqa: BLE001
        log(f"运行异常：{exc}")
        sys.exit(1)