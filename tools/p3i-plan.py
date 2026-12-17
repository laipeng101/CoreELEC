#!/usr/bin/env python3
"""Derive parallel build frontiers and checkpoint keys from T5 package metadata."""
import hashlib
import json
import os
from pathlib import Path
import subprocess

temp = Path(os.environ["RUNNER_TEMP"])
profile = os.environ["PROFILE"]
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


def plan(stage, *goals):
    path = temp / (stage + ".json")
    with (temp / (stage + ".txt")).open("wb") as report:
        subprocess.run(["./scripts/genbuildplan.py", "--with-json", path, "--build", *goals],
                       input=metadata, stdout=report, check=True)
    return {row["name"]: row for row in json.loads(path.read_text())}


plans = {k: plan(k, target) for k, target in {
    "host": "toolchain:host", "sdk": "toolchain", "llvm": "llvm:host",
    "runtime": "libdovi", "cec": "libcec", "kodi": "kodi", "firmware": "image",
}.items()}
plans["rust"] = {k: row for k, row in plans["runtime"].items() if k != "libdovi:target"}
if plans["rust"].keys() - plans["sdk"].keys() - plans["llvm"].keys() != {
    "rust:host", "cargo:host", "cargo-c:host"
}:
    raise SystemExit("Review incremental Rust toolchain contents")
image = plans["firmware"]
if {k for k, row in image.items() if "libcec:target" in row["wants"]} != {"kodi:target"}:
    raise SystemExit("Review downstream consumers before reusing CEC-independent trees")
if set(plans["cec"]["libcec:target"]["wants"]) != {"systemd:target", "swig:host", "toolchain:target"}:
    raise SystemExit("Review libCEC build kit dependencies")
required = {"libcec:target", "libdovi:target", "kodi:target", "linux:target"}
if not required <= image.keys():
    raise SystemExit("Missing required packages from the image plan")
if plans["llvm"].keys() - plans["host"].keys() != {"llvm:host"}:
    raise SystemExit("Review LLVM host dependencies before exporting its files")
# Build only the independent side of the graph. Exclude all transitive users
# of LLVM and libdovi, and all kernel modules outside Kodi's own dependencies.
selected = "firmware"
nodes = plans[selected]
blocked = {"llvm:host", "libdovi:target", "kodi:target", "linux:target"}
while True:
    more = {k for k, row in nodes.items() if blocked.intersection(row["wants"])}
    if more <= blocked:
        break
    blocked |= more
ready = nodes.keys() - blocked
ready |= plans["kodi"].keys() - plans["runtime"].keys() - {"kodi:target"}
ready |= plans["sdk"].keys()
wanted = {p for k in ready for p in nodes[k]["wants"]}
goals = sorted(ready - wanted)
plans["platform"] = plan("platform", *goals)
if plans["platform"].keys() != ready or blocked.intersection(ready) - plans["kodi"].keys():
    raise SystemExit("Platform dependency frontier changed")
(temp / "goals").write_text("\n".join(goals) + "\n")
print("Platform roots:", " ".join(goals))

# Include paths used by CoreELEC's calculate_stamp even when the package
# is not a direct build dependency (notably the kernel and initramfs).
names = {stage: {p.split(":")[0] for row in table.values()
                 for p in [row["name"], *row["unpacks"]]} for stage, table in plans.items()}
paths = subprocess.check_output(["bash", "-ec", """
. config/options ""
for pkg in "$@"; do
  ( source_package "$pkg" >/dev/null
    if [[ $PKG_URL == "file://$ROOT/sources/"* ]]; then
      printf '@local\\t%s\\n' "${PKG_URL#file://"$ROOT"/}"
    fi
    for path in "$PKG_DIR" $PKG_NEED_UNPACK; do
      printf '%s\\t%s\\n' "$pkg" "${path#"$ROOT"/}"
    done )
done
""", "_", *sorted(set.union(*names.values()))], text=True)
extra = {}
for line in paths.splitlines():
    package, path = line.split("\t", 1)
    extra.setdefault(package, set()).add(path.rstrip("/"))
# Installation rechecks stamps even for built packages. These stamps can
# depend on local source checkouts outside the ordinary unpack dependencies.
release = {"libdovi", "kodi", *image["kodi:target"]["unpacks"]}
for paths in extra.values():
    for path in paths:
        if path.startswith("sources/"):
            release.add(path.split("/")[1])
if "service.coreelec.settings" not in release:
    raise SystemExit("Missing CoreELEC-settings stamp inputs")
print("Release inputs:", *sorted(release))
common = {"tools/p3i-env.sh", "tools/p3i-runner.sh", "tools/p3i-sources.sh",
          "tools/p3i-stage.sh", "tools/p3i-trim.sh", "tools/p3i-plan.py"}
inputs = [(name, owner(name)) for name in tracked
          if name.startswith(("config/", "distributions/", "packages/", "projects/", "scripts/"))
          or name in common or name == "Makefile"]
# Freeze the v2 planner identity. Editing scheduling code alone must not
# invalidate installed compilers. Bump the schema when tree semantics change.
tracked["tools/p3i-plan.py"] = b"100644 blob c48ebc4b42f1f578064c129c3bc07440b65cef6f"

def fingerprints(tree):
    hashes = {}
    for stage in ("host", "sdk", "llvm", "rust", "runtime", "cec", "platform", "kodi", "firmware"):
        packages = names[stage].copy()
        if stage in ("kodi", "firmware"):
            packages |= names["platform"]
        paths = set().union(*(extra.get(pkg, set()) for pkg in packages))
        prefixes = tuple(path + "/" for path in paths)
        digest = hashlib.sha256(b"noble-x64-armv8a-hardfloat-v2")
        base = digest.copy()
        for name, package in inputs:
            if package is None or package in packages or name in paths or name.startswith(prefixes):
                chunk = name.encode() + b"\0" + tree[name]
                digest.update(chunk)
                # Only implementation patches and tests are replaceable. Recipe,
                # archive, flags, SDK and dependencies still invalidate the base.
                if not (package == "libcec" and (name.endswith(".patch") or "/tests/" in name)):
                    base.update(chunk)
        if stage in ("platform", "kodi", "firmware"):
            digest.update(tree["tools/p3i-extras.sh"])
            base.update(tree["tools/p3i-extras.sh"])
        if stage == "rust":
            digest.update(tree["tools/p3i-rust.sh"])
        if stage in ("llvm", "rust", "runtime", "kodi", "firmware"):
            digest.update(tree["tools/p3i-payload.sh"])
            base.update(tree["tools/p3i-payload.sh"])
        if stage in ("platform", "kodi", "firmware"):
            # The previous, stricter key is safe only for this exact source tree.
            hashes[stage + "_exact"] = digest.hexdigest()[:32]
            digest = base
        if stage == "cec":
            base.update(b"cec-kit-v1")
            hashes["kit"] = base.hexdigest()[:32]
            digest.update(b"cec-overlay-v1")
        hashes[stage] = digest.hexdigest()[:32]
    return hashes


hashes = fingerprints(tracked)
for stage, rows in plans.items():
    print(stage, len(rows), hashes[stage])

if profile == "checks":
    # Test the actual graph and tracked inputs, without changing the checkout.
    def check_change(path, changed, stable):
        keys = fingerprints({**tracked, path: tracked[path] + b"-probe"})
        unexpected = [s for s in changed if hashes[s] == keys[s]]
        unexpected += [s for s in stable if hashes[s] != keys[s]]
        if unexpected:
            raise SystemExit(f"Wrong invalidation for {path}: {unexpected}")
        print("Verified checkpoint boundaries:", path)

    compilers = ("host", "sdk", "llvm", "rust")
    for prefix in ("packages/devel/libcec/patches/", "projects/Amlogic-ce/patches/libcec/"):
        patch = next(k for k in tracked if k.startswith(prefix) and k.endswith(".patch"))
        check_change(patch, ("cec", "kodi_exact", "firmware_exact"),
                     compilers + ("runtime", "kit", "platform", "kodi", "firmware"))
    check_change("packages/devel/libcec/package.mk",
                 ("kit", "cec", "platform", "kodi", "firmware"), compilers)
    check_change("projects/Amlogic-ce/packages/multimedia/libdovi/package.mk",
                 ("runtime", "kodi"), compilers + ("kit", "platform"))
    # Host tools in the platform plan unpack Kodi, including its patches.
    check_change("projects/Amlogic-ce/packages/mediacenter/kodi/patches/kodi-004-gui-audio.patch",
                 ("platform", "platform_exact", "kodi", "kodi_exact", "firmware", "firmware_exact"),
                 compilers + ("kit", "cec", "runtime"))
    check_change("packages/lang/llvm/package.mk",
                 ("llvm", "rust", "runtime"), ("host", "sdk", "kit", "cec"))

selected = profile if profile in ("cec", "llvm") else "firmware"
(temp / "plan.json").write_bytes((temp / (selected + ".json")).read_bytes())
with open(os.environ["GITHUB_OUTPUT"], "a") as out:
    print("members=" + json.dumps(sorted(release)), file=out)
    print("keys=" + json.dumps(hashes, separators=(",", ":")), file=out)
