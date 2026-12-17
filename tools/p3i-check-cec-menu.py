#!/usr/bin/env python3
"""Check CEC labels against the same English msgid guard Kodi uses."""
import json
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET


def catalogue(path):
    entries = {}
    pattern = r'^msgctxt "#(\d+)"\nmsgid (".*")\nmsgstr (".*")$'
    for key, source, translation in re.findall(pattern, path.read_text(encoding="utf-8"), re.M):
        if not 36000 <= int(key) <= 36064:
            continue
        assert key not in entries, (path, key)
        entries[key] = json.loads(source), json.loads(translation)
    return entries


root = Path(sys.argv[1])
cec = ET.parse(root / "system/peripherals.xml").find(".//peripheral[@bus='cec']")
assert cec is not None and cec.get("name") == "CEC Adapter"
english = catalogue(root / "addons/resource.language.en_gb/resources/strings.po")
zh = catalogue(root / "system/settings/cec-zh-cn.po")
assert english["36064"][0] == cec.get("name")
ids = {"36064"}
rows = [s for s in cec.findall("setting") if s.get("configurable") != "0"]
for setting in rows:
    ids.add(setting.attrib["label"])
    for field in ("help", "lvalues"):
        if field in setting.attrib:
            ids.update(setting.attrib[field].split("|"))
# Existing shared translations for Enabled, None and the system power actions.
shared = {"305", "231", "13005", "13009", "13010", "13011"}
assert len(rows) == 26 and shared <= ids
assert ids - shared <= zh.keys(), sorted(ids - shared - zh.keys())
for key, (source, label) in zh.items():
    assert source == english[key][0], (key, source, english[key])
    assert re.search(r"[\u4e00-\u9fff]", label), key
    assert sorted(re.findall(r"\{[^}]+\}", source)) == sorted(re.findall(r"\{[^}]+\}", label)), key
print(f"CEC zh_CN: {len(rows)} settings, {len(ids - shared)} dedicated IDs including title, "
      f"{len(shared)} shared labels, {len(zh)} translations checked")
