#!/usr/bin/env python3
"""Build a private companion add-on from an installed AppTV 1.0.4 directory."""
import argparse
from array import array
from hashlib import sha256
from pathlib import Path
import struct
import sys
import xml.etree.ElementTree as ET
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ADDON = "resource.uisounds.apptv.quick"
VERSION = "1.0.0"
FILES = {
    "back.wav": "1554abe3b7b281e39ef7d950601645259d68a30b48be087f198299eb81fa45f5",
    "bump.wav": "d9a7b767e193a6dee8f7d82b5cf91da464bab7f929ee99be96fded2e162f32c4",
    "cursor.wav": "9325f4990c4075b164d4b2a73282ce5d3837d19d053f064356daf01e0a942420",
    "select.wav": "6feebca037d6ee6fc8373f517a9f8917e8477f45af0fd1c8258f8ba5ab6cdb8f",
    "shutter.wav": "110230275fb1531ed49bd802dbc4fb4d17166cbb6e75cdfe6696643b3dbf11cf",
    "sounds.xml": "e6a5880266fae7f1bc5ffb4f1eeddef4b9b81ac3ca2ea726703a7fa71b5b1c3e",
}


def floats(data):
    values = array("f", data)
    if sys.byteorder != "little":
        values.byteswap()
    return values


def shorten(wav):
    # Original assets are float32 stereo. Rebuild RIFF/fact to avoid retaining
    # offsets, loop points or counts from the longer recording.
    if wav[:4] != b"RIFF" or wav[8:12] != b"WAVE":
        raise ValueError("Expected a RIFF WAVE")
    offset = 12
    chunks = {}
    while offset + 8 <= len(wav):
        tag, size = struct.unpack_from("<4sI", wav, offset)
        offset += 8
        if offset + size > len(wav):
            raise ValueError("Truncated chunk")
        chunks[tag] = wav[offset:offset + size]
        offset += size + size % 2
    fmt = chunks[b"fmt "][:16]
    if struct.unpack("<HHIIHH", fmt) != (3, 2, 44100, 352800, 8, 32):
        raise ValueError("Expected AppTV float32 stereo at 44.1 kHz")
    values = floats(chunks[b"data"])
    rate = 44100
    peak = max(map(abs, values))
    start = next(i // 2 for i, v in enumerate(values) if abs(v) >= peak / 10)
    retain = round(rate * 0.004)
    fade = round(rate * 0.002)
    if not peak or start < retain or len(values) % 2:
        raise ValueError("Unexpected transient or incomplete frame")
    out = values[2 * (start - retain):]
    for i in range(fade):
        gain = i / (fade - 1)
        out[2 * i] *= gain
        out[2 * i + 1] *= gain
    if max(map(abs, out)) != peak or out[:2] != array("f", [0, 0]):
        raise ValueError("Transient validation failed")
    if sys.byteorder != "little":
        out.byteswap()
    payload = out.tobytes()
    body = (b"WAVEfmt " + struct.pack("<I", 18) + fmt + b"\0\0" +
            struct.pack("<4sII4sI", b"fact", 4, len(out) // 2, b"data", len(payload)) + payload)
    return b"RIFF" + struct.pack("<I", len(body)) + body, start, retain


def build(source, destination):
    manifest = (source / "addon.xml").read_bytes()
    if sha256(manifest).hexdigest() != "989115f44f7eff638a2ff2f73e098734f28d14efcea7ec2fc78388c02ca83c01":
        raise ValueError("Unexpected AppTV manifest")
    xml = ET.fromstring(manifest)
    if (xml.get("id"), xml.get("version")) != ("resource.uisounds.apptv", "1.0.4"):
        raise ValueError("Expected AppTV 1.0.4")
    xml.attrib.update(id=ADDON, version=VERSION, name="AppTV Quick · 快速按键音",
                      **{"provider-name": "Wyrm (original), P3i local adaptation"})
    meta = xml.find("extension[@point='kodi.addon.metadata']")
    for tag in ("summary", "description"):
        meta.find(tag).text = "Short attack version of AppTV UI Sounds by Wyrm"
        ET.SubElement(meta, tag, lang="zh_CN").text = "基于 Wyrm 的 AppTV 界面音效，缩短按键音起音时间"
    files = {"addon.xml": ET.tostring(xml, encoding="utf-8", xml_declaration=True)}
    for name, expected in FILES.items():
        data = (source / "resources" / name).read_bytes()
        if sha256(data).hexdigest() != expected:
            raise ValueError(f"Unexpected AppTV input {name}")
        if name not in ("shutter.wav", "sounds.xml"):
            data, start, retain = shorten(data)
            print(f"{name}  {start/44.1:.2f} -> {retain/44.1:.2f} ms at 10% peak")
        files["resources/" + name] = data
    path = destination / f"{ADDON}-{VERSION}.zip"
    with ZipFile(path, "x") as z:
        for name, data in files.items():
            entry = ZipInfo(ADDON + "/" + name)
            entry.external_attr = 0o100644 << 16
            z.writestr(entry, data, compress_type=ZIP_DEFLATED)
    print(sha256(path.read_bytes()).hexdigest(), path)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    build(args.source, args.destination)
