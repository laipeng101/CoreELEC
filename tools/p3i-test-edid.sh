#!/bin/bash
# Exercise the actual address selector from both T5 kernels. Use synthetic
# CTA data blocks only, without monitor identity or device-specific EDIDs.
set -euo pipefail
. tools/p3i-sources.sh
tmp=$(mktemp -d)
for rev in "$t5_kernel" "$vsdb_kernel"; do
  curl -fsSL --retry 3 "https://raw.githubusercontent.com/pannal/linux-amlogic/$rev/drivers/amlogic/media/vout/hdmitx/hdmi_tx_20/hdmi_tx_edid.c" -o "$tmp/driver.c"
  python3 - "$tmp/driver.c" > "$tmp/selector.c" <<'PY'
from pathlib import Path
import sys

s = Path(sys.argv[1]).read_text()
print(r"""
#include <assert.h>
#include <stdio.h>
#include <string.h>
#define EDID_MAX_BLOCK 8
#define GET_OUI_BYTE0(v) ((v) & 255)
#define GET_OUI_BYTE1(v) (((v) >> 8) & 255)
#define GET_OUI_BYTE2(v) (((v) >> 16) & 255)
#define HDMI_IEEEOUI 0x000c03
#define rx_edid_physical_addr(a,b,c,d) ((void)0)
struct vsdb_phyaddr { int a,b,c,d,valid; };
static struct vsdb_phyaddr vsdb_local;
struct hdmitx_info { struct vsdb_phyaddr vsdb_phy_addr; };
struct hdmitx_dev {
    struct hdmitx_info hdmi_info;
    unsigned char EDID_buf[1024], EDID_buf1[1024];
    int physical_addr;
};
""")
for name in ("CEA_DATA_BLOCK_COLLECTION_ADDR_1StP", "VENDOR_TAG"):
    print(next(l for l in s.splitlines() if l.startswith("#define " + name + " ")))
def body(start):
    i = s.index(start)
    return s[i:s.index("\n}", i) + 2]
print(body("static void set_vsdb_phy_addr("))
print(body("static int check_fbc_special("))
if 'static void clear_vsdb_phy_addr(' in s:
    print(body("static void clear_vsdb_phy_addr("))
print(body("int Edid_Parse_check_HDMI_VSDB("))
print("""
static int address(unsigned char *one, unsigned char *two) {
    struct hdmitx_dev dev = { .physical_addr = 0x3000 };
    struct hdmitx_dev *hdmitx_device = &dev;
    unsigned char *EDID_buf = dev.EDID_buf;
    unsigned char BlockCount = 1, CheckSum;
    int i, ret_val;
    memcpy(EDID_buf + 128, one, 128);
    if (two) memcpy(EDID_buf + 256, two, 128);
""")
parse = body("int hdmitx_edid_parse(")
print(parse[parse.index('/* HF-EEODB */'):parse.index('for (j = 0, CheckSum = 0')])
print("}} return dev.physical_addr; }")
PY
  cat >> "$tmp/selector.c" <<'C'
int main(int argc, char **argv) {
    int fixed = !strcmp(argv[1], "fixed");
    unsigned char one[128] = {2,3,13,0, 0xe2,0x78,2, 0x65,3,12,0,0x20,0};
    unsigned char two[128] = {2,3,10,0, 0xe5,0x2a,0,1,0x7f,7};
    unsigned char single[128] = {2,3,10,0, 0x65,3,12,0,0x10,0};
    int actual = address(one, two);
    printf("%s: HF-EEODB address %04x\n", argv[1], actual);
    assert(actual == (fixed ? 0x2000 : 0x7f07));
    assert(address(single, NULL) == 0x1000);
    if (fixed) {
        assert(address(two, NULL) == 0xffff);
        unsigned char vendor[128] = {2,3,16,0, 0x65,0x1a,0,0,3,3, 0x65,3,12,0,0x21,0};
        assert(address(vendor, NULL) == 0x2100);
        single[2] = 9;
        assert(address(single, NULL) == 0xffff);
    }
}
C
  gcc -fsanitize=undefined,address -fno-pie -no-pie -o "$tmp/test" "$tmp/selector.c"
  if [[ $rev == "$t5_kernel" ]]; then "$tmp/test" original; else "$tmp/test" fixed; fi
done
