#!/usr/bin/env python3
"""Fast semantic guard for the self-signed Fork's non-negotiable contracts.

This deliberately checks a small set of externally meaningful invariants rather
than pinning complete file hashes. Upstream code, jobs, steps and dependencies
may change freely as long as these contracts remain true.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[2]
REQUIRED = (
    "app-mobile/src/main/java/com/github/tvbox/osc/mobile/plugins/market/MarketRepository.kt",
    ".github/workflows/release.yml",
    ".github/workflows/sync-public-market.yml",
    ".github/workflows/fork-guard.yml",
    ".githooks/pre-commit",
    "tools/plugin-api/supported-ui.json",
    "tools/ci/release-metadata.py",
    "tools/ci/sync-public-market.py",
    "tools/ci/mobile-release.py",
    "tools/ci/market-compatibility.py",
    "tools/ci/prepare-signing.py",
    "tools/ci/restore-release-baseline.py",
    "tools/ci/verify-upgrade.py",
    "tools/ci/test-release-metadata.py",
    "tools/ci/test-release-baseline.py",
    "tools/ci/test-sync-public-market.py",
    "tools/package-mobile.ps1",
)


class ContractError(Exception):
    pass


def git(*args: str) -> bytes:
    result = subprocess.run(
        ["git", *args],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
    )
    if result.returncode != 0:
        detail = result.stderr.decode("utf-8", "replace").strip()
        raise ContractError(f"git {' '.join(args)} failed: {detail or result.returncode}")
    return result.stdout


def load_contents(staged: bool) -> dict[str, str]:
    contents: dict[str, str] = {}
    for path in REQUIRED:
        try:
            raw = git("show", f":{path}") if staged else (ROOT / path).read_bytes()
        except ContractError as error:
            contents[path] = f"__MISSING__:{error}"
            continue
        try:
            contents[path] = raw.decode("utf-8")
        except UnicodeDecodeError:
            contents[path] = "__INVALID_UTF8__"
    return contents


def changed_paths(staged: bool) -> list[str]:
    if staged:
        raw = git("diff", "--cached", "--name-only", "--diff-filter=ACMR", "-z")
    else:
        raw = git("ls-files", "-z")
    return [item.decode("utf-8", "surrogateescape") for item in raw.split(b"\0") if item]


def has(pattern: str, text: str, flags: int = 0) -> bool:
    return re.search(pattern, text, flags) is not None


def validate(contents: dict[str, str], paths: list[str], staged: bool) -> list[str]:
    errors: list[str] = []

    def require(name: str, pattern: str, message: str, flags: int = 0) -> None:
        text = contents.get(name, "")
        if text.startswith("__MISSING__") or text == "__INVALID_UTF8__":
            errors.append(f"{name}: 文件缺失或编码无效")
        elif not has(pattern, text, flags):
            errors.append(f"{name}: {message}")

    release = ".github/workflows/release.yml"
    require(release, r"(?m)^name:\s*Build self-signed fork release\s*$", "工作流名称被改变")
    require(
        release,
        r'"\$GITHUB_REPOSITORY"\s*!=\s*"liweidee/Koreplay"',
        "必须限制只能从 liweidee/Koreplay 发布",
    )
    require(release, r"koreplay-release\.p12", "临时签名文件必须保持 PKCS12")
    require(
        release,
        r"python3 tools/ci/verify-fork-contract\.py",
        "发布前必须调用 Fork 合同检查",
    )
    require(release, r"if ! dedicated=", "独立工具链标签不存在时不得退出")
    require(release, r"if ! name=", "遍历工具链 Release 时遇到 404 不得退出")
    if has(r"(?m)^\s{2}publish-site:\s*$", contents.get(release, "")):
        errors.append(f"{release}: 不得恢复官方 publish-site 发布任务")
    if has(r"PUBLIC_SITE_REPOSITORY|PUBLIC_SITE_TOKEN|PUBLIC_SITE_DEPLOY_KEY", contents.get(release, "")):
        errors.append(f"{release}: 不得恢复官方站点发布目标或凭据")

    market = ".github/workflows/sync-public-market.yml"
    market_text = contents.get(market, "")
    require(market, r"(?m)^\s{2}workflow_run:\s*$", "必须由发布工作流自动触发市场同步")
    require(
        market,
        r'workflows:\s*\["Build self-signed fork release"\]',
        "workflow_run 必须监听准确的自签名发布工作流名称",
    )
    require(
        market,
        r"MARKET_REPOSITORY:\s*liweidee/Koreplay-market\b",
        "同步目标必须是 liweidee/Koreplay-market",
    )
    require(
        market,
        r"MARKET_TOKEN:\s*\$\{\{\s*secrets\.KOREPLAY_MARKET_TOKEN\s*\}\}",
        "必须使用仓库级 KOREPLAY_MARKET_TOKEN",
    )
    require(market, r"--skip-if-no-release", "自动触发无正式版时必须安全跳过")
    if has(r"(?m)^\s*environment:\s*release\s*$", market_text):
        errors.append(f"{market}: 市场同步任务不得挂 release 签名 Environment")
    if has(r"PUBLIC_SITE_TOKEN|PUBLIC_SITE_DEPLOY_KEY", market_text):
        errors.append(f"{market}: 不得恢复官方站点写入凭据")

    supported = "tools/plugin-api/supported-ui.json"
    try:
        policy = json.loads(contents.get(supported, ""))
    except (TypeError, ValueError):
        errors.append(f"{supported}: 不是有效 JSON")
    else:
        if policy.get("mode") != "none":
            errors.append(f"{supported}: mode 必须保持 none，不能继承官方签名 UI")

    market_repo = (
        "app-mobile/src/main/java/com/github/tvbox/osc/mobile/plugins/market/"
        "MarketRepository.kt"
    )
    require(
        market_repo,
        r'https://liweidee\.github\.io/Koreplay-market/market/catalog\.json',
        "新安装默认市场必须指向自有市场",
    )

    metadata = "tools/ci/release-metadata.py"
    require(metadata, r"next_fork_number", "缺少 fork 发布序号逻辑")
    require(metadata, r"v.*-fork", "发布标签必须使用 fork 命名空间")
    require(metadata, r"liweidee/Koreplay", "自动标签必须限制在自有仓库")

    sync = "tools/ci/sync-public-market.py"
    require(sync, r"fork\.", "市场必须只接受 fork.N 正式标签")
    require(sync, r"releaseCertificateSha256", "市场必须绑定并检查发布证书")
    require(sync, r"def release_signing_pin", "缺少 Release 签名证书读取与校验")
    require(sync, r"def bind_market_certificate", "缺少市场首次证书绑定与轮换拒绝")
    require(sync, r"class NoProductRelease", "缺少自动触发无正式版跳过信号")
    require(sync, r"certificate=pin", "市场扫描必须显式使用 Release 证书")
    require(sync, r"skip-if-no-release", "市场脚本缺少自动无正式版跳过参数")
    require(sync, r"liweidee/Koreplay-market", "市场脚本缺少自有目标仓库")

    local_package = "tools/package-mobile.ps1"
    require(local_package, r'liweidee/Koreplay', "本地打包必须从自有仓库恢复基线")

    signing = "tools/ci/prepare-signing.py"
    require(signing, r"koreplay-release\.p12", "临时签名文件必须保持 PKCS12")

    mobile = "tools/ci/mobile-release.py"
    require(
        mobile,
        r'"signerSha256":\s*protection\["signerSha256"\]',
        "release.json 必须记录本次实际签名证书",
    )
    require(
        mobile,
        r'certificate=protection\["signerSha256"\]',
        "市场兼容报告必须显式使用本次签名证书",
    )
    require(
        mobile,
        r'verify_protection\(old_apk,\s*protection\["signerSha256"\]\)',
        "旧宿主基线必须按本次自有证书验证",
    )

    compatibility = "tools/ci/market-compatibility.py"
    require(
        compatibility,
        r"KOREPLAY_RELEASE_CERT_SHA256",
        "独立市场校验必须从自有环境变量取得证书",
    )
    if "assetlinks.json" in contents.get(compatibility, ""):
        errors.append(f"{compatibility}: 不得重新读取官方 assetlinks.json 证书")
    require(
        compatibility,
        r"def scan_catalog\([^)]*certificate=None",
        "市场扫描必须允许调用者传入本次签名证书",
    )
    require(
        compatibility,
        r"make_report\(host_paths,\s*plugin_paths,\s*certificate=certificate\)",
        "市场扫描必须把自有证书传给兼容报告",
    )

    baseline = "tools/ci/restore-release-baseline.py"
    require(
        baseline,
        r'policy\.get\("mode"\)\s*==\s*"none"[\s\S]{0,80}?return \[\]',
        "mode=none 时必须跳过官方支持 UI",
    )

    upgrade = "tools/ci/verify-upgrade.py"
    require(
        upgrade,
        r'protection\.get\("signerSha256"\)',
        "升级验证必须读取本次自有签名身份",
    )
    if "Koreplay-site" in contents.get(upgrade, "") or "archived_plugins" in contents.get(upgrade, ""):
        errors.append(f"{upgrade}: 不得恢复下载官方签名历史插件")

    test_metadata = "tools/ci/test-release-metadata.py"
    require(test_metadata, r"next_fork_number", "发布标签测试必须覆盖 fork 序号")
    test_baseline = "tools/ci/test-release-baseline.py"
    require(
        test_baseline,
        r"test_fork_does_not_inherit_upstream_signed_ui",
        "基线测试必须覆盖 mode=none",
    )
    test_market = "tools/ci/test-sync-public-market.py"
    require(
        test_market,
        r"test_market_binds_first_certificate_and_rejects_rotation",
        "市场测试必须覆盖证书首次绑定与拒绝轮换",
    )
    require(
        test_market,
        r"test_no_formal_release_has_a_distinct_skip_signal",
        "市场测试必须覆盖自动触发无正式版跳过",
    )

    guard_workflow = ".github/workflows/fork-guard.yml"
    require(
        guard_workflow,
        r"python3 tools/ci/verify-fork-contract\.py",
        "远端 Fork guard 必须运行合同检查",
    )
    require(
        guard_workflow,
        r"python3 tools/ci/test-fork-contract\.py",
        "远端 Fork guard 必须运行门禁正反例测试",
    )
    require(guard_workflow, r"contents:\s*read", "远端 guard 只能具有只读权限")

    hook = ".githooks/pre-commit"
    require(hook, r"verify-fork-contract\.py", "本地提交 hook 必须调用合同检查")
    require(hook, r"--staged", "本地 hook 必须检查暂存区而不是未暂存工作区")
    require(hook, r"exec .*python", "本地 hook 必须将失败状态返回给 git commit")

    sensitive_names = re.compile(
        r"(^|/)(keystore\.properties|.*\.(p12|pfx|jks|keystore))$",
        re.IGNORECASE,
    )
    for path in paths:
        if sensitive_names.search(path):
            errors.append(f"{path}: 禁止提交 keystore、密码属性或证书容器")

    scanned_suffixes = (".yml", ".yaml", ".json", ".kt", ".java", ".py", ".ps1", ".gradle", ".md")
    for path in paths:
        if not path.endswith(scanned_suffixes):
            continue
        try:
            text = (
                git("show", f":{path}").decode("utf-8")
                if staged
                else (ROOT / path).read_text(encoding="utf-8")
            )
        except (ContractError, UnicodeDecodeError, OSError):
            continue
        if re.search(r"(?m)^(<<<<<<< |=======$|>>>>>>> )", text):
            errors.append(f"{path}: 存在未解决的 Git 冲突标记")
        if re.search(
            r"-----BEGIN (?:ENCRYPTED )?PRIVATE KEY-----\r?\n[A-Za-z0-9+/=]{64,}",
            text,
        ):
            errors.append(f"{path}: 检测到私钥内容")

    return errors


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--staged", action="store_true", help="只检查即将提交的暂存区内容")
    args = parser.parse_args()
    try:
        paths = changed_paths(args.staged)
        errors = validate(load_contents(args.staged), paths, args.staged)
    except ContractError as error:
        print(f"Fork contract: FAIL\n- {error}", file=sys.stderr)
        return 2
    if errors:
        print("Fork contract: FAIL", file=sys.stderr)
        for error in errors:
            print(f"- {error}", file=sys.stderr)
        print("如确认是经审核的架构迁移，请同步更新合同脚本、测试和文档；不要使用 --no-verify 静默绕过。", file=sys.stderr)
        return 1
    scope = "staged" if args.staged else "worktree"
    print(f"Fork contract: PASS ({scope}, {len(paths)} changed/tracked paths scanned)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
