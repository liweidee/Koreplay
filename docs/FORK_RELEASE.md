# 自签名构建与发布

本仓库只发布 `liweidee/Koreplay` 自签名版本。官方代码更新仍从
`ingriddaleusag-dotcom/Koreplay` 合并，签名、发布和插件市场都属于本仓库自己的渠道。
合入上游与解决冲突的完整步骤见[自签名 Fork 同步上游操作手册](FORK_UPDATE_GUIDE.md)。

## 固定边界

- 保留 `applicationId=com.koreplay.mobile`、Gradle namespace 与 `koreplay` 深链 scheme。
- 构建 ARM64 与 ARMv7，不预装插件；界面、运行时和扩展都从自有市场按需安装。
- 应用版本跟随官方功能基线；本仓库自动生成 `vX.Y.Z-fork.N` 标签，不复用官方的
  `vX.Y.Z-build.N` 命名空间。
- 所有 APK 与 `.koreplugin` 必须使用同一把自有 RSA 发布密钥。不能混入官方构建、
  官方插件或鲸落插件。
- 自签名版与官方版互斥安装。切换安装渠道前需要备份数据并卸载原应用。

## 当前发布身份

首个生产发布密钥已于本地生成，公开证书 SHA-256 指纹为：

```text
3effafae0fe29bd7b6cade89032f9eac94576a5ee73f176ff52570787e5bf76d
```

别名固定为 `release`，算法为 RSA 4096，有效期 10950 天。私钥只保存在仓库外的受保护目录
及其离线加密备份中，不在本仓库、GitHub Secret 之外的服务或 Release 产物内。
首次市场同步成功后，同一指纹还会写入市场目录的 `releaseCertificateSha256`。

## 1. 生成发布密钥

在仓库外创建安全目录。使用 JDK 21 的 `keytool`，命令不直接填写密码，由终端交互提示输入：

```powershell
$keytool = 'C:\Users\tinyd\Desktop\jdk-21.0.13.1+2\bin\keytool.exe'
& $keytool -genkeypair -v `
  -keystore 'C:\Users\tinyd\Secure\liweidee-koreplay-release.p12' `
  -storetype PKCS12 `
  -alias release `
  -keyalg RSA -keysize 4096 -sigalg SHA256withRSA `
  -validity 10950 `
  -dname 'CN=liweidee release, O=liweidee, C=CN'
```

PKCS12 的密钥密码与存储密码应设成相同值。生成后验证别名并记录公开的 SHA-256 证书指纹：

```powershell
& $keytool -list -v `
  -keystore 'C:\Users\tinyd\Secure\liweidee-koreplay-release.p12' `
  -alias release
```

原始 `.p12` 和密码至少保留一份离线或加密备份。GitHub Secret 不能重新下载，丢失密钥后
无法给已安装用户正常升级。不要提交 keystore、密码、Base64 文本或 `keystore.properties`。

## 2. 配置 GitHub 签名 Secret

在 `liweidee/Koreplay` 创建名为 `release` 的 Environment，将 Deployment branches 限制为
`main`，在该 Environment 下添加：

| Secret | 值 |
| --- | --- |
| `ANDROID_KEYSTORE_BASE64` | 整个 `.p12` 文件的标准无换行 Base64 |
| `ANDROID_KEYSTORE_PASSWORD` | keystore 密码 |
| `ANDROID_KEY_ALIAS` | `release` |
| `ANDROID_KEY_PASSWORD` | 密钥密码 |

可把 `.p12` 转入剪贴板后粘贴到 GitHub Secret：

```powershell
$releaseKeyBytes = [IO.File]::ReadAllBytes(
  'C:\Users\tinyd\Secure\liweidee-koreplay-release.p12'
)
[Convert]::ToBase64String($releaseKeyBytes) | Set-Clipboard
$releaseKeyBytes = $null
```

粘贴后清空剪贴板。CI 会在临时目录生成权限受限的 PKCS12 文件，并在任务结束时无论成功
失败都删除临时 keystore 与 `keystore.properties`。

## 3. 配置市场写入权限与 Pages

在 `liweidee/Koreplay-market` 的 Settings → Pages 中启用从 `main` 分支根目录发布。
市场地址为：

```text
https://liweidee.github.io/Koreplay-market/market/catalog.json
```

创建一个仅能访问 `liweidee/Koreplay-market`、仅具有 `Contents: Read and write` 权限的
Fine-grained personal access token，并在 `liweidee/Koreplay` 的 Actions Secrets 中保存为
`KOREPLAY_MARKET_TOKEN`。该令牌只供“Sync self-signed plugin market”工作流写入市场仓库，
不要放进签名 Environment。

## 4. 验证与发布

1. 在 Actions 中手动运行 `Build self-signed fork release`，勾选 `verify_only`。
   验证构建不创建 Release，也不会跳过签名检查；如需取回设备测试包，可另行提供
   `preview_certificate` 并用对应私钥解密工作流的加密预览产物。
2. 再手动运行同一工作流，保持 `verify_only=false` 和 `prerelease=false`。留空标签时，
   首次正式发布自动使用 `v2.0.0-fork.1`；同一应用版本后续依次为 `fork.2`、`fork.3`。
   从该 Release 下载 APK，在设备上确认自有指纹、双架构组件、首次安装与升级。
3. 正式 Release 成功后，`Sync self-signed plugin market` 会自动运行；也可手动指定标签。
   脚本只接受非草稿、非预发布的 `vX.Y.Z-fork.N`，核验成功构建记录和 Release 自带签名身份，
   再归档包并更新市场。仅验证构建成功且尚无正式 Release 时，自动同步会正常跳过。

首次自有签名发布没有旧基线，会包含本体和全部插件；后续只发布实际变化且兼容的组件。
应用版本跟随上游，但插件、ABI、组件版本和 `hostApi` 仍由发布工具独立管理。
首次市场同步会把公开证书 SHA-256 写入目录；后续同步拒绝不同证书，更换发布密钥必须按
新应用生态显式迁移，不能覆盖日常发布流程。
