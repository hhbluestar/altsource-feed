#!/usr/bin/env python3
"""从 all-in-one.json 派生一份 LiveContainer 专用清单。

为什么单独做一份：
  * LiveContainer 的源解析器取 `versions.first` 当"最新版"，不排序，所以数组第一位
    必须是最新版，且最好只留最新版（它在详情页会把所有版本都列出来，容易点错旧版）。
  * 它的构建号字段叫 `buildNumber`（`case buildVersion = "buildNumber"`），
    AltStore/SideStore 用的是 `buildVersion`，两个键同时写才都认得。
  * 源级 `name` 缺失会直接报 malformed，单独成文件时保留。
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def main():
    src = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "..", "docs", "all-in-one.json")
    dst = sys.argv[2] if len(sys.argv) > 2 else os.path.join(HERE, "..", "docs", "livecontainer.json")

    with open(src, encoding="utf-8") as f:
        d = json.load(f)

    apps = []
    for a in d["apps"]:
        vs = a.get("versions") or []
        if not vs:
            continue
        latest = dict(vs[0])
        latest.setdefault("buildNumber", latest.get("buildVersion", latest["version"]))
        b = dict(a)
        b["versions"] = [latest]
        apps.append(b)

    out = {
        "name": "LiveContainer 源 · 16 个开源项目",
        "identifier": "com.hhbluestar.altsource.lc",
        "subtitle": "专供 LiveContainer：每个 App 只列最新版，点「安装」即最新",
        "description": "本清单由 altsource-feed 仓库每 6 小时自动重建。每个 App 只保留最新版本，"
                       "安装包直接指向项目官方 Release，不托管任何 IPA。",
        "iconURL": d.get("iconURL", "https://github.com/hhbluestar.png"),
        "website": d.get("website", "https://github.com/hhbluestar/altsource-feed"),
        "tintColor": d.get("tintColor", "0E7490"),
        "featuredApps": [],
        "apps": apps,
        "news": [],
    }
    with open(dst, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
        f.write("\n")
    print(f"LiveContainer 清单：{len(apps)} 个 App（各 1 个版本）→ {dst}（{os.path.getsize(dst)} 字节）",
          file=sys.stderr)


if __name__ == "__main__":
    main()
