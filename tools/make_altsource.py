#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
make_altsource.py v1.1 —— 为任意 GitHub 开源项目生成 AltStore / SideStore / Feather 第三方源清单

特点
  * 两条数据通道：GitHub API（有额度时，能拿到资产 digest 作为 sha256）；
    额度用完自动降级到 releases.atom + releases/expanded_assets 页面，不消耗额度
  * size 一律取资产真实 content-length（HEAD），不手写
  * sha256 只在能确证时写入（API digest / Release 正文里的 SHA-256 / --hash-download 实算），否则省略，不编造
  * Bundle ID 由脚本读取或由你指定，绝不猜测
  * 更新日志默认截断到 1200 字，避免单文件被日志撑到几十 KB

用法
  python3 make_altsource.py --repo utmapp/UTM --identifier com.utmapp.utm.repo \
      --name "UTM · 第三方更新源" --bundle-id com.utmapp.UTM --app-name UTM \
      --category utilities --asset-regex '^UTM\\.ipa$' --min-os 15.0 --limit 3 --out UTM-apps.json

  没有 Bundle ID 时可用 --bundle-id auto（会下载最新安装包读 Info.plist，包很大时慎用）
  需要更高 API 额度：export GITHUB_TOKEN=xxx
"""

import argparse
import hashlib
import html as htmlmod
import io
import json
import os
import plistlib
import re
import sys
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
import zipfile

API = "https://api.github.com"
UA = "Mozilla/5.0 (compatible; altsource-generator/1.1)"
ATOM_NS = {"a": "http://www.w3.org/2005/Atom"}


# ------------------------------------------------------------------ HTTP
def _req(url, token=None, method="GET", extra=None):
    headers = {"User-Agent": UA}
    if token:
        headers["Authorization"] = "Bearer " + token
    if extra:
        headers.update(extra)
    return urllib.request.Request(url, headers=headers, method=method)


def http_bytes(url, token=None):
    with urllib.request.urlopen(_req(url, token), timeout=300) as r:
        return r.read()


def http_text(url, token=None):
    return http_bytes(url, token).decode("utf-8", "replace")


def http_json(url, token=None):
    with urllib.request.urlopen(_req(url, token, extra={"Accept": "application/vnd.github+json"}), timeout=60) as r:
        return json.load(r)


def head_size(url, token=None):
    try:
        with urllib.request.urlopen(_req(url, token, "HEAD"), timeout=60) as r:
            return int(r.headers.get("content-length") or 0)
    except Exception:
        return 0


# ------------------------------------------------------------------ 数据通道
def releases_from_api(repo, token, include_prerelease, limit):
    out, page = [], 1
    while len(out) < limit:
        data = http_json(f"{API}/repos/{repo}/releases?per_page=100&page={page}", token)
        if not data:
            break
        for r in data:
            if r.get("draft"):
                continue
            if r.get("prerelease") and not include_prerelease:
                continue
            out.append(r)
        if len(data) < 100:
            break
        page += 1
    return out[:limit]


def releases_from_html(repo, token, limit, asset_regex):
    """免额度：atom 拿 tag / 时间 / 正文；expanded_assets 拿资产链接；HEAD 拿真实大小。"""
    print("    ! 改走 releases.atom + 资产页（不消耗 API 额度）", file=sys.stderr)
    root = ET.fromstring(http_text(f"https://github.com/{repo}/releases.atom", token))
    rx = re.compile(asset_regex, re.I)
    out = []
    for e in root.findall("a:entry", ATOM_NS)[: limit * 4]:
        if len(out) >= limit:
            break
        page_url = e.find("a:link", ATOM_NS).attrib["href"]
        tag = page_url.rsplit("/", 1)[-1]
        body = re.sub(r"<[^>]+>", "", e.findtext("a:content", default="", namespaces=ATOM_NS) or "")
        body = htmlmod.unescape(body).strip()

        frag = http_text(f"https://github.com/{repo}/releases/expanded_assets/{tag}", token)
        hrefs = [h for h in re.findall(r'href="/([^"]+/releases/download/[^"]+)"', frag)
                 if rx.search(h.rsplit("/", 1)[-1])]
        if not hrefs:
            continue
        href = max(hrefs, key=len)
        url = "https://github.com/" + href

        sha = None
        m = re.search(r"(?i)sha-?256[^0-9a-f]{0,24}([0-9a-f]{64})", http_text(page_url, token))
        if m:
            sha = m.group(1).lower()

        out.append({
            "tag_name": tag,
            "published_at": e.findtext("a:updated", default="", namespaces=ATOM_NS),
            "body": body,
            "assets": [{
                "name": href.rsplit("/", 1)[-1],
                "browser_download_url": url,
                "size": head_size(url, token),
                "digest": ("sha256:" + sha) if sha else None,
            }],
        })
    return out


def get_releases(repo, token, include_prerelease, limit, asset_regex):
    try:
        return releases_from_api(repo, token, include_prerelease, limit)
    except urllib.error.HTTPError as e:
        if e.code not in (403, 429):
            raise
        return releases_from_html(repo, token, limit, asset_regex)


# ------------------------------------------------------------------ helpers
def pick_asset(release, pattern):
    rx = re.compile(pattern, re.I)
    hits = [a for a in release.get("assets", []) if rx.search(a.get("name", ""))]
    return max(hits, key=lambda a: a.get("size") or 0) if hits else None


def ipa_info(url, token=None):
    blob = http_bytes(url, token)
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        cand = [n for n in z.namelist() if re.match(r"^Payload/[^/]+\.app/Info\.plist$", n)]
        if not cand:
            return {}
        info = plistlib.loads(z.read(cand[0]))
    return {
        "bundle_id": info.get("CFBundleIdentifier", ""),
        "version": info.get("CFBundleShortVersionString", ""),
        "build": str(info.get("CFBundleVersion", "")),
        "name": info.get("CFBundleDisplayName") or info.get("CFBundleName") or "",
        "min_os": info.get("MinimumOSVersion", ""),
    }


def sha_of(asset, token, compute):
    d = asset.get("digest") or ""
    if d.startswith("sha256:"):
        return d.split(":", 1)[1].lower()
    if compute:
        return hashlib.sha256(http_bytes(asset["browser_download_url"], token)).hexdigest()
    return None


def sha_from_sums(repo, tag, asset_name, sums_name, token):
    """从 Release 里的校验清单（如 SHA256SUMS.txt）取指定文件的摘要。"""
    url = f"https://github.com/{repo}/releases/download/{tag}/{sums_name}"
    try:
        text = http_text(url, token)
    except Exception:
        return None
    for line in text.splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[-1].lstrip("*") == asset_name:
            h = parts[0].lower()
            if re.fullmatch(r"[0-9a-f]{64}", h):
                return h
    return None


def clean_version(tag, pattern=""):
    """tag → 版本号：默认只去掉前导 v 和尾部的 -release/-stable 之类，保留 -2 这类有效后缀。"""
    if pattern:
        m = re.search(pattern, tag)
        return (m.group(1) if m and m.groups() else tag)
    v = re.sub(r"^[vV]", "", tag)
    v = re.sub(r"[-_](release|stable|final|official)$", "", v, flags=re.I)
    return v


def version_of(rel, asset, args):
    """版本号来源：默认取 tag；--version-from filename 时取资产文件名。

    有些项目 tag 是滚动标签（如 guoapp 的 app-pre-release），版本只出现在文件名里。
    """
    if args.version_from == "filename":
        m = re.search(args.version_pattern, asset["name"]) if args.version_pattern else None
        if m:
            return m.group(1) if m.groups() else m.group(0)
    return clean_version(rel["tag_name"], args.version_pattern)


def demarkdown(t):
    """把 Release 正文的 Markdown 压成纯文本。

    AltStore / SideStore 的说明区不渲染 Markdown，直接塞原文会露出
    `###`、`**`、反引号这些符号。API 通道拿到的是 Markdown、atom 通道
    拿到的是 HTML，两条通道必须归一，否则同一版本的描述格式会漂移。
    """
    t = t or ""
    t = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", t)              # 图片
    t = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", t)          # 链接留文字
    t = re.sub(r"<[^>]+>", "", t)                           # 残留 HTML
    t = re.sub(r"(?m)^\s{0,3}#{1,6}\s*", "", t)             # 标题
    t = re.sub(r"(?m)^\s*[-*+]\s+", "· ", t)                # 无序列表
    t = re.sub(r"(?m)^\s*\d+\.\s+", "", t)                  # 有序列表
    t = re.sub(r"(?m)^\s*([-*_]\s*){3,}$", "", t)           # 分隔线
    t = re.sub(r"(?m)^\s*```.*$", "", t)                    # 代码围栏行
    t = re.sub(r"\*\*|__|~~", "", t)                        # 粗体/删除线
    t = re.sub(r"`([^`]*)`", r"\1", t)                      # 行内代码
    t = re.sub(r"(?<!\w)\*([^*\n]+)\*(?!\w)", r"\1", t)     # 斜体
    t = re.sub(r"\n{3,}", "\n\n", t)                        # 压空行
    return t.strip()


def load_digest_cache(path):
    if not path or not os.path.exists(path):
        return {}
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def save_digest_cache(path, cache):
    if not path or not cache:
        return
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(dict(sorted(cache.items())), f, ensure_ascii=False, indent=1)
        f.write("\n")


def trim(t, limit):
    t = demarkdown(t).replace("\r\n", "\n").strip()
    if not limit or len(t) <= limit:
        return t
    cut = t[:limit].rstrip()
    for sep in ("\n\n", "\n", "。"):
        i = cut.rfind(sep)
        if i > limit * 0.6:
            return cut[:i] + "…"
    return cut + "…"


# ------------------------------------------------------------------ build
def build(args):
    cache = load_digest_cache(args.digest_cache)
    token = os.environ.get("GITHUB_TOKEN") or None
    releases = get_releases(args.repo, token, args.include_prerelease, args.limit, args.asset_regex)
    if not releases:
        sys.exit("[x] 没有可用 Release")

    picked = [(r, pick_asset(r, args.asset_regex)) for r in releases]
    picked = [(r, a) for r, a in picked if a]
    if not picked:
        sys.exit(f"[x] 所有 Release 都没有匹配 {args.asset_regex} 的资产")

    meta = {}
    if args.bundle_id == "auto" or args.min_os == "auto":
        print("    · 下载最新包读 Info.plist（包大时较慢）…", file=sys.stderr)
        meta = ipa_info(picked[0][1]["browser_download_url"], token)

    bundle_id = meta.get("bundle_id", "") if args.bundle_id == "auto" else args.bundle_id
    if not bundle_id:
        sys.exit("[x] 无法确定 Bundle ID，请显式传 --bundle-id")

    versions = []
    for rel, asset in picked:
        first = not versions
        entry = {
            "version": (meta.get("version") if first else "") or version_of(rel, asset, args),
            "date": rel["published_at"],
            "localizedDescription": trim(rel.get("body"), args.desc_limit),
            "downloadURL": asset["browser_download_url"],
            "size": asset["size"] or head_size(asset["browser_download_url"], token),
        }
        build_no = (meta.get("build") if first else "") or ""
        if not build_no and args.build_pattern:
            m = re.search(args.build_pattern, asset["name"])
            if m:
                build_no = m.group(1)
        # buildVersion 在 AltStore 规范里是必填项，缺失可能让客户端解析失败；
        # 文件名里提不到构建号时退化为版本号本身，保证字段始终存在且单调
        entry["buildVersion"] = build_no or entry["version"]
        # LiveContainer 的解析器把构建号映射到 "buildNumber" 这个键（引擎里
        # `case buildVersion = "buildNumber"`），只写 buildVersion 它读不到
        entry["buildNumber"] = entry["buildVersion"]
        min_os = meta.get("min_os", "") if args.min_os == "auto" else args.min_os
        if min_os:
            entry["minOSVersion"] = min_os
        url = asset["browser_download_url"]
        sha = sha_of(asset, token, args.hash_download)
        if not sha and args.sums_asset:
            sha = sha_from_sums(args.repo, rel["tag_name"], asset["name"], args.sums_asset, token)
        if sha:
            cache[url] = sha
        elif url in cache:
            sha = cache[url]          # API 限流/无校验清单时沿用上次的哈希
        if sha:
            entry["sha256"] = sha
        versions.append(entry)

    save_digest_cache(args.digest_cache, cache)
    owner = args.repo.split("/")[0]
    icon = args.icon or f"https://github.com/{owner}.png"
    top = versions[0]

    app = {
        "name": args.app_name or meta.get("name") or args.repo.split("/")[-1],
        "bundleIdentifier": bundle_id,
        "developerName": args.developer or owner,
        "subtitle": args.app_subtitle,
        "localizedDescription": args.app_description,
        "iconURL": icon,
        "tintColor": args.tint,
        "category": args.category,
        "screenshots": [],
        "appPermissions": {"entitlements": args.entitlements, "privacy": {}},
        "version": top["version"],
        "buildVersion": top.get("buildVersion", ""),
        "versionDate": top["date"],
        "versionDescription": top["localizedDescription"],
        "downloadURL": top["downloadURL"],
        "size": top["size"],
        "versions": versions,
    }

    return {
        "name": args.name,
        "identifier": args.identifier,
        "subtitle": args.subtitle,
        "description": args.description,
        "iconURL": icon,
        "website": args.website or f"https://github.com/{args.repo}",
        "tintColor": args.tint,
        "featuredApps": [bundle_id],
        "apps": [app],
        "news": [],
    }


def validate(src):
    errs, warns = [], []
    for k in ("name", "identifier", "apps"):
        if not src.get(k):
            errs.append("顶层缺少 " + k)
    for app in src.get("apps", []):
        for k in ("name", "bundleIdentifier", "developerName", "versions"):
            if not app.get(k):
                errs.append("app 缺少 " + k)
        vs = app.get("versions") or []
        if not vs:
            errs.append("versions 为空")
        for v in vs:
            for k in ("version", "date", "localizedDescription", "downloadURL", "size"):
                if not v.get(k):
                    errs.append(f"{v.get('version')}: 缺少 {k}")
            if not v.get("sha256"):
                warns.append(f"{v.get('version')}: 无 sha256（客户端不做完整性校验）")
            if not v.get("minOSVersion"):
                warns.append(f"{v.get('version')}: 无 minOSVersion")
        for i in range(len(vs) - 1):
            if vs[i]["date"] < vs[i + 1]["date"]:
                errs.append("versions 不是从新到旧")
        top = vs[0]
        for a, b in (("version", "version"), ("versionDate", "date"), ("versionDescription", "localizedDescription"),
                     ("downloadURL", "downloadURL"), ("size", "size")):
            if app.get(a) != top.get(b):
                errs.append(f"顶层 {a} 与 versions[0] 不一致")
    return errs, warns


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--repo", required=True)
    p.add_argument("--identifier", required=True)
    p.add_argument("--name", required=True)
    p.add_argument("--subtitle", default="")
    p.add_argument("--description", default="")
    p.add_argument("--bundle-id", default="auto")
    p.add_argument("--app-name", default="")
    p.add_argument("--app-subtitle", default="")
    p.add_argument("--app-description", default="")
    p.add_argument("--developer", default="")
    p.add_argument("--category", default="utilities")
    p.add_argument("--icon", default="")
    p.add_argument("--tint", default="#0EA5E9")
    p.add_argument("--website", default="")
    p.add_argument("--entitlements", nargs="*", default=[])
    p.add_argument("--asset-regex", default=r"\.ipa$")
    p.add_argument("--limit", type=int, default=5)
    p.add_argument("--desc-limit", type=int, default=1200)
    p.add_argument("--min-os", default="")
    p.add_argument("--include-prerelease", action="store_true")
    p.add_argument("--hash-download", action="store_true")
    p.add_argument("--sums-asset", default="", help="Release 内的校验清单文件名，如 SHA256SUMS.txt")
    p.add_argument("--version-pattern", default="", help="提取版本号的正则（配 --version-from 决定作用对象）")
    p.add_argument("--version-from", default="tag", choices=["tag", "filename"],
                   help="版本号取自 tag（默认）还是安装包文件名")
    p.add_argument("--build-pattern", default="", help="从资产名提取构建号的正则，如 b(\\d+)-unsigned")
    p.add_argument("--digest-cache", default="", help="哈希缓存文件，API 限流时复用上次算出的 sha256")
    p.add_argument("--out", required=True)
    args = p.parse_args()

    print(f"[1/3] 拉取 {args.repo} …", file=sys.stderr)
    src = build(args)
    print("[2/3] 校验 …", file=sys.stderr)
    errs, warns = validate(src)
    for w in warns:
        print("    ! " + w, file=sys.stderr)
    if errs:
        for e in errs:
            print("    x " + e, file=sys.stderr)
        sys.exit("[x] 校验未通过")
    print(f"[3/3] 写入 {args.out}", file=sys.stderr)
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(src, f, ensure_ascii=False, indent=2)
        f.write("\n")
    a = src["apps"][0]
    print(f"完成 {a['name']} ({a['bundleIdentifier']}) · {len(a['versions'])} 个版本 · 最新 {a['version']} · "
          f"{os.path.getsize(args.out)} 字节")


if __name__ == "__main__":
    main()
