# Switch Lite Coral → Blue: PRODINFO colour patch

> **Disclaimer:** This is AI-generated research led by a human. An AI assistant (Claude, by Anthropic) did the analysis, wrote the tool and drafted this report under the direction of a human, who did the hardware work and confirmed the result on a real console. Field names come from community documentation and one console's data, not from Nintendo. Use at your own risk, and see [README.md](README.md).

**Date:** 2026-11-08
**Console:** Nintendo Switch Lite, serial `XJE7xxxxxxxxxx (redacted)` (EU), eMMC ID redacted, CAL0 version 18, update count 12
**Goal:** after fitting a Blue shell, make the system UI show the console as Blue instead of its factory Coral colour.
**Result:** done. The Controllers screen now draws a blue console with white buttons. The PRODINFO read back from the eMMC is byte-identical to the verified patched file.

---

## 1. Findings

### 1.1 The dump files

| File | What it is |
|---|---|
| `PRODINFO.bin` | PRODINFO partition (calibration data, CAL0), **encrypted** with BIS key 0. 4,176,896 bytes. |
| `PRODINFOF.bin` | PRODINFOF partition (FAT filesystem holding certificates). Not needed for colours. |
| `RAWNAND.bin` | Full eMMC GPP (29 GB). Contains every partition, including PRODINFO. |
| SD `backup/<emmc_id>/dumps/prodinfo.enc` / `.dec` | Hekate dumps: `.enc` is identical to `PRODINFO.bin`; `.dec` is the decrypted CAL0. |

- Encrypted with AES-128-XTS using `bis_key_00`. The key is per console, sectors are 0x4000 bytes, and the tweak is the sector index in **big-endian** order, which is Nintendo's variant of XTS.
- From offset 0x300000 onward, the encrypted file is all zeros. That area was never written, so it decrypts to meaningless bytes, and different tools produce different garbage there. It is not part of CAL0 and can be ignored. All real data is in the first 0x8000 bytes.

### 1.2 CAL0 layout used

| Offset | Field | Notes |
|---|---|---|
| `0x0000` | Magic `CAL0` | |
| `0x0004` | Version (u32) | 18 |
| `0x0008` | Body size (u32) | 0x7FC0 |
| `0x0020` | Body SHA-256 (32 bytes) | Hash of `0x40 … 0x40+BodySize`. **Must be recalculated after any edit.** |
| `0x0040` | ConfigurationId1 | `HNX_02_06_00_00` |
| `0x0250` | Serial number | `XJE7xxxxxxxxxx (redacted)` |

Colour and settings blocks are 16 bytes each, with a CRC-16 in the last 2 bytes at `+0xE`. The CRC uses the Modbus-style reflected polynomial `0xA001` with an initial value of **`0x55AA`**. Every block listed below was verified with it.

| Offset | Field | Original (Coral) | Now (Blue) |
|---|---|---|---|
| `0x4210` | ColorVariation | `01` | `01` (unchanged) |
| `0x4220` | Sub colour (buttons) | `#FFFFFF` | `#FFFFFF` |
| `0x4230` | Bezel colour | `#FA6469` | **`#3B53A1`** |
| `0x4240` | Main colour 1 (body) | `#FF7378` | **`#4359A3`** |
| `0x4250` | Main colour 2 | `#323232` | `#323232` |
| `0x4260` | Main colour 3 | `#323232` | `#323232` |
| `0x4270–0x42EF` | Analog stick L/R module type, model parameters, factory calibration | — | **not touched** |
| `0x42F0` | Six-axis sensor module type | `05` | not touched |

Colours are stored as RGBA, with `FF` as the alpha byte. The field names come from community documentation (switchbrew) and from how this file is laid out. The bezel and main-1 meanings were confirmed by the on-screen result.

### 1.3 Choosing the blue

- A phone photo of the shell sampled about `#24356D`, which was too dark because of the lighting.
- Nintendo's official Blue Lite render sampled body ≈ `#4359A3` and screen frame ≈ `#3B53A1`. **These are the values used.**
- To check how renders compare with factory values, I sampled the Coral console in a render: about `#EE8687`, against the factory `#FF7378`. Renders come out lighter and less saturated than the stored values, so a real Blue Lite's factory values are probably slightly more saturated. The values used are close enough for the UI. The exact factory numbers could be read from a genuine Blue Lite's CAL0 at `0x4220–0x426F`.

---

## 2. Methodology

1. **Identify the dumps.** Checked the headers. There was no `CAL0` magic, so the files were encrypted. Confirmed `PRODINFO - Copy.bin` was identical to the original.
2. **Find a decrypted source.** Hekate's `prodinfo.dec` already had valid CAL0, with the body SHA-256 correct, so I could map the colour region before having keys. I also confirmed `prodinfo.enc` was byte-identical to `PRODINFO.bin`.
3. **Map the structure.** Hex-dumped `0x4200–0x4300`, worked out the 16-byte block pattern, and verified each block's CRC-16, which confirmed the boundaries. Two stick blocks turned out to be 0x20 bytes long.
4. **Pin down the hardware.** The serial prefix `XJE` means a Switch Lite (EU). The values matched factory Coral. That explained why the stick calibration lives in PRODINFO, and why those blocks must not be touched.
5. **Build the tool** (`tools/decode_prodinfo.py`). It decrypts and re-encrypts with Nintendo XTS, prints the header and serial, checks the SHA-256, patches named colour fields (`--set bezel=RRGGBB`), recalculates each block's CRC-16 and the body SHA-256, re-encrypts, and checks that the encrypted output decrypts back to the patched data.
6. **Test before using real keys.** Ran the patch on a scratch copy with a random key, confirmed only the intended bytes changed, and confirmed the round trip was correct.
7. **Get the key.** Lockpick_RCM v1.9.13, **Dump from SysNAND**, wrote `sd:/switch/prod.keys`. `bis_key_00` decrypted `PRODINFO.bin` to valid CAL0 that matched Hekate's `.dec` in the first 0x8000 bytes.
8. **Patch and verify independently.** Built the patched file, then used separate code to decrypt it and check: magic, SHA-256, all five colour CRCs, exactly 42 bytes changed in the plaintext (32 hash bytes plus 2 × (3 colour + 2 CRC) bytes), only encrypted sectors 0 and 1 changed, and the zero tail kept.
9. **Flash.** Hekate's restore could not write a single partition (see lessons learned). Instead used Hekate **USB Tools → eMMC RAW GPP** with read-only off, then **NxNandManager v5.2 → PRODINFO → Restore** with the file named `PRODINFO.bin`.
10. **Read back.** Dumped PRODINFO from the eMMC with NxNandManager. Its SHA-256 matched the patched file exactly.
11. **Confirm on the console.** Booted normal firmware. The Controllers screen shows a blue console.

---

## 3. Lessons learned

1. **Hekate's restore cannot write a single partition.** *Restore eMMC RAW GPP* only accepts a full `restore/rawnand.bin` or split `rawnand.bin.00…` files. A file in `restore/partitions/` is ignored ("Restore folder is empty. Failed!"). For a single partition, use Hekate UMS (USB Tools) together with NxNandManager.
2. **NxNandManager recognizes partition files by name.** `PRODINFO.patched.enc.bin` was rejected as "Not a valid Nx Storage". The same bytes named `PRODINFO.bin` were accepted.
3. **Read the Hekate menu title before confirming.** *Restore eMMC BOOT0 & BOOT1* was picked by mistake. It did nothing only because `restore/` had no BOOT files. Never leave BOOT0/BOOT1 or a rawnand image in `restore/` unless you mean to write them.
4. **Use the hardware ID to work out the model.** The serial prefix (`XJ*` means Switch Lite) settled it. The header's `0xC` field is not the model.
5. **On a Lite, PRODINFO holds the analog stick calibration.** Edit only the colour blocks.
6. **Every CAL0 edit needs two fixes:** the CRC-16 of each changed block (initial value 0x55AA) and the body SHA-256 at `0x20`. Otherwise the console may reject the calibration data.
7. **Ignore differences in the zero tail.** Decrypting the unwritten area produces tool-specific garbage. Compare only the first 0x8000 bytes, or compare the encrypted files.
8. **Verify with a dry run before touching real hardware.** Test with a random key and a round trip, then do an independent check of the real output, then read back from the eMMC and compare hashes.
9. **Official renders beat photos for colour sampling,** and checking them against a known factory colour (Coral) shows how far off the renders are.
10. **`prod.keys` and decrypted PRODINFO are sensitive data for this console.** Keep them local and private. Delete decrypted copies you don't need.

---

## 4. Recommended working layout

Keep everything below **private and local**. None of it belongs in a public repository.

| Path | Purpose |
|---|---|
| `backups/original/PRODINFO.bin` | Original encrypted PRODINFO. **Restore this to undo.** |
| `backups/original/RAWNAND.bin` | Full eMMC GPP backup (last resort) |
| `flashed/PRODINFO.bin` | The encrypted, patched PRODINFO you flashed |
| `prod.keys` | Console keys. **Never share or upload.** |
| `SHA256SUMS.txt` | Hashes of the files above, so later read-backs can be compared |

### Reverting to the original colour
Use the same method as the flash: Hekate USB Tools (eMMC RAW GPP, read-only off) → NxNandManager → PRODINFO → Restore → `backups/original/PRODINFO.bin`. Then dump it back and check that its SHA-256 matches the original backup.

### Tool usage
```
python tools/decode_prodinfo.py backups/original/PRODINFO.bin --keys prod.keys
python tools/decode_prodinfo.py backups/original/PRODINFO.bin --keys prod.keys --set main1=4359A3 --set bezel=3B53A1
```
Fields: `sub`, `bezel`, `main1`, `main2`, `main3`. Output files are written next to the input file.
