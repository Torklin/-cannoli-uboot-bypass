#!/usr/bin/env python3
"""Disable the FIT signature checks in the Echo Dot 5 (cannoli) U-Boot image.

The stock U-Boot refuses to boot a FIT whose configuration signature does not verify
(`Failed to verify required signature 'key-fireos-production'`). Two AArch64 functions do
that check; making each return success immediately lets an arbitrary kernel boot.

The U-Boot payload itself is not covered by the FIT signature on these images, so patching
the code and rewriting the payload's `hash-1` value keeps the image loadable.

    python3 uboot-noverify.py uboot_b.img -o uboot_b-noverify.img --dry-run
    python3 uboot-noverify.py uboot_b.img -o uboot_b-noverify.img

Offsets are for the U-Boot shipped with the unit this project was developed on. Any
unexpected byte aborts the run: verify with --dry-run before flashing anything.
"""
import argparse
import hashlib
import pathlib
import struct
import sys

DEFAULT_PAYLOAD_AT = 0xCC
DEFAULT_PAYLOAD_LEN = 988520
DEFAULT_HASH_AT = 0xF16BC

MOV_W0_0 = struct.pack("<I", 0x52800000)   # mov w0, #0
RET = struct.pack("<I", 0xD65F03C0)        # ret

# Function prologues: stp x29, x30, [sp, #-N]! then mov x29, sp. The frame size differs
# between the two functions (and between uboot_a and uboot_b), so accept both encodings.
PROLOGUES = (bytes.fromhex("fd7bb5a9fd030091"), bytes.fromhex("fd7bb7a9fd030091"))

# (payload offset, what it is)
SITES = (
    (0x2FF0C, "config verify (signature)"),
    (0x3014C, "config verify (required keys)"),
)


def die(msg):
    sys.exit("error: " + msg)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("image", type=pathlib.Path, help="stock uboot_a/uboot_b FIT image")
    ap.add_argument("-o", "--out", type=pathlib.Path, help="patched image to write")
    ap.add_argument("--payload-at", type=lambda v: int(v, 0), default=DEFAULT_PAYLOAD_AT)
    ap.add_argument("--payload-len", type=lambda v: int(v, 0), default=DEFAULT_PAYLOAD_LEN)
    ap.add_argument("--hash-at", type=lambda v: int(v, 0), default=DEFAULT_HASH_AT)
    ap.add_argument("--dry-run", action="store_true", help="check only, write nothing")
    args = ap.parse_args()

    data = bytearray(args.image.read_bytes())
    payload_at, payload_len, hash_at = args.payload_at, args.payload_len, args.hash_at

    if len(data) < payload_at + payload_len:
        die("image is shorter than the expected payload")

    payload = bytes(data[payload_at:payload_at + payload_len])
    stored = bytes(data[hash_at:hash_at + 32])
    if hashlib.sha256(payload).digest() != stored:
        die("payload does not match the hash at 0x%x: not the U-Boot this tool knows" % hash_at)

    print("image:   %s (%d bytes, sha256 %s)" % (args.image, len(data),
                                                 hashlib.sha256(data).hexdigest()[:16]))
    print("payload: 0x%x..0x%x  hash at 0x%x" % (payload_at, payload_at + payload_len, hash_at))

    for offset, what in SITES:
        at = payload_at + offset
        stock = bytes(data[at:at + 8])
        if stock not in PROLOGUES:
            die("unexpected bytes at payload offset 0x%x (%s): %s, expected a function prologue %s"
                % (offset, what, stock.hex(), " or ".join(p.hex() for p in PROLOGUES)))
        data[at:at + 8] = MOV_W0_0 + RET
        print("patch:   payload 0x%x  %s -> %s  (%s)"
              % (offset, stock.hex(), (MOV_W0_0 + RET).hex(), what))

    new_payload = bytes(data[payload_at:payload_at + payload_len])
    data[hash_at:hash_at + 32] = hashlib.sha256(new_payload).digest()
    print("hash:    rewritten at 0x%x" % hash_at)
    print("result:  %d bytes, sha256 %s" % (len(data), hashlib.sha256(data).hexdigest()))

    if args.dry_run:
        print("dry run: nothing written")
        return
    if not args.out:
        die("no -o/--out given (use --dry-run to only check)")
    args.out.write_bytes(bytes(data))
    print("written: %s" % args.out)


if __name__ == "__main__":
    main()