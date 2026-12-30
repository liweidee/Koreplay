# 自签名 Fork 同步上游操作手册

本手册适用于当前仓库：

| 角色 | 仓库 | 分支 |
| --- | --- | --- |
| 自签名 Fork（origin） | `https://github.com/liweidee/Koreplay.git` | `main` |
| 官方上游（只读） | `https://github.com/ingriddaleusag-dotcom/Koreplay.git` | `main` |
| 自有插件市场 | `https://github.com/liweidee/Koreplay-market.git` | `main` |

本流程的目标是：把官方新代码合入自签名仓库，同时保留自有签名、发布工作流、
`fork.N` 标签和插件市场。不要直接在 `main` 上试合并，不要把上游改成可写远端，
不要强推已经发布的 `main` 或移动已发布标签。

以下命令均面向 Windows PowerShell。请在同一 PowerShell 窗口中执行，并确保
`git`、`python` 和 GitHub CLI 已登录对应账号。

## 1. 先理解哪些内容属于 Fork

当前相对官方基线的 Fork 差异文件如下。上游更新这些文件时最容易发生冲突：

| 文件 | Fork 必须保留的内容 |
| --- | --- |
| `.github/workflows/release.yml` | 工作流名 `Build self-signed fork release`、只发布 `liweidee/Koreplay`、`release` Environment、四个签名 Secret、PKCS12 临时文件清理、可选工具链缺失时继续、移除官方站点发布 |
| `.github/workflows/sync-public-market.yml` | 由本仓库发布工作流完成后自动触发、目标 `liweidee/Koreplay-market`、`KOREPLAY_MARKET_TOKEN`、无正式 Release 时跳过、不挂签名 Environment |
| `.gitignore` | 忽略 `*.jks`、`*.keystore`、`*.p12`、`*.pfx`、`keystore.properties`，并允许 Fork 文档入库 |
| `README.md` | 自签名仓库提示、自有下载地址与默认市场说明 |
| `MarketRepository.kt` | 新安装默认连接 `https://liweidee.github.io/Koreplay-market/market/catalog.json` |
| `AboutDialog.kt` | “关于”指向自有项目和插件市场 |
| `tools/ci/release-metadata.py` | 自动生成 `vX.Y.Z-fork.N`，拒绝 `build.N` 或被占用的标签 |
| `tools/ci/sync-public-market.py` | 只同步正式 `fork.N`、自有仓库地址、使用 Release 中的自有签名身份、绑定市场证书、无正式版时安全跳过 |
| `tools/ci/market-compatibility.py` | 不读取官方 `assetlinks.json`；默认证书只能来自 `KOREPLAY_RELEASE_CERT_SHA256` 或调用者显式传入 |
| `tools/ci/mobile-release.py` | 发布元数据记录 `signerSha256`；旧基线、市场报告都使用本次自有签名；发布说明标记自签名分支 |
| `tools/ci/prepare-signing.py` | CI 从四个 Secret 生成 PKCS12 临时文件，保持严格 Base64 和权限清理 |
| `tools/ci/restore-release-baseline.py` | 支持 `supported-ui.json` 的 `mode=none`，不下载官方证书签名的旧 UI |
| `tools/plugin-api/supported-ui.json` | 保持 `{"mode":"none"}`；不能恢复官方 `release/version/sha256` 继承策略 |
| `tools/ci/verify-upgrade.py` | 只验证当前自有签名产物和公开 SDK 契约，不下载官方旧插件 |
| `tools/package-mobile.ps1` | 本地发布从 `liweidee/Koreplay` 恢复基线，不读取官方 Release |
| `docs/FORK_RELEASE.md` | 签名、Secret、Pages、构建与发布说明 |
| `docs/FORK_UPDATE_GUIDE.md` | 本手册 |

核心签名、插件加密、资源 ID、Dart/DEX 兼容和正常业务代码通常应接受上游实现，以便获得
安全修复和兼容改进。只有上表涉及的 Fork 行为必须重新核对。不要为了让文件与上游完全一致
而删除这些行为。

## 2. 一次性配置只读上游

当前本地仓库只有 `origin`。首次执行以下命令添加上游，并把 upstream 的推送 URL 禁用：

```powershell
Set-Location 'C:\Users\tinyd\Desktop\Koreplay'

if (git remote | Where-Object { $_ -eq 'upstream' }) {
    git remote set-url upstream 'https://github.com/ingriddaleusag-dotcom/Koreplay.git'
} else {
    git remote add upstream 'https://github.com/ingriddaleusag-dotcom/Koreplay.git'
}

git remote set-url --push upstream 'no-push://disabled'
git remote -v
```

预期结果：

```text
origin    https://github.com/liweidee/Koreplay.git (fetch)
origin    https://github.com/liweidee/Koreplay.git (push)
upstream  https://github.com/ingriddaleusag-dotcom/Koreplay.git (fetch)
upstream  no-push://disabled (push)
```

以后每次同步前拉取上游分支，但不要拉取上游标签到本地标签命名空间：

```powershell
git fetch origin --prune
git fetch upstream --prune --no-tags
```

## 3. 每次同步的完整操作

### 3.1 确认工作区干净和本地主线最新

```powershell
Set-Location 'C:\Users\tinyd\Desktop\Koreplay'
git status --short --branch
```

`git status --short` 必须没有输出。若有未提交修改，先单独提交或妥善保存，不要继续合并。

记录当前版本并更新自有 `main`：

```powershell
git switch main
git pull --ff-only origin main
git fetch upstream --prune --no-tags
```

如果 `pull --ff-only` 失败，说明本地 `main` 与远端分叉。先停下来检查
`git log --oneline --decorate --graph --all -20`，不要在此时重置或强推。

### 3.2 创建本次集成分支和恢复点

```powershell
$stamp = Get-Date -Format 'yyyyMMdd-HHmm'
$integration = "sync/upstream-$stamp"
$backup = "backup/main-before-sync-$stamp"

git branch $backup main
git switch -c $integration

git branch --list $integration
git branch --list $backup
```

`$backup` 是本次合并前的本地恢复点。不要删除它，直到新版本正式发布并验证稳定。

### 3.3 预览上游到底更新了什么

```powershell
git log --oneline --decorate main..upstream/main
git diff --stat main...upstream/main
git diff --name-status main...upstream/main
git rev-parse --short upstream/main
```

如果第一条日志没有输出，说明当前 `main` 已包含上游最新代码，直接删除临时分支即可：

```powershell
git switch main
git branch -d $integration
```

有输出时继续。先阅读官方提交标题和文件名，尤其留意签名、插件保护、发布工作流、
插件 API、资源合同和数据库格式变化。

### 3.4 开始合并，但先不自动提交

```powershell
$upstreamShort = (git rev-parse --short upstream/main).Trim()
$mergeMessage = "chore: sync upstream/main $upstreamShort"
git merge --no-ff --no-commit upstream/main
```

出现冲突时 Git 返回非零是正常现象，不代表合并损坏。先查看状态：

```powershell
git status --short --branch
git diff --name-only --diff-filter=U
```

没有冲突文件时，合并内容已暂存但尚未提交，继续执行第 4 节的验证，再提交。

## 4. 冲突处理

### 4.1 先理解 `ours` 和 `theirs`

当前正在把 `upstream/main` 合入集成分支，因此：

- `ours`／stage 2：`main` 上的自签名 Fork。
- `theirs`／stage 3：`upstream/main` 官方新版。
- base／stage 1：两者最近共同祖先。

查看某个冲突文件的三份内容：

```powershell
$file = '.github/workflows/release.yml'
git diff --cc -- $file
git show ":1:$file"
git show ":2:$file"
git show ":3:$file"
```

查看合并前 Fork 中该文件的版本：

```powershell
git show "${backup}:$file"
```

不要执行 `git checkout --ours .`、`git checkout --theirs .` 或复制整个目录来覆盖冲突。
那会一次性丢掉一批上游修复或 Fork 行为。

### 4.2 没有 Fork 定制的普通业务文件

如果冲突文件不在第 1 节清单中，通常是上游改了业务代码，而本地仅因历史合并出现冲突。
确认没有自己的有效修改后，可以接受上游版本：

```powershell
git restore --source=upstream/main --worktree -- $file
git add -- $file
```

如果 Fork 也曾修改该业务文件，必须手工合并，不能直接采用上游覆盖自己的功能。

### 4.3 Fork 专属的小文件

`supported-ui.json` 应保持：

```json
{
  "mode": "none",
  "reason": "Self-signed releases do not inherit UI packages signed by the upstream certificate."
}
```

若上游试图恢复官方 release 和 sha256 字段，使用合并前 Fork 版本并重新验证：

```powershell
$file = 'tools/plugin-api/supported-ui.json'
git restore "--source=$backup" --worktree -- $file
git add -- $file
```

同样适合保留自己版本的还有纯新增文档和仅由 Fork 维护的说明。每次保留前仍要确认上游没有
加入需要同步到文档的流程变化。

### 4.4 发布工作流冲突

`.github/workflows/release.yml` 是上游更新最频繁的文件之一，不要整体选边。推荐先以官方
新版为基础，再对照备份恢复 Fork 行为：

```powershell
$file = '.github/workflows/release.yml'
git restore --source=upstream/main --worktree -- $file
```

然后从备份和上游分别查看内容，在编辑器中逐项重新加入 Fork 行为：

```powershell
git show "upstream/main:$file"
git show "${backup}:$file"
```

解决 `release.yml` 后必须逐项确认：

1. 文件顶部名称仍是 `Build self-signed fork release`。  
   市场工作流通过这个精确名称监听 `workflow_run`，改名会让自动同步失效。
2. 仍为手动 `workflow_dispatch`，不要恢复官方自动发布或官方站点部署任务。
3. `prepare` 仍拒绝从 `liweidee/Koreplay` 以外的仓库运行。
4. `build` 仍使用 `environment: release` 和四个 `ANDROID_*` Secret。
5. 工具链缺失时仍继续未混淆构建；只有 `KOREPLAY_REQUIRE_OLLVM=1` 才失败。
6. 签名临时文件仍为 PKCS12，并在 `always()` 清理。
7. 发布标题和说明仍标记自签名分支。
8. 默认仍构建 `arm64-v8a,armeabi-v7a`，不要误改成单一 ABI。

上游若新增正常构建、签名、兼容性检查步骤，应接受这些步骤；只恢复上表列出的 Fork 差异。

### 4.5 市场同步工作流冲突

对 `.github/workflows/sync-public-market.yml` 逐项确认：

1. 保留 `workflow_run`，其 `workflows` 必须与当前发布工作流名称完全一致。
2. 保留 `workflow_dispatch` 手动补同步入口。
3. 自动触发任务只在源发布工作流成功时运行；仅验证且没有正式 Release 时由脚本安全跳过。
4. 目标仍是 `liweidee/Koreplay-market` 和仓库级 Secret `KOREPLAY_MARKET_TOKEN`。
5. 同步任务不要添加 `environment: release`，避免把签名 Environment 暴露给市场写入任务。
6. 自动触发时仍传入 `--skip-if-no-release`。
7. 不恢复 SSH 部署密钥、官方站点目标或官方写入令牌。

### 4.6 发布脚本冲突

逐文件检查以下不变量：

- `release-metadata.py`：自动标签必须是 `vX.Y.Z-fork.N`，不是 `build.N`。
- `sync-public-market.py`：只选择正式、非预发布的 `fork.N`；目标仓库归 `liweidee`；
  从 `release.json.signerSha256` 取得该次签名身份；市场已有证书时必须一致；
  自动触发无正式 Release 时正常退出。
- `mobile-release.py`：`release.json` 必须包含本次 `signerSha256`；旧 APK、旧插件和市场
  兼容报告只能按这个自签名身份验证。
- `market-compatibility.py`：不得重新从官方 `assetlinks.json` 取证书。
- `restore-release-baseline.py`：保留 `mode=none` 的提前返回，不能重新请求官方旧 UI。
- `verify-upgrade.py`：不恢复下载官方签名历史插件的逻辑；保留公开 SDK 合同检查。
- `prepare-signing.py`：不得打印 Base64、密码或 keystore 内容，不得放宽 Secret 名称。
- `package-mobile.ps1`：恢复、下载和迁移对象都必须是 `liweidee/Koreplay`。

如果上游更新了发布架构并使旧 Fork 适配不再适用，先停止合并，阅读官方新逻辑和测试，
再设计迁移。不要用删除测试或关闭校验的方式让构建通过。

### 4.7 客户端和市场冲突

`MarketRepository.kt` 必须继续保留默认地址：

```text
https://liweidee.github.io/Koreplay-market/market/catalog.json
```

同时保留“用户明确保存空值后可以禁用市场”的行为。新安装没有配置时才使用默认值。

`AboutDialog.kt` 的项目与市场链接应指向 `liweidee` 仓库，不应恢复到官方下载页。

`Koreplay-market` 是独立仓库，上游代码合并通常不应修改它。只有签名策略、市场字段或
发布协议发生变化时，才另外提交市场仓库修改。

### 4.8 解决冲突后的统一检查

每次手工解决一个文件后执行：

```powershell
git add -- $file
git diff --name-only --diff-filter=U
```

重复到未合并文件列表为空。然后搜索冲突标记：

```powershell
rg -n '^(<<<<<<< |=======$|>>>>>>> )' .github tools app-mobile README.md
```

预期没有输出。再检查空白错误和暂存内容：

```powershell
git diff --check
git diff --cached --check
git diff --cached --stat
```

## 5. 合并后验证

先运行与 Fork 改造直接相关的回归测试：

```powershell
python tools/ci/test-release-metadata.py
python tools/ci/test-release-baseline.py
python tools/ci/test-sync-public-market.py
python tools/ci/test-mobile-release.py
python tools/ci/test-protection.py
python tools/ci/test-plugin-inputs.py
python tools/ci/test-plugin-reuse.py
```

测试若提示缺少 `cryptography`，按 CI 固定版本安装后重跑：

```powershell
python -m pip install 'cryptography==48.0.0'
```

检查关键策略仍然存在：

```powershell
rg -n 'name: Build self-signed fork release' .github/workflows/release.yml
rg -n 'workflow_run:|KOREPLAY_MARKET_TOKEN|--skip-if-no-release' .github/workflows/sync-public-market.yml
rg -n '"mode": "none"' tools/plugin-api/supported-ui.json
rg -n 'liweidee/Koreplay-market/market/catalog.json' app-mobile/src/main/java/com/github/tvbox/osc/mobile/plugins/market/MarketRepository.kt
```

本机没有 Android SDK 时，不必为合并强行在 Windows 上跑 APK 构建；完整原生编译由
GitHub Actions 验证。但上面的发布策略测试必须在本机或等价环境中通过。

全部通过后提交这次合并且不要使用 amend 改掉已有 Fork 提交：

```powershell
git commit -m $mergeMessage
```

确认提交图中同时保留 Fork 历史和上游新提交：

```powershell
git log --oneline --decorate --graph -12
git status --short --branch
```

可先把集成分支推送到 origin 作为远端备份：

```powershell
git push -u origin $integration
```

该分支名不符合发布工作流的 `main` 限制，推送它不会触发正式发布。

## 6. 合入 `main` 并用 Actions 验证

本地测试通过后，将集成分支快进到 `main`：

```powershell
git switch main
git pull --ff-only origin main
git merge --ff-only $integration
git push origin main
```

如果最后一步提示远端已有新提交，立即停止。回到集成分支把最新 `main` 合进来、重新测试，
不要 `git push --force`。

推送后打开：

`https://github.com/liweidee/Koreplay/actions/workflows/release.yml`

先点击 **Run workflow** 做只验证构建：

| 输入 | 值 |
| --- | --- |
| Branch | `main` |
| `tag` | 留空 |
| `prerelease` | 不勾选 |
| `verify_only` | 勾选 |
| `preview_certificate` | 留空 |
| `expected_host_version` | 当前 `app-mobile/build.gradle` 的 `versionName` |
| `guard_abis` | `arm64-v8a,armeabi-v7a` |

注意：当前 `VersionName` 是 `2.0.0`；每次同步上游后查看：

```powershell
rg -n "versionName '" app-mobile/build.gradle
```

验证构建必须成功。它不会创建正式 Release；若当前还没有任何正式 `fork.N`，自动市场同步
会正常跳过。若已有旧正式版，自动同步可能重新检查最新正式版，这是无害的。

## 7. 正式发布与市场同步

验证成功后再次运行同一工作流：

| 输入 | 值 |
| --- | --- |
| `tag` | 留空，自动生成当前应用版本的 `vX.Y.Z-fork.N` |
| `prerelease` | 不勾选 |
| `verify_only` | 不勾选 |
| `preview_certificate` | 留空 |
| `expected_host_version` | 当前应用 `versionName` |
| `guard_abis` | `arm64-v8a,armeabi-v7a` |

成功标准：

1. `prepare`、SDK 检查和 `build` 全部成功。
2. 创建正式 Release，而不是草稿或预发布。
3. 标签是新的 `vX.Y.Z-fork.N`，没有覆盖旧标签。
4. APK 和所有此次变化插件都由同一 `release` 证书签名。
5. `Sync self-signed plugin market` 由 `workflow_run` 自动启动并成功。
6. 市场目录保留旧归档并增加本次变化，`releaseCertificateSha256` 未变化。
7. 从 Release 安装 APK，并从默认自有市场下载已安装插件/界面，确认运行正常。

检查 Actions 列表：

- `Build self-signed fork release`
- `Sync self-signed plugin market`

不要只看到 APK 上传就结束；还必须确认市场自动同步成功，否则默认市场可能仍指向旧组件。

## 8. 失败与回滚

### 合并只在集成分支，尚未合入或推送 `main`

`main` 没动，不需要回滚：

```powershell
git switch main
git branch -D $integration
```

保留 `$backup` 和上游引用，修复后再重新创建集成分支。

### 已推送 `main`，但验证构建失败且尚未正式发布

优先在 `main` 上做修复提交并再次运行 `verify_only`。若必须撤销整个上游同步，merge commit
的第一父提交是原 Fork，第二父提交是上游：

```powershell
$mergeCommit = (git rev-parse HEAD).Trim()
git switch main
git pull --ff-only origin main
git revert -m 1 $mergeCommit
git push origin main
```

不要使用 `git reset --hard` 后强推公共 `main`。

### 已创建正式 Release

已发布版本、标签和市场归档视为不可变：

- 不移动或删除标签。
- 不用相同标签重新上传不同 APK。
- 不删除旧市场条目。
- 不更换或重建发布 keystore。
- 不修改市场已绑定的证书指纹。

发现问题时提交修复，运行新的 `verify_only`，然后发布下一个 `vX.Y.Z-fork.N+1`。

## 9. 发布后清理

确认新版本安装、插件下载和市场目录都正常后，可删除本地临时分支，但保留至少最近一次
恢复点和 Git 历史：

```powershell
git branch -d $integration
```

不要删除：

- `origin/main`
- 已发布的 `v*-fork.*` 标签
- 本地恢复分支（至少保留到稳定版本验证完成）
- 仓库外 `C:\Users\tinyd\Secure\KoreplaySigning` 中的原始密钥与备份

## 10. 每次只需记住的顺序

```text
干净工作区
  → 更新自有 main
  → fetch upstream --no-tags
  → 备份分支 + 集成分支
  → 预览上游变化
  → merge --no-commit
  → 逐文件解决冲突
  → 运行 Fork 发布/市场/签名测试
  → 提交合并
  → 快进 main 并推送
  → Actions verify_only=true
  → 成功后正式发布新的 fork.N
  → 确认自动市场同步
  → 真机安装和插件下载验证
```

最关键的防覆盖原则是：上游代码可以更新，但 `liweidee` 的签名身份、发布目标、市场目标、
证书绑定和 `fork.N` 标签命名空间不能被上游内容替换。
