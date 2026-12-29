"""Check the public SDK contract against artifacts signed by this fork's key."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import runpy
import zipfile

release = runpy.run_path(str(Path(__file__).with_name("mobile-release.py")))
market = release["load_tool"]("market-compatibility")
verify = market.verifier()
SDK_SHA256 = "1247acf1710eb9276589a4c89362a3b04ebddd9fecf1a852ab761329eb8e0bc1"
def providers(stage, published, plan):
    # Rebuilt copies can export more than the original package users actually keep.
    selected = {}
    with zipfile.ZipFile(stage / plan["apk"]) as archive:
        protection = json.loads(archive.read("assets/koreplay/protection.json"))
    certificate = str(protection.get("signerSha256") or "").lower()
    if len(certificate) != 64 or any(c not in "0123456789abcdef" for c in certificate):
        raise ValueError("Staged APK has no valid release signer")
    host = verify.verify_protection(stage / plan["apk"], certificate)
    for key, entry in plan["plugins"].items():
        identity, abi = key.split("/")
        path = stage / entry["path"]
        if key not in plan["changedPlugins"]:
            version = release["component_versions"](plan["versions"], identity)[abi]
            path = published / release["plugin_filename"](identity, abi, version)
        selected[key] = verify.verify_plugin_package(path, certificate)
    return host, selected


def check_sdk(folder, host, selected):
    snapshot = (folder / "contracts.json").read_bytes()
    if hashlib.sha256(snapshot).hexdigest() != SDK_SHA256:
        raise ValueError("Unexpected SDK contract snapshot")
    sdk = json.loads(snapshot)
    system = host["pluginSystem"]
    if (host["applicationId"] != sdk["host"]["applicationId"] or
            any(system[key] != sdk["host"][key] for key in ("hostApi", "extensionApi"))):
        raise ValueError("Public SDK host identity or API changed")
    public = {s for s in verify.interface_symbols(sdk["providers"]["host"])
              if s.startswith(("C|Lcom/github/tvbox/osc/mobile/extension/",
                               "M|Lcom/github/tvbox/osc/mobile/extension/",
                               "F|Lcom/github/tvbox/osc/mobile/extension/"))}
    missing = public - verify.interface_symbols(system["exports"])
    if not public or missing:
        raise ValueError(f"Public SDK symbols missing: {sorted(missing)[:10]}")
    samples = {p.stem: json.loads(p.read_bytes()) for p in folder.glob("*.json") if p.stem != "contracts"}
    if not {"demo", "ssh", "webpages"} <= samples.keys():
        raise ValueError("Missing public SDK sample contracts")
    for identity, imports in samples.items():
        if not imports.get("host"):
            raise ValueError(f"Empty SDK host imports: {identity}")
        for provider, required in imports.items():
            for abi in host["abis"]:
                offered = system if provider == "host" else selected[f"{provider}/{abi}"]["compatibility"]
                missing = verify.missing_symbols(required, offered["exports"])
                if missing:
                    raise ValueError(f"SDK {identity} -> {provider}/{abi}: {sorted(missing)[:10]}")
    print(f"Checked {len(public)} SDK symbols and DEX imports for {sorted(samples)}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--published", type=Path, required=True)
    args = parser.parse_args()
    plan = release["read_json"](Path("build/mobile-release-plan.json"))
    host, selected = providers(Path(os.environ["RELEASE_OUTPUT_DIR"]), args.published, plan)
    check_sdk(Path("build/sdk-check"), host, selected)
    print("Verified the pinned public SDK contract against this fork's signed packages")


if __name__ == "__main__":
    main()
