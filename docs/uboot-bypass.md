# Booting a custom kernel: disabling FIT signature checks in U-Boot

> **Status: research result, not used by this project.**
> The system described here boots the *stock, signed* kernel. This document records an
> experiment that removes that constraint, in case a future feature needs a kernel change
> (`CONFIG_BT=y`, ASoC fixes, a newer kernel) instead of modules and userspace work.
> It was verified on a live unit: a self-built kernel booted and reported `uname -r` = `5.4.86`
> (the stock one reports `5.4.86-ab0013323246848`).

## Why this is possible

`boot_b` holds a FIT image whose configurations carry `signature-1` nodes. U-Boot verifies
them at `bootm` time and refuses to boot on mismatch:

```
Verification failed for '<NULL>' hash node in 'cannoli-pvt-aluminum-recovery' config node
Failed to verify required signature 'key-fireos-production'
Bad Data Hash
ERROR: can't get kernel image!
```

The FIT **payload itself is not covered by the signature** (firebreak's CVE-2026-46728 route:
the hash list U-Boot builds does not include the payload node). Therefore replacing the
U-Boot payload and updating its `hash-1` value keeps a stock image loadable — the same trick
that makes the slot-B U-Boot usable.

So the goal is different: change the *code* that performs the check.

## What does not work

Measured, not assumed:

| Attempt | Result |
|---|---|
| Redirect `hashed-nodes` to a copy of the old kernel (`archive` node) | `bootm` compares against the *signed* value; fails |
| Delete the `signature-1` nodes from the configurations | U-Boot **requires** a signature; fails |
| `archive` node with `data` length 0 | `Can't get image data/size in 'archive' image node` |
| Load own `.ko` into the stock kernel | `CONFIG_MODVERSIONS=y`; CRCs must match (see `bt-modules.md`) |

## The method

U-Boot is AArch64. Two functions verify a configuration; both print
`Failed to verify required signature`. Make each return success immediately.

Offsets are **payload-relative**, and the payload starts at `0xCC` of the FIT image:

| Site | Stock bytes | Patch |
|---|---|---|
| `0x2ff0c` | `fd7bb5a9 fd030091` (`stp x29,x30,[sp,#-0xb0]!` / `mov x29,sp`) | `mov w0,#0` (`00008052`) + `ret` (`c0035fd6`) |
| `0x3014c` | same prologue | same |

Then recompute the payload hash in the FIT: `sha256(payload)` → `0xF16BC` (32 bytes).

`uboot_a` and `uboot_b` ship with **different** payloads but the same offsets for these two
functions; verify the stock bytes before patching and abort otherwise.

## Verified result

```
Linux version 5.4.86 (krivoboba@) (arm-linux-gnueabihf-gcc ... Linaro GCC 4.9-2017.01) #16
```

A self-built kernel booted from slot B with the stock `uboot_b` replaced by the patched one.

## Caveats found the hard way

* **`fastboot set_active b` does not switch slots** on this unit (it answers `OKAY`, the slot
  stays A). Slot B is reliably reached with the `select-b` payload, then a plain
  `fastboot reboot`.
* **Configuration `cannoli-pvt-aluminum` has no `ramdisk` property** — only
  `cannoli-pvt-aluminum-recovery` carries `ramdisk-1`. Booting slot A with the plain
  configuration loads a kernel with no initramfs: the kernel starts, has no `/init`, and the
  watchdog resets the unit in a loop. If a custom image goes to `boot_a`, either use the
  `-recovery` configuration or set `/configurations/default` to it.
* A duplicate `FE -> BE` DAPM route added on top of the existing AFE graph
  (`{ "ETDM2 Playback", NULL, "DL2" }` next to `I40/I41 -> O04..O11 -> ETDM2 Playback`)
  left the kernel without a console. Do not add a second edge; the AFE graph is already there
  and the real problem is the mixer switch, see `audio.md`.
* `uartlog` (or any other reader) holding `/dev/ttyUSB0` makes the preloader helpers fail with
  `SerialException: multiple access on port`.

## Safety

The unit stays recoverable: the preloader is reachable on every cold boot, and slot A keeps
Fire OS. Recovery used here: flash the stock `uboot_a`/`uboot_b`, `boot_b`, `system_b`, then
`set_active b`, reboot; if the unit lands in fastboot, `fastboot reboot`.

## Reproducing

`tools/uboot-noverify.py` patches an image: it locates the payload and its `hash-1` by
content, checks the stock instruction bytes, patches both sites, rewrites the hash and prints
the resulting sha256. Run it with `--dry-run` first.

```sh
python3 tools/uboot-noverify.py bundle/uboot_b.img -o uboot_b-noverify.img
```

The patched image goes into `uboot_b` (or `uboot_a`) the same way the stock one does
(see `flashing.md`).