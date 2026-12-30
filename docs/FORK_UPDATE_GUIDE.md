# 自签名 Fork 同步上游与 AI 门禁手册

本手册同时面向人工操作者和 AI 助手。目标是把官方更新合入自签名 Fork，同时证明
签名、发布、插件市场和密钥边界没有被覆盖。

## 1. 仓库与发布边界

| 角色 | 仓库 | 默认分支 | 权限 |
| --- | --- | --- | --- |
| 自有 Fork | `https://github.com/liweidee/Koreplay.git` | `main` | 可写 |
| 官方上游 | `https://github.com/ingriddaleusag-dotcom/Koreplay.git` | `main` | 只读 |
| 自有插件市场 | `https://github.com/liweidee/Koreplay-market.git` | `main` | 仅市场同步令牌可写 |

固定规则：

- 合并期间不直接操作 `main`，先在 `sync/upstream-YYYYMMDD-HHmm` 上完成合并和验证。
- 官方代码合并、推送 `main` 都不会自动发布 APK。正式发布必须人工触发。
- 先运行 `verify_only=true`，成功后再人工运行 `verify_only=false`。
- 正式 Release 成功后，市场通过 `workflow_run` 自动同步；也保留手动补同步。
- 自有应用版本跟随官方功能版本；自有 Release 标签只使用 `vX.Y.Z-fork.N`。
- 不覆盖、不移动、不重建已发布标签、市场归档、keystore 和证书绑定。

## 2. 文件保护清单与覆盖后果

### 2.1 Fork 专属文件

这些文件允许吸收上游的通用修复，但其 Fork 行为必须人工合并，禁止用上游整文件覆盖。

| 文件 | 级别 | 必须保留的 Fork 行为 | 被覆盖后的后果 |
| --- | --- | --- | --- |
| `.github/workflows/release.yml` | P0 | 工作流名 `Build self-signed fork release`；仅 `liweidee/Koreplay` 可发布；签名前调用合同；PKCS12 临时文件；可选工具链缺失时继续；无官方站点部署 | 可能向官方目标发布、首次构建 404、标签规则失效或市场无法自动触发 |
| `.github/workflows/sync-public-market.yml` | P0 | `workflow_run` 监听发布工作流；目标 `liweidee/Koreplay-market`；仓库级 `KOREPLAY_MARKET_TOKEN`；无正式版时跳过；不挂签名 Environment | 市场不再同步、写错仓库、令牌缺失，或签名 Environment 权限扩大 |
| `.github/workflows/fork-guard.yml` | P1 | 在 PR、推送和手动触发时只读运行合同与正反例测试 | 绕过本地 hook 的远端错误不再可见 |
| `.githooks/pre-commit` | P0 | 固定校验器哈希、跨平台选择 Python、只检查暂存区 | 本地提交失去自动防线 |
| `tools/ci/verify-fork-contract.py` | P0 | Fork 特有的发布/市场边界、CI 适配语义和敏感文件合同 | 自动门禁失去判定依据或放过关键覆盖 |
| `tools/ci/test-fork-contract.py` | P1 | 正向兼容扩展通过、关键覆盖被拒绝的反例测试 | 无法发现门禁误放行或过度拦截 |
| `tools/ci/test-release-metadata.py`、`test-release-baseline.py`、`test-sync-public-market.py` | P1 | 只保护 Fork 新增的 `fork.N`、`mode=none`、证书绑定和自动跳过测试，不锁定官方测试 | Fork 行为失去现有回归保护 |
| `tools/ci/release-metadata.py` | P0 | 生成且只接受 `vX.Y.Z-fork.N` | 可能生成官方 `build.N` 标签、标签碰撞或错误版本被发布 |
| `tools/ci/sync-public-market.py` | P0 | 只同步正式 `fork.N`；自有仓库；按 Release 的 `signerSha256` 验证；市场证书首次绑定后禁止轮换；自动无正式版时安全跳过 | 混入官方/其他证书插件，或错写官方市场 |
| `tools/ci/mobile-release.py` | P0 | `release.json` 记录本次 `signerSha256`；旧基线与兼容报告按该证书验证 | 市场无法确认签名链，旧包可能被错误复用 |
| `tools/ci/market-compatibility.py` | P0 | 不读取官方 `assetlinks.json`；证书由调用者或自有环境变量提供 | 用官方证书校验自有包，发布或市场同步必然错误失败 |
| `tools/ci/prepare-signing.py` | P1 | Fork 改为生成 `koreplay-release.p12`，与发布清理路径一致 | 与工作流清理路径不一致或回退到旧临时文件名 |
| `tools/ci/restore-release-baseline.py` | P0 | 支持 `supported-ui.json` 的 `mode=none`，不请求官方旧 UI | 首次或自有发布 404，或尝试复用官方签名 UI |
| `tools/plugin-api/supported-ui.json` | P0 | 保持 `{"mode":"none","reason":"..."}` | 官方旧 UI 被当作自有兼容基线，发布失败或组件混签 |
| `tools/ci/verify-upgrade.py` | P1 | 只改掉官方历史插件继承；升级验证改读本次自有签名身份 | 恢复官方签名历史插件下载或误用官方证书 |
| `tools/package-mobile.ps1` | P1 | 本地基线和下载源均为 `liweidee/Koreplay` | 本地打包拉取官方包，签名不一致 |
| `app-mobile/.../plugins/market/MarketRepository.kt` | P1 | 新安装默认 `https://liweidee.github.io/Koreplay-market/market/catalog.json`；显式清空仍可禁用 | 新用户连到官方市场，下载到无法验证的官方插件 |
| `app-mobile/.../ui/settings/AboutDialog.kt` | P2 | 项目和市场链接指向 `liweidee` | 用户被导向官方安装包或错误支持渠道 |
| `.gitignore` | P1 | 忽略 `*.jks`、`*.keystore`、`*.p12`、`*.pfx`、`keystore.properties`；放行 Fork 文档 | 私钥或密码文件误提交风险上升 |
| `.gitattributes` | P2 | 保持 `.githooks/*` 为 LF，确保 Windows/macOS 都能执行 hook | hook 在 macOS 上可能因 CRLF 失效 |
| `README.md` | P2 | 自签名提示、自有下载和默认市场说明 | 用户误装官方版本或把自签名问题报到官方项目 |
| `docs/FORK_RELEASE.md` | P2 | 自有签名、Secret、Pages、发布步骤 | 运维步骤丢失，可能误改密钥或 Secret |
| `docs/FORK_UPDATE_GUIDE.md` | P2 | 本手册 | 后续同步失去门禁和恢复流程 |

`supported-ui.json` 只决定升级验证是否继承官方证书签名的旧 UI 包，不是 APK 预装插件清单。
保留 `mode=none` 仅表示自有证书不继承官方旧 UI；未来自建预装策略属于新的产品配置，
Fork 合同不会锁死它，只有主动把预装配置改造成 Fork 差异时才增加对应断言。

### 2.2 仓库外不可变对象

| 对象 | 禁止规则 | 后果 |
| --- | --- | --- |
| 签名 keystore、四个 `ANDROID_*` Secret | 不生成、不替换、不输出、不提交 | 已发布 APK 和插件全部无法正常升级 |
| 市场目录 `releaseCertificateSha256` | 首次绑定后不修改 | 市场拒绝后续同步，或客户端无法安装插件 |
| 已发布 `v*-fork.*` 标签与市场 `packages/` | 不移动、不删除、不覆盖资产 | 升级链和兼容历史被破坏 |

`applicationId`、namespace、scheme、签名 Base64 严格性、权限位和官方 Secret
处理逻辑属于官方既有实现，不在 Fork 合同中重复检查。只有将来主动把它们改造成 Fork
差异时，才同步扩展合同和测试。

### 2.3 通常接受上游的文件

普通业务代码、UI、数据库迁移、字幕、推荐、设置搜索、插件 API 的普通修复，以及
`core/`、`third_party/` 和正常测试默认接受上游。涉及签名、插件加密、资源合同、
`hostApi`、数据库破坏性迁移时，即使文件不在上表，也必须停下来专项审查。

## 3. AI 门禁

AI 在报告“同步完成”前必须按顺序给出证据。任一 P0 检查缺失即结论为 `FAIL`，不得用
“看起来没问题”代替命令结果。

### 本地自动合同门禁

仓库提供轻量脚本 `tools/ci/verify-fork-contract.py` 和 `.githooks/pre-commit`。每个克隆
只需启用一次本地 hooks 路径，不改变 `git add / git commit / git push` 的原操作方式：

```text
git config core.hooksPath .githooks && git update-index --chmod=+x .githooks/pre-commit
```

之后执行 `git commit` 时，hook 自动检查**即将进入提交的暂存区内容**。它检查语义不变量，
不锁定整文件哈希，因此官方增加 job、步骤、依赖、业务代码或兼容重构可以通过；只有破坏
`fork.N`、自有市场、自有证书链、可选工具链修复等 Fork 差异时才失败。提交前也可手动运行
`python tools/ci/verify-fork-contract.py`（Windows）或
`python3 tools/ci/verify-fork-contract.py`（macOS）。
hook 在启动校验器前还会核对 `verify-fork-contract.py` 的规范化 SHA-256，防止校验器
本身被静默替换；经审查要修改合同时，必须同时运行正反例测试并更新 hook 中的哈希。

发布工作流的 `prepare` 在读取 Release 元数据前自动调用同一脚本；独立的
`Fork contract guard` 工作流也会在 PR、推送 `main` 和手动触发时以只读权限检查。
仍不需要配置 PR 或 GitHub Ruleset，正常的人工验证、正式发布步骤不变。本地门禁用于
尽早阻止误提交，远端两层用于发现绕过或漏检，均不替代下方 A–E 完整门禁。

### Gate A：合并前

必须记录：

- 当前日期、工作目录、当前分支、`git status --porcelain` 必须为空。
- `origin/main`、`upstream/main`、合并前 `main` 的完整或短 SHA。
- 已创建 `backup/main-before-sync-*` 和 `sync/upstream-*`。
- `git log --oneline main..upstream/main` 的官方提交数量。
- `git diff --name-status main...upstream/main` 是否触及 2.1 中的文件。
- 本机未提交文档或改动已先提交，或用明确命名的 stash 保存。

### Gate B：合并与冲突

必须记录：

- 合并命令退出状态，以及是否有冲突文件。
- 对每个冲突文件采用 `manual`、`ours` 或 `theirs-full` 的哪种策略及理由。
- 对 P0 文件禁止不加审查地 `theirs-full`。
- `git diff --name-only --diff-filter=U` 为空。
- 全仓库相关源码中不存在冲突标记。
- 本地合同门禁已输出 `Fork contract: PASS`。

### Gate C：工程验证

下列测试全部退出 0，并记录每项测试输出的测试数量：

```text
tools/ci/test-release-metadata.py
tools/ci/test-release-baseline.py
tools/ci/test-sync-public-market.py
tools/ci/test-mobile-release.py
tools/ci/test-protection.py
tools/ci/test-plugin-inputs.py
tools/ci/test-plugin-reuse.py
```

本机没有 Android SDK 时，不能声称 Kotlin/原生编译已通过；它属于 Gate E 的 CI 验证。

### Gate D：策略与差异

必须证明：

```text
release.yml 名称仍为 Build self-signed fork release
sync-public-market.yml 仍监听该名称并保留自有目标与跳过逻辑
发布标签仍只接受 fork.N
market 目标仍为 liweidee/Koreplay-market
证书仍来自 Release 的 signerSha256 或显式自有证书
supported-ui.json 仍为 mode=none
客户端默认市场仍为 liweidee 市场
密钥文件没有进入工作区或暂存区
```

还要比较 `git diff --name-status upstream/main..HEAD`。正常情况下只应出现 2.1 清单；
若某普通业务文件因人工解决冲突而仍与上游不同，必须把它写入验收记录的 `resolution`，
否则 Gate D 失败。

### Gate E：远端验证

推送后必须完成：

1. 人工运行 `verify_only=true`，全部 job 成功，工作流不创建正式 Release。
2. 人工运行 `verify_only=false`、`prerelease=false`，生成新 `vX.Y.Z-fork.N`。
3. `Sync self-signed plugin market` 自动成功，证书绑定未变化。
4. Release 安装、启动、UI/插件下载和至少一项官方新功能真机正常。

### AI 验收记录模板

AI 应在交付中填写，而不是只回复“已完成”：

```yaml
sync_date: YYYY-MM-DD
workdir: /absolute/path/to/Koreplay
previous_main: <sha>
upstream_before: <sha>
upstream_after: <sha>
merge_commit: <sha-or-not-created>
backup_branch: backup/main-before-sync-<stamp>
integration_branch: sync/upstream-<stamp>
upstream_commits: <count>
conflicts: []
fork_files_touched_by_upstream: []
resolution:
  - file: <path>
    strategy: manual | ours | theirs-full
    reason: <reason>
tests:
  - name: test-release-metadata
    exit_code: 0
    count: <n>
policy_checks:
  fork_contract: pass
  workflow_name: pass
  fork_tags: pass
  own_market: pass
  signer_binding: pass
  supported_ui_none: pass
  no_secret_files: pass
ci:
  verify_run_url: <url-or-pending>
  formal_release: <tag-or-pending>
  market_sync: <run-url-or-pending>
decision: PASS | BLOCKED
remaining_actions: []
```

## 4. 开始前准备

需要 Git、Python 3、`rg`；Windows 推荐 PowerShell 7 的 `pwsh`。macOS 命令使用系统 `zsh`。
以下 Git 单行命令可在两种终端直接使用；`&&` 表示前一步失败时不执行后一步。PowerShell
多行块全部以 `. {` 开头，完整粘贴到最后的 `}` 才会提交执行，块内变量会保留到后续命令。

以下所有 Git 命令在 macOS `zsh` 和 Windows PowerShell 7 中写法相同。先进入本机仓库：

```text
cd /path/to/Koreplay
```

Windows 当前机器可直接使用：

```powershell
Set-Location 'C:\Users\tinyd\Desktop\Koreplay'
```

### 4.1 一次性配置只读 upstream

当前工作区已经配置。换新电脑时执行对应系统代码块即可；原有配置可重复执行。

macOS：

```zsh
if git remote | grep -qx upstream; then git remote set-url upstream 'https://github.com/ingriddaleusag-dotcom/Koreplay.git'; else git remote add upstream 'https://github.com/ingriddaleusag-dotcom/Koreplay.git'; fi && git remote set-url --push upstream 'no-push://disabled' && git remote -v
```

Windows PowerShell 7：

```powershell
. {
    $ErrorActionPreference = 'Stop'
    if (git remote | Where-Object { $_ -eq 'upstream' }) {
        git remote set-url upstream 'https://github.com/ingriddaleusag-dotcom/Koreplay.git'
    } else {
        git remote add upstream 'https://github.com/ingriddaleusag-dotcom/Koreplay.git'
    }
    if ($LASTEXITCODE -ne 0) { throw '配置 upstream 失败' }
    git remote set-url --push upstream 'no-push://disabled'
    if ($LASTEXITCODE -ne 0) { throw '禁用 upstream push 失败' }
    git remote -v
}
```

正确状态是 `origin` 指向 `liweidee/Koreplay`，`upstream` 的 fetch 指向官方仓库，
push 为 `no-push://disabled`。

### 4.2 确认干净并更新引用

```text
git status --short --branch
git switch main && git pull --ff-only origin main && git fetch upstream --prune --no-tags
```

第一条命令的输出除分支行外必须为空。若 `pull --ff-only` 失败，停止并检查分叉，禁止强推。

配置 `main` 的合并前备份名和集成分支名：

macOS：

```zsh
stamp=$(date +%Y%m%d-%H%M) && integration="sync/upstream-$stamp" && backup="backup/main-before-sync-$stamp" && printf '%s\n%s\n' "$backup" "$integration"
```

Windows PowerShell 7：

```powershell
. {
    $ErrorActionPreference = 'Stop'
    $stamp = Get-Date -Format 'yyyyMMdd-HHmm'
    $integration = "sync/upstream-$stamp"
    $backup = "backup/main-before-sync-$stamp"
    Write-Output $backup
    Write-Output $integration
}
```

创建两个分支并预览上游：

```text
git branch "$backup" main && git switch -c "$integration"
git log --oneline --decorate main..upstream/main
git diff --stat main...upstream/main
git diff --name-status main...upstream/main
```

若第一行 Git 日志为空，表示已包含上游最新代码；切回 `main` 后删除空的集成分支即可，
不要继续制造空合并。

## 5. 合并与冲突处理

### 5.1 开始不提交的合并

```text
git merge --no-ff --no-commit upstream/main
```

无冲突时退出码为 0，有冲突时通常为 1；两者都可能已经正确进入 `MERGE_HEAD` 状态。
立即检查：

```text
git status --short --branch
git diff --name-only --diff-filter=U
```

### 5.2 查看冲突来源

以下以发布工作流为例；其他文件替换路径即可。此命令在合并冲突状态下使用：

```text
git diff --cc -- .github/workflows/release.yml
git show ':1:.github/workflows/release.yml'
git show ':2:.github/workflows/release.yml'
git show ':3:.github/workflows/release.yml'
git show "${backup}:.github/workflows/release.yml"
```

含义：

- stage 1：共同祖先。
- stage 2 / `ours`：合并前的自签名 Fork。
- stage 3 / `theirs`：`upstream/main` 官方新版。
- 备份分支：本次合并前完整的 Fork 版本。

不要批量执行 `--ours .` 或 `--theirs .`。

### 5.3 选择处理策略

| 情况 | 策略 | 命令示例 |
| --- | --- | --- |
| 普通业务文件且没有 Fork 定制 | 接受上游 | `git restore --source=upstream/main --worktree -- core/src/main/java/...` |
| P0 文件或曾修改的业务文件 | 人工合并 | 以官方新版为基础，对照备份恢复 Fork 行为，再运行测试 |
| 纯 Fork 策略文件，如 `supported-ui.json` | 保留备份 | `git restore "--source=$backup" --worktree -- tools/plugin-api/supported-ui.json` |

手工解决后逐文件暂存：

```text
git add -- .github/workflows/release.yml
```

P0 文件处理要点：

- `release.yml`：从上游新版开始能吸收正常构建改进，但必须恢复 2.1 表中全部自签名行为。
  工作流名称若改，必须同步修改市场工作流的 `workflow_run.workflows`。
- `sync-public-market.yml`：不增加 `environment: release`，不放宽令牌，不恢复官方目标。
- `release-metadata.py`、`sync-public-market.py`：保留 `fork.N`、自有仓库、证书来源和
  首次绑定策略；上游新增验证可以接受，但必须补测试。
- `prepare-signing.py`：只守住 Fork 的 `koreplay-release.p12`；Secret 清单、Base64 和
  权限位等官方逻辑由上游测试自行维护。
- `restore-release-baseline.py` / `supported-ui.json`：不得恢复下载官方旧 UI 的路径。
- `mobile-release.py` / `market-compatibility.py` / `verify-upgrade.py`：不得重新使用
  官方 `assetlinks.json` 证书或官方历史插件作为自有兼容基线。

## 6. 合并后验证

### 6.1 冲突与补丁格式

```text
git diff --name-only --diff-filter=U
git diff --cached --check
git diff --cached --stat
```

第一条必须为空。再检查源码和配置没有冲突标记：

macOS：

```zsh
if rg -n '^(<<<<<<< |=======$|>>>>>>> )' .github tools app-mobile README.md; then echo 'conflict markers found'; false; else echo 'no conflict markers'; fi
```

Windows PowerShell 7：

```powershell
. {
    rg -n '^(<<<<<<< |=======$|>>>>>>> )' .github tools app-mobile README.md
    if ($LASTEXITCODE -eq 0) { throw '发现冲突标记' }
    if ($LASTEXITCODE -ne 1) { throw "rg 异常，exit=$LASTEXITCODE" }
    Write-Output '未发现冲突标记'
}
```

### 6.2 发布与签名回归

先确保 Python 有 CI 固定依赖：

```text
python3 -m pip install 'cryptography==48.0.0'
```

Windows 如 `python3` 不存在，将本条及下方命令的 `python3` 换成 `python`。

macOS：

```zsh
run_fork_tests() {
    setopt localoptions ERR_EXIT
    local test
    for test in tools/ci/test-release-metadata.py tools/ci/test-release-baseline.py tools/ci/test-sync-public-market.py tools/ci/test-mobile-release.py tools/ci/test-protection.py tools/ci/test-plugin-inputs.py tools/ci/test-plugin-reuse.py; do
        python3 "$test"
    done
}
run_fork_tests
```

Windows PowerShell 7：

```powershell
. {
    $ErrorActionPreference = 'Stop'
    $tests = @(
        'tools/ci/test-release-metadata.py'
        'tools/ci/test-release-baseline.py'
        'tools/ci/test-sync-public-market.py'
        'tools/ci/test-mobile-release.py'
        'tools/ci/test-protection.py'
        'tools/ci/test-plugin-inputs.py'
        'tools/ci/test-plugin-reuse.py'
    )
    foreach ($test in $tests) {
        python $test
        if ($LASTEXITCODE -ne 0) { throw "测试失败：$test" }
    }
}
```

### 6.3 关键策略断言

```text
rg -n 'name: Build self-signed fork release' .github/workflows/release.yml
rg -n 'workflow_run:|KOREPLAY_MARKET_TOKEN|--skip-if-no-release' .github/workflows/sync-public-market.yml
rg -n '"mode": "none"' tools/plugin-api/supported-ui.json
rg -n 'liweidee/Koreplay-market/market/catalog.json' app-mobile
rg -n 'v.*fork' tools/ci/release-metadata.py tools/ci/sync-public-market.py
git diff --name-status upstream/main..HEAD
```

最后一条通常只应列出预期的 Fork 文件。若含人工保留差异的普通业务文件，必须已在 AI
验收记录中逐项说明；任何 P0 文件缺失或出现未解释差异，停止提交。

## 7. 提交并进入 CI 门禁

确认验证通过后提交合并：

```text
git commit -m "chore: sync upstream/main"
```

可选先备份集成分支：

```text
git push -u origin "$integration"
```

集成分支不是 `main`，不会触发发布。确认无误后快进 `main` 并推送：

```text
git switch main && git pull --ff-only origin main && git merge --ff-only "$integration" && git push origin main
```

随后只在 GitHub Actions 页面人工操作：

| 阶段 | 工作流 | 关键输入 | 通过标准 |
| --- | --- | --- | --- |
| 只验证 | `Build self-signed fork release` | `verify_only=true`、`prerelease=false`、`expected_host_version=2.0.0`、双 ABI | 全部 job 成功，不产生正式 Release |
| 正式发布 | 同一工作流 | `verify_only=false`、`prerelease=false`、标签留空 | 产生新的 `v2.0.0-fork.2`（或当前上游版本对应 `fork.N`） |
| 市场同步 | `Sync self-signed plugin market` | 自动触发；失败时可手动指定标签 | 市场提交更新，证书绑定不变 |

当前应用 `versionName=2.0.0`。以后同步后先检查：

```text
rg -n "versionName '" app-mobile/build.gradle
```

不要手动指定与当前版本不匹配的 tag。

## 8. 失败与回滚

- 仅在集成分支失败：`main` 未动，切回 `main` 并保留备份分支，修复后重新创建集成。
- `main` 已推送但尚未正式发布：优先新增修复提交；必须整体撤销时使用
  `git revert --no-edit -m 1 <merge-commit>`，解决冲突并验证后正常推送。
- 已创建正式 Release：标签、资产、市场归档和证书均为不可变。修复后发布下一个
  `fork.N+1`，不得删除重建同标签，不得换 keystore。
- 市场同步失败：正式 Release 保留；修复 `KOREPLAY_MARKET_TOKEN`、权限或临时网络问题后
  重新手动运行同步，不要删除已发布 Release。

## 9. 最终速查顺序

```text
Gate A 工作区干净、备份、集成分支、预览官方差异
  → Gate B 不提交合并、逐文件解决、无冲突标记
  → Gate C 七组工程测试
  → Gate D Fork 策略断言与差异清单
  → 提交并推送集成分支 / 快进 main
  → Gate E Actions verify_only
  → 人工正式发布 fork.N
  → 自动市场同步与真机验收
  → AI 填写验收记录
```
