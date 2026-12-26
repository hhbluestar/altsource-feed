# 自建 AltStore / SideStore / Feather 源 · 16 个开源 iOS 项目

把自己常用的 16 个开源 iOS 项目打包成一个第三方源，手机端添加一次即可长期收更新，
升级包始终从项目官方 Release 下载，不经本仓库中转。

## 源地址

**直接用 GitHub 原始地址**，不经过任何 CDN / 镜像：

| 用途 | 地址 |
|---|---|
| 合集（16 个 App，含 3 个历史版本） | `https://raw.githubusercontent.com/hhbluestar/altsource-feed/main/docs/all-in-one.json` |
| **LiveContainer 专用**（每个 App 只列最新版） | `https://raw.githubusercontent.com/hhbluestar/altsource-feed/main/docs/livecontainer.json` |
| 单个项目 | `https://raw.githubusercontent.com/hhbluestar/altsource-feed/main/docs/<slug>.json` |

各项目的 slug 见下表。

**LiveContainer 为什么要单独一份**：它的解析器把构建号映射到 `buildNumber`（`case buildVersion = "buildNumber"`），
不认 `buildVersion`；而且它取 `versions.first` 当最新版、不做排序，详情页还会把所有版本列出来。
`livecontainer.json` 每个 App 只留最新版、`buildNumber` 补齐，两个键都写，SideStore / AltStore / Feather 用 all-in-one 不受影响。

`raw.githubusercontent.com` 的缓存只有 5 分钟，仓库里的文件一改，最多 5 分钟后取到的就是新版，
不存在 CDN 节点长期吐旧清单的问题。

## 收录清单

| App | Bundle ID | 最新版 | 版本数 | 单项目文件 | 仓库 |
|---|---|---|---|---|---|
| i短剧 | `com.local.STV` | 1.0.38 | 3 | `iduanju.json` | my-name-is-alan/iDuanJu |
| HentaiPark | `com.hentaipark.hentaiPark` | 0.18.2 | 3 | `hentaipark.json` | twobirdsfly/Hentai-Park |
| CatLoc | `dev.catloc.ios` | 1.0 | 2 | `catloc.json` | iiranlin/CatLoc |
| WQGuard | `com.wqguard.app` | 1.4.2 | 3 | `wqguard.json` | Kianuni/WQGuard |
| iReloc | `com.ireloc.ios` | 1.1.0 | 1 | `ireloc.json` | copymuse/iReloc |
| iPadn | `app.local.iPadn` | 2.3.5 | 3 | `ipadn.json` | mengangs/ipadn |
| AniCh | `app.anich` | 1.5.32 | 3 | `anich.json` | Sle2p/AniCh |
| CupO-X | `com.cupo.x` | 1.0.34 | 3 | `cupox.json` | kbykb/CupO-X |
| WQ Files | `cz.kolbi.wqfiles` | 0.9.93 | 3 | `wqfiles.json` | kolbicz/WQFiles |
| HGhub | `com.hghub.player` | 0.0.11 | 3 | `hghub.json` | Minireel/HGhub |
| GuoApp | `com.yingshib.xg` | 2.0.7 | 2 | `guoapp.json` | Xanerix/guoapp |
| XMGO | `com.xmgo.player` | 0.1.2 | 3 | `xmgo.json` | juzinailao/XMGO |
| BattLab | `com.huami.battlab` | 0.1.2 | 2 | `battlab.json` | huami1314/BattLab |
| Facet | `com.huami.facet` | 0.2.6 | 3 | `facet.json` | huami1314/Facet |
| Kazumi | `com.example.kazumi` | 2.5.1 | 3 | `kazumi.json` | Predidit/Kazumi |
| PiPixiv | `com.mrl.pixiv.PiPixiv` | 2.9.2 | 3 | `pipixiv.json` | darriousliu/PiPixiv |

默认每个项目收录最近 3 个版本（`limit`），项目发布不足 3 个就按实际数量。

## 在手机上添加

SideStore → Sources → 右上角 `+` → 粘贴合集地址 → Add。
之后每次打开 App，Sources 里下拉刷新就会检查新版本；有新版本时直接点 Update，
安装包从该项目官方 Release 拉取。

## 自动更新怎么跑

`.github/workflows/update-altsource.yml`：

- 每 6 小时（`cron: 0 */6 * * *`）跑一次，也可在 Actions 页手动 `Run workflow`
- 用 `secrets.GITHUB_TOKEN` 读 GitHub API 拿每个 Release 的资产名、大小与官方 `digest`
- 重新生成 `docs/*.json`，有变化才提交（提交者是 `altsource-bot`）
- 提交完成，raw 地址最多 5 分钟后即为新版，手机端下一次刷新就能看到

所以作者发新版本后，你什么都不用做，最多等 6 小时（想更快把 cron 改成 `0 */2 * * *`）。

## 目录

```
.github/workflows/update-altsource.yml   每 6 小时自动重建清单
tools/make_altsource.py                  单项目生成器
tools/build_all.py                       批量生成 + 合并合集
tools/projects.json                      16 个项目配置（加/删项目改这里）
tools/digests.json                       sha256 缓存，API 限流时靠它保住校验值
docs/*.json                              生成产物，源地址指向这里
```

## 加一个新项目

编辑 `tools/projects.json`，在 `projects` 数组里追加一项：

```json
{
  "repo": "作者/仓库",
  "identifier": "com.hhbluestar.demo.repo",
  "name": "示例App · 第三方更新源",
  "out": "demo.json",
  "args": {
    "bundle-id": "com.example.app",
    "app-name": "示例App",
    "asset-regex": "\\.ipa$",
    "min-os": "15.0",
    "limit": "3",
    "digest-cache": "tools/digests.json"
  }
}
```

提交后点一下 Actions 里的 `Run workflow`，新 App 会出现在合集源里。
`args` 里几个容易填错的：

- `bundle-id`：必须等于 IPA 内 `Info.plist` 的 `CFBundleIdentifier`，差一个字母客户端就装不上；
  填 `auto` 可以让脚本下载 IPA 自己读（慢，但不会填错）
- `asset-regex`：一个 Release 常有多个 IPA（iPadn 有 lite 与普通两包，Facet 有带 `_unsigned` 的变体），
  一定要写准，否则可能挑到错包
- `version-from`：版本号来源，默认 `tag`；某些项目 tag 是滚动标签（如 guoapp 的 `app-pre-release`），
  版本只写在文件名里，就设 `filename`，再用 `version-pattern` 指定正则
- `version-pattern`：提取版本号的正则；作用对象由 `version-from` 决定
- `build-pattern`：文件名里带构建号时填，如 `b(\d+)`；**取值以 `-` 开头时命令行要写成 `--build-pattern=xxx`**
  （否则会被当成选项）
- `sums-asset`：项目提供 `SHA256SUMS.txt` 之类校验清单时填上，能自动取哈希
- `include-prerelease`：只发预发布版的项目（如 guoapp）要开

## 说明

- 本仓库只放清单文件，不托管任何安装包，`downloadURL` 全部指向项目官方 Release。
- 清单里的 `size` 与官方资产字节数逐条比对过；`sha256` 取自官方 `digest`，
  当前 16 个项目 43 个版本全部有值。
- `buildVersion` 在 AltStore 规范里是必填项：文件名里能提到构建号就用真实值
  （i短剧、HentaiPark、CatLoc、GuoApp），提不到时退化为版本号本身，保证客户端不会因为缺字段解析失败。
- 签名需要你自己的 Apple ID，通过 SideStore / Feather 完成。
