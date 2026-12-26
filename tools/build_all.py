#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
build_all.py —— 批量生成源清单，并可选合并成一个总源

projects.json 结构：
{
  "output_dir": "docs",              # 生成文件放哪（GitHub Pages 可直接指向这个目录）
  "merge": {                          # 可选：把多个 App 合成一个源
    "enabled": true,
    "identifier": "com.example.allinone.repo",
    "name": "我的自建源",
    "subtitle": "多个开源项目合成的一个源",
    "description": "全部指向各项目官方 Release 原始安装包。",
    "icon": "https://example.com/icon.png",
    "tint": "#0EA5E9",
    "out": "all-in-one.json"
  },
  "projects": [
    {
      "repo": "my-name-is-alan/iDuanJu",
      "identifier": "com.mynameisalan.iduanju.repo",
      "name": "i短剧 · 第三方更新源",
      "out": "iduanju.json",
      "args": {
        "bundle-id": "com.local.STV",
        "app-name": "i短剧",
        "category": "entertainment",
        "asset-regex": "STV-.*\\.ipa$",
        "min-os": "16.0",
        "limit": "5",
        "sums-asset": "SHA256SUMS.txt",
        "build-pattern": "b(\\d+)-unsigned"
      }
    }
  ]
}
"""

import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
GEN = os.path.join(HERE, "make_altsource.py")


def run_one(proj, out_dir):
    cmd = [sys.executable, GEN,
           "--repo", proj["repo"],
           "--identifier", proj["identifier"],
           "--name", proj["name"],
           "--out", os.path.join(out_dir, proj["out"])]
    for k, v in (proj.get("args") or {}).items():
        flag = "--" + k
        if isinstance(v, bool):
            if v:
                cmd.append(flag)
        elif isinstance(v, list):
            cmd.append(flag)
            cmd.extend(str(x) for x in v)
        else:
            # 用 --flag=value 形式，避免取值以 "-" 开头时被 argparse 当成选项
            cmd.append(f"{flag}={v}")
    print(f"\n# {proj['repo']}", file=sys.stderr)
    subprocess.run(cmd, check=True)
    with open(os.path.join(out_dir, proj["out"]), encoding="utf-8") as f:
        return json.load(f)


def merge(sources, cfg, out_dir):
    apps, seen = [], set()
    for src in sources:
        for app in src.get("apps", []):
            bid = app.get("bundleIdentifier")
            if bid in seen:
                print(f"    ! 跳过重复 Bundle ID: {bid}", file=sys.stderr)
                continue
            seen.add(bid)
            apps.append(app)
    merged = {
        "name": cfg["name"],
        "identifier": cfg["identifier"],
        "subtitle": cfg.get("subtitle", ""),
        "description": cfg.get("description", ""),
        "iconURL": cfg.get("icon", ""),
        "website": cfg.get("website", ""),
        "tintColor": cfg.get("tint", "#0EA5E9"),
        "featuredApps": [a["bundleIdentifier"] for a in apps],
        "apps": apps,
        "news": [],
    }
    path = os.path.join(out_dir, cfg.get("out", "all-in-one.json"))
    with open(path, "w", encoding="utf-8") as f:
        json.dump(merged, f, ensure_ascii=False, indent=2)
        f.write("\n")
    print(f"\n合并完成：{len(apps)} 个 App → {path}（{os.path.getsize(path)} 字节）", file=sys.stderr)
    return path


def main():
    cfg_path = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "projects.json")
    with open(cfg_path, encoding="utf-8") as f:
        cfg = json.load(f)
    out_dir = os.path.join(os.path.dirname(cfg_path), cfg.get("output_dir", "docs"))
    os.makedirs(out_dir, exist_ok=True)

    sources = []
    for p in cfg["projects"]:
        try:
            sources.append(run_one(p, out_dir))
        except subprocess.CalledProcessError as e:
            print(f"[x] {p['repo']} 生成失败：{e}", file=sys.stderr)

    m = cfg.get("merge") or {}
    if m.get("enabled"):
        merged = merge(sources, m, out_dir)
        # 顺带派生 LiveContainer 专用清单（只留最新版 + buildNumber）
        subprocess.run([sys.executable, os.path.join(HERE, "make_lc_feed.py"), merged], check=False)


if __name__ == "__main__":
    main()
