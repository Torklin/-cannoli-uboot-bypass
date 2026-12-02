# cannoli-uboot-bypass

Booting a **self-built kernel** on the Amazon Echo Dot 5 (`cannoli`, MediaTek MT8519BAAV) by
disabling the FIT signature check in the stock U-Boot.

> **Research result, not a supported installation.** The companion project
> [cannoli-linux](https://github.com/Torklin/cannoli-linux) runs Alpine on the **stock, signed**
> kernel and deliberately does not use any of this. This repository exists because a future
> feature may need a kernel change (`CONFIG_BT=y`, an ASoC fix, a newer kernel) that modules and
> userspace cannot provide.

## What was proven

A self-built kernel booted on a live unit:

```
$ uname -r
5.4.86                  # stock reports 5.4.86-ab0013323246848
```

## Why it works

`boot_b` holds a FIT whose configurations carry `signature-1` nodes; U-Boot verifies them at
`bootm` time. The FIT **payload itself is not covered by that signature** (firebreak's
CVE-2026-46728 route), so the U-Boot *payload* and its `hash-1` can be replaced while the image
stays loadable. Two AArch64 functions perform the check — patching each to `mov w0, #0; ret`
makes them return success.

| Site (payload-relative) | Stock | Patched |
|---|---|---|
| `0x2ff0c` | `fd7bb5a9 fd030091` | `00008052 c0035fd6` |
| `0x3014c` | `fd7bb7a9 fd030091` | `00008052 c0035fd6` |

Payload at `0xCC`, length `988520`; `hash-1` value at `0xF16BC`.

## What does not work

Measured, not assumed: redirecting `hashed-nodes` to a copy of the old kernel, deleting the
`signature-1` nodes, a zero-length `archive` node, and loading own `.ko` into the stock kernel
(`CONFIG_MODVERSIONS`). See `docs/uboot-bypass.md`.

## Usage

```sh
python3 tools/uboot-noverify.py uboot_b.img -o uboot_b-noverify.img --dry-run
python3 tools/uboot-noverify.py uboot_b.img -o uboot_b-noverify.img
```

The tool locates the payload and its `hash-1` by content, checks the stock instruction bytes
(any surprise aborts), patches both sites, rewrites the hash and prints the sha256. On the image
this was developed against it reproduces `777ffde7cc6bb6a8de0fc783cc7330ccdb62edba89309fe9466222da8613cd9a`
byte for byte.

Flashing the patched image into `uboot_a`/`uboot_b` is the same as flashing the stock one; see
`flashing.md` in cannoli-linux.

## Caveats (found the hard way)

* `fastboot set_active b` does **not** switch slots on this unit — it answers `OKAY`, the slot
  stays A. Slot B is reached with the `select-b` payload, then a plain `fastboot reboot`.
* Configuration `cannoli-pvt-aluminum` has **no `ramdisk` property**; only
  `cannoli-pvt-aluminum-recovery` carries `ramdisk-1`. A custom image in `boot_a` with the plain
  configuration boots a kernel with no initramfs: it starts, has no `/init`, and the watchdog
  resets the unit in a loop.
* A duplicate `FE -> BE` DAPM edge (`{ "ETDM2 Playback", NULL, "DL2" }` next to the existing AFE
  chain) cost the console. The AFE graph already exists; the real sound problem is the mixer
  switch `O04 I40 Switch`, see `audio.md` in cannoli-linux.
* Any reader holding `/dev/ttyUSB0` makes the preloader helpers fail with
  `SerialException: multiple access on port`.

## Safety

The unit stays recoverable: the preloader answers on every cold boot and slot A keeps Fire OS.
Recovery: flash stock `uboot_a`/`uboot_b`, `boot_b`, `system_b`, `set_active b`, reboot; if the
unit lands in fastboot, `fastboot reboot`.

## Requirements

A U-Boot image from **the same firmware** this was developed against. Offsets are build-specific;
the tool refuses to patch anything it does not recognise.

## Related

* [cannoli-linux](https://github.com/Torklin/cannoli-linux) — Alpine on the stock signed kernel:
  sound (TAS2764 over AFE/DPCM), Bluetooth A2DP, Wi-Fi, SSH, sensors.

## License

MIT, see `LICENSE`.