#!/usr/bin/env python3
"""Fingerprint the package closure of each reusable T5 build stage."""
import hashlib
import json
import os
from pathlib import Path
import subprocess

temp = Path(os.environ["RUNNER_TEMP"])
profile = os.environ["PROFILE"]
plans = {
    "sdk": ["toolchain"],
    "llvm": ["llvm:host"],
    "runtime": ["libdovi"],
    "cec": ["libcec"],
    "kodi": ["kodi"],
    "firmware": ["image"],
}
metadata = subprocess.check_output(["./scripts/pkgjson"])
tracked = {}
for entry in subprocess.check_output(["git", "ls-tree", "-r", "HEAD"]).splitlines():
    info, name = entry.split(b"\t", 1)
    tracked[name.decode()] = info
roots = {path.removesuffix("/package.mk") for path in tracked if path.endswith("/package.mk")}


def owner(path):
    parts = path.split("/")
    if "patches" in parts[:-1] and "packages" not in parts:
        return parts[parts.index("patches") + 1]
    for parent in Path(path).parents:
        if str(parent) in roots:
            return parent.name
    return None


common = {"tools/p3i-env.sh", "tools/p3i-runner.sh", "tools/p3i-sources.sh",
          "tools/p3i-stage.sh", "tools/p3i-trim.sh", "tools/p3i-plan.py"}
inputs = [(name, owner(name)) for name in tracked
          if name.startswith(("config/", "distributions/", "packages/", "projects/", "scripts/"))
          or name in common or name == "Makefile"]
hashes = {}
inherited = set()
for stage, goals in plans.items():
    path = temp / (stage + ".json")
    with (temp / (stage + ".txt")).open("wb") as report:
        subprocess.run(["./scripts/genbuildplan.py", "--with-json", path, "--build", *goals],
                       input=metadata, stdout=report, check=True)
    rows = json.loads(path.read_text())
    names = {p.split(":")[0] for row in rows for p in [row["name"], *row["unpacks"]]}
    if stage == "firmware" and not {"libcec", "libdovi", "kodi", "linux"} <= names:
        raise SystemExit("Missing required packages from the image plan")
    if stage == "cec":
        names |= sdk_names
    else:
        inherited |= names
        names = inherited
    digest = hashlib.sha256(b"noble-x64-armv8a-hardfloat-v1")
    for name, package in inputs:
        if package is None or package in names:
            digest.update(name.encode() + b"\0" + tracked[name])
    if stage in ("kodi", "firmware"):
        digest.update(tracked["tools/p3i-extras.sh"])
    if stage == "sdk":
        sdk_names = names.copy()
    hashes[stage] = digest.hexdigest()[:32]
    print(stage, len(rows), hashes[stage])

selected = profile if profile in ("cec", "kodi") else "firmware"
(temp / "plan.json").write_bytes((temp / (selected + ".json")).read_bytes())
with open(os.environ["GITHUB_OUTPUT"], "a") as out:
    print("keys=" + json.dumps(hashes, separators=(",", ":")), file=out)
    print("matrix=" + json.dumps(["t5", "vsdb"] if profile == "both" else [profile]), file=out)
