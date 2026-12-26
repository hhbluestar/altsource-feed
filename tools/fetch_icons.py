#!/usr/bin/env python3
"""从各项目自己的仓库里取真实 App 图标，压成 512×512 PNG 存进 docs/icons/。

为什么不用 IPA 里的图标：多数工程只把图标打进 Assets.car，没有散装 PNG，
解包读不出；而仓库里的 Assets.xcassets/AppIcon.appiconset 一定有原图。

用法：
    GITHUB_TOKEN=xxx python3 tools/fetch_icons.py            # 抓全部并回写 projects.json
    GITHUB_TOKEN=xxx python3 tools/fetch_icons.py --only kazumi
"""
import io
import json
import os
import re
import sys
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
ICON_DIR = os.path.join(ROOT, "docs", "icons")
RAW = "https://raw.githubusercontent.com/{repo}/{branch}/{path}"

NEG = ("android", "macos", "desktop", "watch", "tvos", "windows", "linux", "web", "assets/app_icon" )
POS = ("appicon", "app_icon", "appicon.appiconset", "icon/")


def api(url, token):
    req = urllib.request.Request(url, headers={
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "User-Agent": "altsource-icon-fetch",
    })
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read().decode())


def raw_bytes(repo, branch, path):
    url = RAW.format(repo=repo, branch=branch, path=urllib.parse.quote(path))
    req = urllib.request.Request(url, headers={"User-Agent": "altsource-icon-fetch"})
    with urllib.request.urlopen(req, timeout=120) as r:
        return r.read()


def _eff_px(p):
    """从文件名推断实际像素边长，如 AppIcon-512@2x → 1024、Icon-App-1024x1024 → 1024。"""
    m = re.search(r"(\d{2,4})x\d{2,4}(?:@(\d)x)?", p)
    if m:
        return int(m.group(1)) * int(m.group(2) or 1)
    m = re.search(r"(\d{3,4})(?:@(\d)x)?\.png$", p)
    if m:
        return int(m.group(1)) * int(m.group(2) or 1)
    return 0


def score(path):
    p = path.lower()
    s = 0
    if "appiconset" in p:
        s += 100
    if any(k in p for k in POS):
        s += 20
    for k in NEG:
        if k in p:
            s -= 120
    if "/ios/" in p or p.startswith("ios/"):
        s += 40
    # 以推断出的真实像素为准，越接近 1024 越好（避免挑到 20x20 小图放大变糊）
    eff = _eff_px(p)
    s += min(eff, 1024) / 8.0
    if eff >= 512:
        s += 30
    return s


def pick(tree):
    cands = [t["path"] for t in tree
             if t["type"] == "blob" and t["path"].lower().endswith(".png")
             and ("icon" in t["path"].lower())]
    if not cands:
        return None
    cands.sort(key=score, reverse=True)
    return cands[0]


def main():
    token = os.environ.get("GITHUB_TOKEN", "")
    if not token:
        sys.exit("需要 GITHUB_TOKEN")
    only = None
    if "--only" in sys.argv:
        only = sys.argv[sys.argv.index("--only") + 1]

    from PIL import Image

    cfg_path = os.path.join(HERE, "projects.json")
    cfg = json.load(open(cfg_path, encoding="utf-8"))
    os.makedirs(ICON_DIR, exist_ok=True)

    base = cfg["merge"].get("icon-base") or "https://raw.githubusercontent.com/hhbluestar/altsource-feed/main/docs/icons"
    ok = fail = 0
    for p in cfg["projects"]:
        slug = p["out"].replace(".json", "")
        if only and slug != only:
            continue
        repo = p["repo"]
        try:
            info = api(f"https://api.github.com/repos/{repo}", token)
            branch = info.get("default_branch") or "main"
            tree = api(f"https://api.github.com/repos/{repo}/git/trees/{branch}?recursive=1", token).get("tree", [])
        except Exception as e:
            print(f"[x] {repo} 取仓库树失败：{e}")
            fail += 1
            continue
        path = pick(tree)
        if not path:
            print(f"[x] {repo} 仓库里没有找到图标 PNG")
            fail += 1
            continue
        try:
            data = raw_bytes(repo, branch, path)
            im = Image.open(io.BytesIO(data)).convert("RGBA")
            w, h = im.size
            if w != h:  # 非正方形居中裁切
                side = min(w, h)
                im = im.crop(((w - side) // 2, (h - side) // 2, (w + side) // 2, (h + side) // 2))
            im = im.resize((512, 512), Image.LANCZOS)
            out = os.path.join(ICON_DIR, f"{slug}.png")
            im.save(out, "PNG", optimize=True)
            size = os.path.getsize(out)
            p["args"]["icon"] = f"{base.rstrip('/')}/{slug}.png"
            print(f"[✓] {slug:<10} {path[:58]:<58} {w}x{h} → 512x512 {size//1024}KB")
            ok += 1
        except Exception as e:
            print(f"[x] {slug} 处理失败：{e}")
            fail += 1

    json.dump(cfg, open(cfg_path, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print(f"\n成功 {ok}，失败 {fail}；projects.json 已回写 icon 字段", file=sys.stderr)


if __name__ == "__main__":
    main()
