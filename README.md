# CoreELEC p3i

This is a custom build based on the great work Jamal did with his [U3k line of CE builds](https://github.com/CE-Repo) and by proxy, [CPM](https://github.com/cpm-code), [avdvplus](https://github.com/avdvplus/Builds), and everyone else involved. p3i aims to continue the lineage of U3k by:
* providing a stable daily driver base for especially S922X-based SoC's (Ugoos AM6b+, FireTV Cube 2, ...)
* backporting significant improvements to CoreELEC and Kodi from upstream and other known custom builds
* ensuring full transparency in the development process (all changes are properly committed and comprehensible)
* providing significant performance improvements for complex UIs

p3i doesn't aim to reinvent the wheel, but ultimately, to replace the famous [CPM A14 build](https://github.com/cpm-code/xbmc/releases/tag/CoreELEC-Amlogic-ng.arm-21.2-Omega_20250302082815.A14) as a stable, well maintained, daily driver.

It's directly forked off of [U3k B11](https://github.com/CE-Repo/xbmc/releases/tag/B11), so its core is:
* Kodi Omega 21.3 with significant backports from Kodi 22 upstream
* Python 3.13.11
* FFMPEG 8.1.2

## Building

p3i builds like stock CoreELEC, with two things you need to get right: the build target variables, and the local source checkouts the core packages build from.

### T5 with libCEC 8

The `p3i-t5-libcec8` branch targets the 32-bit Amlogic-ng userspace.
[Source pins](tools/p3i-sources.sh) follow [P3i T5](https://github.com/pannal/CoreELEC/releases/tag/T5).
The package and AOCEC physical address fixes come from
[CoreELEC 22](https://github.com/CoreELEC/CoreELEC/tree/9dcaafaf076ceb5764ef588e84f8c3a6015d871c).
Kodi keeps the existing held-key delay setting. The library is now linked
directly via `libcec.so.8`. Do not mix Kodi and libCEC from different builds.

The generic CEC handler backs off failed source announcements by 1, 2 and
4 seconds. It avoids repeated TV wake commands during these retries. A fresh
request or successful reply can recover. Vendor-specific handlers and
explicit wake commands retain their own policies.

If a TV stays in standby-to-on (0x02) for 15 seconds during startup, Kodi
accepts local input and configuration changes and defers TV discovery until
a power-on report, TV key or TV routing command arrives. This does not change
the TV's report or arm standby actions during the wait.
The Simplified Chinese CEC catalogue ships with Kodi. It keeps the original
device name for saved settings and uses the installed language pack for
shared system actions. Deploy the matching Kodi data files with the binary.

#### Menu audio on T5

The Kodi patch targets the ALSA `surround71:CARD=AMLAUGESOUND,DEV=0` output
when no media streams exist, UI sounds and low latency are enabled, and the
requested audio is stereo PCM at 44.1 or 48 kHz. It requests four 10 ms
periods and bounds the engine's additional queue to two periods. Check the
negotiated values in the Kodi log (`GUI PCM negotiated`). Failed negotiation
or three write underruns during one open revert to the standard policy for the session.
Media streams, including paused streams, use normal buffering. A change
of policy requires reopening even when the PCM format matches.

For a private, optional companion sound pack, copy the installed
`resource.uisounds.apptv` 1.0.4 directory by Wyrm to a trusted machine and run
`python3 tools/p3i-apptv.py /path/to/resource.uisounds.apptv /existing/output/directory`.
Use a fresh destination. The script checks the input hashes and creates
a separate add-on with a short fade and 4 ms lead to 10% of peak. It leaves
the original pack and screenshot sound intact. No sound files are shipped in
this repository. Select the original sound pack to undo the change.

Use the `kodi` workflow profile for ARM components. The host tests use ALSA
null PCM and synthetic audio. Before deploying, check the first sound after
idle, sustained navigation, 44.1/48 kHz stereo transitions, multichannel PCM,
pause/resume and seek, HDMI reconnect, and supported AC-3, DTS and HD bitstreams
on a compatible receiver. Verify the stream format, unchanged receiver lock,
A/V sync and absence of underruns. Measure audible latency with a recording.

[Run the workflow](https://github.com/laipeng101/CoreELEC/actions/workflows/p3i-cec.yml)
on `p3i-t5-libcec8`. Pushes use `checks` and skip Markdown-only changes.

| Profile | Result |
| --- | --- |
| `checks` | Workflow and script validation, host libCEC build and tests, HDMI address regression, T5 package plans and patch application |
| `sources` | Also fetch the image plan through T5's package downloader, verify the T5 add-ons and Kodi DVD archives |
| `cec` | Build or retrieve the ARM library and clients using the standalone libCEC kit |
| `llvm` | Build the host tools and LLVM payload for the Rust compiler |
| `rust` | Build or restore Rust and Cargo, compile an ARM probe and rebuild libdovi |
| `drivers` | Prepare both kernel and driver trees, omitting the Rust and Kodi target builds |
| `kodi` | Build or reuse the ARM Kodi executable with the selected libCEC and publish the components for inspection |
| `t5` | Build an update with the original T5 kernel |
| `vsdb` | Build an update with the [HDMI VSDB correction](https://github.com/pannal/linux-amlogic/commit/6e26178e55e887296d14a9150cfb8a29caa47872) |
| `both` | Build Kodi once and use the same checkpoint for the two firmware variants |

Use **P3i-T5-ng-arm-libCEC8-firmware-t5-…** or **…-firmware-vsdb-…**.
Extract the artifact and verify the enclosed update tar with `sha256sum -c *.tar.sha256`.
Only the firmware tar is an update. Component tarballs, inputs and intermediate
build trees are for development. Download results within 14 days.

[Source prefetch](tools/p3i-prefetch.sh) tries alternate HTTPS mirrors for
unreachable archives only when the T5 recipe pins a SHA-256. The normal T5
downloader still checks the source cache. A mirror must serve the exact bytes.
Both variants pin the original [WireGuard compatibility module release](https://lists.zx2c4.com/pipermail/wireguard/2022-June/007660.html)
from the Buildroot mirror. Its version matches T5. Its archive digest follows
[CoreELEC 21](https://github.com/CoreELEC/CoreELEC/blob/coreelec-21/packages/network/wireguard-linux-compat/package.mk)
because the later T5 snapshot archive could no longer be fetched.

The hosted runner uses Ubuntu 24.04 x86-64. Host C/C++ flags target a generic
x86-64 CPU across runners. T5 still selects the target CPU and hard-float ABI.

```mermaid
flowchart LR
    checks[Checks and sources] --> host[Host tools]
    host --> sdk[ARM SDK]
    host --> llvm[LLVM]
    sdk --> runtime[Rust and libdovi]
    llvm --> runtime
    sdk --> kit[libCEC kit]
    kit --> cec[ARM libCEC]
    cec --> kodi
    cec --> first
    cec --> second
    sdk --> platform[Platform and Kodi dependencies]
    platform --> kodi[Kodi]
    runtime --> kodi
    platform --> t5[T5 kernel and drivers]
    platform --> vsdb[VSDB kernel and drivers]
    t5 --> first[T5 update]
    vsdb --> second[VSDB update]
    kodi --> first
    kodi --> second
```

[The planner](tools/p3i-plan.py) derives the platform targets from the actual
package graph. Kodi needs the original kernel through opengl-meson and the
TEE driver. The VSDB job cleans the T5 kernel and TEE driver before building
its own modules. The two images use one Kodi installation and one libCEC.
The runtime job combines the SDK with only LLVM's extra files. Cargo exports
libdovi's staged files to the regular package installer. The packaging jobs
check kernel source, packaged binaries, add-on manifests and checksums.

The ARM kit contains the SDK, systemd and SWIG without libCEC. It lasts
90 days. After a patch edit, `cec` uses the kit and compiler cache. The
full profiles share the same libCEC output. Before linking or packaging,
[the importer](tools/p3i-cec.sh) replaces the stripped package, sysroot
and build stamp together. Changes to installed headers, exported symbols,
SONAME or CMake and pkg-config metadata invalidate Kodi. Changes to the
recipe or toolchain also invalidate the kit and base trees. Keep `cold`
available for changes to build semantics or ABI outside these checks.

For final packaging the workflow extracts libdovi, Kodi, the pinned add-ons
and local checkouts used by unpack and stamp checks from the verified archive once. Both images
share that subset. A cold build still uses all source archives.
New source archives last 30 days. The `sources` profile always queries the servers.
Jobs pass verified build trees or package files by artifact ID. Reuse requires the same branch, workflow and input fingerprint, with at
least a day left on an artifact. Host, SDK, LLVM, Rust and libdovi checkpoints last 90 days. Platform, driver and Kodi checkpoints last 30 days. Reusing a checkpoint during its last week renews it when at least a day remains. A libdovi hit bypasses both LLVM and Rust. The standalone `cec` profile bypasses the host and SDK jobs when the kit exists. Run `rust` to verify its separate cache. Compiler object caches are optional.
Select `cold` for a clean rebuild without reading old checkpoints or compiler
caches. Inspect the dependency plans and package logs on failure. Retry a
transient error with **Re-run failed jobs** while upstream artifacts exist.
After a source change, dispatch a new run so the workflow recalculates the keys.

The host tests simulate CEC traffic. On the device compare the physical address
in `edid-decode`, `/sys/class/aocec/wake_config` and the Report Physical Address
frame. Check key presses, hold/release, input switching, standby, wake and
reconnect on the actual HDMI chain. Keep the same port and Kodi settings for
both tests.

### PROJECT, DEVICE and ARCH

The build system picks its target from environment variables. **With nothing set it defaults to `PROJECT=Amlogic-ce`, `DEVICE=Amlogic-ne`, `ARCH=aarch64`**, so a bare `make` builds Amlogic-ne, not the Amlogic-ng (arm) images p3i primarily targets (S922X devices like the Ugoos AM6b+).

Every invocation needs the same variables: `make`, `./scripts/clean`, `./scripts/build`, all of them. Each PROJECT/DEVICE/ARCH combination is its own build tree, so a bare `./scripts/clean kodi` cleans the Amlogic-ne tree while your image builds in the Amlogic-ng one: you never actually cleaned.

```sh
# release image for Amlogic-ng (arm)
PROJECT=Amlogic-ce DEVICE=Amlogic-ng ARCH=arm make release

# clean/rebuild single packages in that same tree
PROJECT=Amlogic-ce DEVICE=Amlogic-ng ARCH=arm ./scripts/clean kodi
PROJECT=Amlogic-ce DEVICE=Amlogic-ng ARCH=arm ./scripts/build libdovi
```

### Setting the defaults permanently

Export them from your shell so every command agrees:

```sh
# bash: ~/.bashrc — zsh: ~/.zshrc
export PROJECT=Amlogic-ce
export DEVICE=Amlogic-ng
export ARCH=arm
```

```fish
# fish: run once (universal variables), or put in ~/.config/fish/config.fish
set -Ux PROJECT Amlogic-ce
set -Ux DEVICE Amlogic-ng
set -Ux ARCH arm
```

Don't use `~/.coreelec/options` for these three: the build system sources that file after the target defaults are resolved, so `DEVICE=Amlogic-ng` set there still leaves `ARCH=aarch64` and you end up with a broken hybrid build tree. That file is fine for build tweaks like `CONCURRENCY_MAKE_LEVEL`, not for target selection.

### Binaural audio: the 64-bit side (Amlogic-ng only)

Kodi renders audio binaurally for headphones (Dolby Atmos and DTS:X objects, Auro-3D heights and ordinary channel layouts alike) by running the decoder and the spatial renderer in a **64-bit helper process**. That is not a preference: a shared library takes the word size of whoever loads it, and in the 32-bit userspace an Amlogic-ng image ships, the same work costs roughly twice as much — measured on an S922X, Dolby Digital Plus Atmos decodes at 0.419 of realtime in 32-bit against 0.204 in 64-bit.

Those three 64-bit pieces — the engine and its PCM bridge (`omniphony`), the decoder bridge (`harletty-bridge`) and the helper (`omniphony-helper`) — together with the 64-bit runtime they start with, travel to the image as one prebuilt **bundle**, the `omniphony-bundle` package. So on `ARCH=arm` a normal build needs no aarch64 build tree at all:

```sh
PROJECT=Amlogic-ce DEVICE=Amlogic-ng ARCH=arm make release
```

It downloads the bundle pinned in `omniphony-bundle/package.mk` and checks it against the `omniphony` and `harletty-bridge` pins and the helper's source in this tree. A bundle built from anything else stops the build and says which pin differs.

**Building the 64-bit side from source instead.** Build it in its own tree, then build the image from that rather than the download:

```sh
# once, and again whenever omniphony, harletty-bridge or omniphony-helper moves
PROJECT=Amlogic-ce DEVICE=Amlogic-ng ARCH=aarch64 ./scripts/build omniphony-bundle

PROJECT=Amlogic-ce DEVICE=Amlogic-ng ARCH=arm OMNIPHONY_FROM_SOURCE=yes make release
```

The first command builds all three pieces and an aarch64 toolchain the first time, which is slow; later runs return at once unless something moved. Forgetting it after a re-pin is caught by the same check. It has to be `omniphony-bundle`, not `omniphony`: `./scripts/build omniphony` builds the engine, bridges and helper but not the assembly with their 64-bit runtime that the image installs, so `OMNIPHONY_FROM_SOURCE=yes` stops and asks for the command above. Packing the tarball on the way adds little to that build; you need not upload it.

**When a bundle stops matching.** The check compares three things only: the `omniphony` pin, the `harletty-bridge` pin, and the helper's `package.mk` and `sources/`. Every other change to the tree, Kodi included, builds with the same bundle. A commit that changes one of the three needs a new bundle pinned in the same commit, or `OMNIPHONY_FROM_SOURCE=yes` until it has one. As long as published releases are kept, an older commit still builds with the bundle it pins.

**Making a new bundle.** With the three pins already as they will be committed, run

```sh
tools/omniphony-bundle-publish            # --dry-run: only say which number it would use
```

It takes the next bundle number (the current one if nothing is pinned under it yet), builds the bundle with the aarch64 command above, publishes it as a GitHub release tagged `omniphony-bundle-<version>` on [v-lix/CoreELEC](https://github.com/v-lix/CoreELEC/releases) - a draft first, so it works with release immutability on - downloads it back to check it, writes `PKG_VERSION` and `PKG_SHA256` into `omniphony-bundle/package.mk` and commits that file alone, locally, as `omniphony: pin bundle-<version>`. It pushes nothing, and the pins it was built from are committed as they are. If nothing the bundle is built from changed since the pinned one, it stops instead; `--force` publishes anyway. It needs a fine-grained GitHub token for v-lix/CoreELEC with **Contents: Read and write**, in `OMNIPHONY_BUNDLE_TOKEN` or in `~/.config/omniphony-bundle/token` (mode 600).

By hand it is the same steps: raise `PKG_VERSION`, run the aarch64 command, upload `target/omniphony-bundle-<version>.tar.xz` as the only asset of a release with that tag (its `.manifest` beside it says what it was built from), and set `PKG_SHA256` to the `.tar.xz.sha256` beside it. Never replace the asset of a published release: the pin would no longer match it.

**On `ARCH=aarch64` (Amlogic-ne) there is nothing extra to do.** The image is already 64-bit, so one normal build produces everything, and the bundle is not used.

### Local source checkouts (branch `coreelec-21_local`)

Development happens on `coreelec-21_local`; `coreelec-21` carries the release states it is cut from. The core packages of this fork don't download release tarballs. Their `package.mk` points at a local working copy via a `file://` URL, and whatever is checked out there is what gets built. The build never pulls or resets these checkouts, so verify their state before packaging:

| package.mk | builds from local checkout | source repo |
|---|---|---|
| `projects/Amlogic-ce/packages/mediacenter/kodi` | `sources/kodi/xbmc-local` | [pannal/xbmc](https://github.com/pannal/xbmc/) |
| `projects/Amlogic-ce/packages/linux` | `$HOME/linux-amlogic-local` | [pannal/linux-amlogic](https://github.com/pannal/linux-amlogic) |
| `projects/Amlogic-ce/packages/linux-drivers/amlogic/media_modules-aml` | `sources/media_modules-aml/media_modules-aml-local` | [pannal/media_modules-aml](https://github.com/pannal/media_modules-aml) |
| `projects/Amlogic-ce/packages/mediacenter/CoreELEC-settings` | `sources/service.coreelec.settings/service.coreelec.settings-local` | [pannal/service.coreelec.settings](https://github.com/pannal/service.coreelec.settings) |
| `projects/Amlogic-ce/packages/mediacenter/skin.p3i.estuary` | `sources/skin.p3i.estuary/skin.p3i.estuary-local` | bundled skin |

Clone each repo to the listed path (the branch to check out follows from `PKG_VERSION`/`PKG_GIT_BRANCH` in the respective `package.mk`), or edit the `PKG_URL` in those files to point at your own checkouts.

One-time note: the first build also bootstraps the rust toolchain (for `libdovi`), which adds roughly an hour of host compilation. Subsequent builds reuse it.

## Issues & Support

* [Issue-tracker](https://github.com/pannal/CoreELEC/issues)
* [Discussions](https://github.com/pannal/CoreELEC/discussions)
* **Discord:** [TRaSH-Guides #ugoos-mediaplayer and #support channels](https://trash-guides.info/discord)

## Links
As my Github profile isn't public at the moment, here are the significant source-code repository links for you, if you're interested:
* [Releases](https://github.com/pannal/CoreELEC/releases)
* [XBMC/Kodi base repository](https://github.com/pannal/xbmc/)
* [CoreELEC Settings Addon repository](https://github.com/pannal/service.coreelec.settings)
* [Linux Amlogic repository](https://github.com/pannal/linux-amlogic)
* [Amlogic media modules repository](https://github.com/pannal/media_modules-aml)

## Thanks
Massive thanks to all the testers, especially the ones from [TRaSH-Guides #ugoos-mediaplayer](https://trash-guides.info/discord), who initially spiked my interest in continuing Jamal's work by exposing potential long standing UI issues in Kodi.

Also massive thanks to (not limited to, in no particular order):
* CPM
* Jamal
* Team CoreELEC
* avdvplus, SamuriHL and others involved in the CoreELEC custom builds
* Team Kodi
* OSMC

## Donations

[![ko-fi](https://ko-fi.com/img/githubbutton_sm.svg)](https://ko-fi.com/Z8Z8X6P9T)

## License

CoreELEC original code is released under [GPLv2](https://www.gnu.org/licenses/gpl-2.0.html).

## Copyright

As CoreELEC includes code from many upstream projects it includes many copyright owners. CoreELEC makes NO claim of copyright on any upstream code. Patches to upstream code have the same license as the upstream project, unless specified otherwise. For a complete copyright list please checkout the source code to examine license headers. Unless expressly stated otherwise all code submitted to the CoreELEC project (in any form) is licensed under [GPLv2](https://www.gnu.org/licenses/gpl-2.0.html). You are absolutely free to retain copyright. To retain copyright simply add a copyright header to each submitted code page. If you submit code that is not your own work it is your responsibility to place a header stating the copyright.
