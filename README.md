# 自建 AltStore / SideStore 源

把自己常用的开源 iOS 项目打包成一个第三方源，手机端添加一次即可长期收更新。

## 源地址

**推荐用 jsDelivr**（国内可直连，不需要域名、不需要开 Pages）：

| 源 | 地址 | 内容 |
|---|---|---|
| 合集 | `https://cdn.jsdelivr.net/gh/<用户名>/<仓库名>@main/docs/all-in-one.json` | i短剧 + UTM + Camlo |
| 单项目 | `https://cdn.jsdelivr.net/gh/<用户名>/<仓库名>@main/docs/iduanju.json` | 只有 i短剧 |

备选通道（内容完全一样）：

- GitHub 原始：`https://raw.githubusercontent.com/<用户名>/<仓库名>/main/docs/all-in-one.json`
- gh-proxy 镜像：`https://gh-proxy.com/https://raw.githubusercontent.com/<用户名>/<仓库名>/main/docs/all-in-one.json`
- GitHub Pages：开启后 `https://<用户名>.github.io/<仓库名>/all-in-one.json`

jsDelivr 会缓存文件，仓库里的工作流已带 purge 步骤自动清缓存；
如果手动改了文件想马上生效，访问一次
`https://purge.jsdelivr.net/gh/<用户名>/<仓库名>@main/docs/all-in-one.json`。

## 在手机上添加

SideStore → Sources → 右上角 `+` → 粘贴上面的地址 → Add。
之后每次打开 App，Sources 里下拉刷新就会检查新版本。

## 目录

```
.github/workflows/update-altsource.yml   每 6 小时自动重建清单
tools/make_altsource.py                  单项目生成器
tools/build_all.py                       批量生成 + 合并合集
tools/projects.json                      项目配置（要加新项目改这里）
tools/digests.json                       sha256 缓存，API 限流时靠它保住校验值
docs/*.json                              生成产物，jsDelivr / Pages 指向这里
```

## 加一个新项目

编辑 `tools/projects.json`，在 `projects` 数组里追加一项：

```json
{
  "repo": "作者/仓库",
  "identifier": "com.你的前缀.demo.repo",
  "name": "示例App · 第三方更新源",
  "out": "demo.json",
  "args": {
    "bundle-id": "com.example.app",
    "app-name": "示例App",
    "asset-regex": "\\.ipa$",
    "min-os": "15.0",
    "limit": "3"
  }
}
```

提交后点一下 Actions 里的 `Run workflow`，新的 App 会出现在合集源里。

`args` 里几个容易填错的：

- `bundle-id`：必须等于 IPA 内 `Info.plist` 的 `CFBundleIdentifier`，差一个字母客户端就装不上；
  填 `auto` 可以让脚本从 IPA 里自己读
- `asset-regex`：一个 Release 常有多个 IPA（UTM 有 6 个，含 226MB 的 SE 版），一定要写准
- `sums-asset`：项目提供 `SHA256SUMS.txt` 之类的校验清单时填上，能自动取哈希
- `build-pattern`：文件名里带构建号时填，如 `b(\d+)`

## 说明

- 本仓库只放清单文件，不托管任何安装包，下载地址全部指向项目官方 Release。
- 清单里的 `sha256` 与 `size` 均取自官方发布物，未经修改。
- `sha256` 可能缺失：GitHub API 只对较新上传的资产返回 digest，老资产又没有校验清单时就取不到
  （当前 Camlo 三个版本属于这种情况）。缺 `sha256` 不影响安装，只是客户端少一道完整性校验。
  脚本会把拿到的哈希写进 `tools/digests.json`，后续限流时沿用，不会来回丢。
- 签名需要你自己的 Apple ID，通过 SideStore 完成。
