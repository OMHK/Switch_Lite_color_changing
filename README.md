# Switch Lite colour changing (PRODINFO / CAL0)

Change the console colour that a Nintendo Switch Lite shows in its system UI (for example on the **Controllers** screen) after fitting a new shell. The colour is stored in the console's calibration partition, **PRODINFO** (CAL0), so a shell swap alone doesn't change it.

This repo documents one real case: a **Coral** Switch Lite with a **Blue** shell fitted, then patched so the system draws it as Blue. It includes the CAL0 colour offsets, the checksums that must be fixed, a Python tool that decrypts, patches and re-encrypts PRODINFO, and the flashing method that actually worked.

> ## ⚠️ Disclaimer
>
> **This is AI-generated research led by a human.** The analysis, the tool and the write-up were produced by an AI assistant (Claude, by Anthropic) working step by step under the direction of a human, who did all the hardware work, made the decisions, and confirmed the result on a real console. Field names and offsets come from community documentation and from analysing one console's data. They are not official Nintendo documentation.
>
> **Use at your own risk.** PRODINFO is unique to each console and holds its calibration data, certificates and keys. A bad write can stop the console from booting or connecting online. Always keep a full NAND backup and a copy of your original PRODINFO before you change anything. This project is for education and research on hardware you own. It isn't affiliated with or endorsed by Nintendo.

## Key findings

| Offset | Field | Coral (factory) | Blue (applied) |
|---|---|---|---|
| `0x4220` | Sub colour (buttons) | `#FFFFFF` | `#FFFFFF` |
| `0x4230` | Bezel colour | `#FA6469` | `#3B53A1` |
| `0x4240` | Main colour 1 (body) | `#FF7378` | `#4359A3` |
| `0x4250` / `0x4260` | Main colours 2 and 3 | `#323232` | `#323232` |

- Each field is a 16-byte block: RGBA colour (alpha `FF`), then padding, then a **CRC-16** at `+0xE` (polynomial `0xA001` reflected, initial value **`0x55AA`**).
- After any edit, recalculate the body **SHA-256** at `0x20`, which covers `0x40 … 0x40 + BodySize`.
- PRODINFO is encrypted with **AES-128-XTS** using `bis_key_00`, with 0x4000-byte sectors and a big-endian sector tweak.
- On a Switch Lite, **analog stick calibration also lives in PRODINFO** (`0x4270–0x42EF`). Don't touch it.
- Hekate's *Restore eMMC RAW GPP* can't restore a single partition. Use Hekate **USB Tools** with **NxNandManager**, and name the file `PRODINFO.bin`.

The full findings, step-by-step method and lessons learned are in **[REPORT.md](REPORT.md)**.

## Tool

`tools/decode_prodinfo.py` requires Python 3.10+ and `pip install cryptography`.

```
# inspect: decrypt, print header, serial and SHA-256 check, hex-dump the colour region
python tools/decode_prodinfo.py PRODINFO.bin --keys prod.keys

# patch colours: fixes the block CRCs and the body SHA-256, re-encrypts, and round-trip-checks the result
python tools/decode_prodinfo.py PRODINFO.bin --keys prod.keys --set main1=4359A3 --set bezel=3B53A1
```

Fields: `sub`, `bezel`, `main1`, `main2`, `main3`. It writes `*.patched.dec.bin` (decrypted, for inspection) and `*.patched.enc.bin` (the file to flash, after you rename it to `PRODINFO.bin`).

## What you need

- A **modchipped** Switch Lite that boots Hekate. Every Switch Lite uses the patched Mariko SoC, so there's no RCM exploit for it and a modchip is the only way to run Hekate.
- Lockpick_RCM, run as a payload from Hekate, to dump **your own** console's `prod.keys`. Despite its name, it doesn't need RCM.
- NxNandManager on a Windows PC

This repo contains **no keys, no dumps and no console-specific data**, and it never should. Don't open issues or pull requests that include your `prod.keys`, PRODINFO files or serial number.

## License

[MIT](LICENSE). Free to use, modify and share, with no warranty.
