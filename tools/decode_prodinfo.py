"""
Decrypt and inspect a Nintendo Switch PRODINFO (CAL0) dump.

Usage:
    python decode_prodinfo.py PRODINFO.bin --keys path\\to\\prod.keys
    python decode_prodinfo.py PRODINFO.bin --bis0 <64 hex chars>
    python decode_prodinfo.py PRODINFO_decrypted.bin          # already decrypted
    python decode_prodinfo.py prodinfo.dec --keys prod.keys --set bezel=1E90FF --set main1=1E90FF

Writes PRODINFO.dec.bin next to the input and prints the header, serial,
the SHA-256 body-hash check (which proves the key was right), and a hex view
of the colour/settings region so the exact bytes can be located.
"""
import argparse
import hashlib
import re
import struct
import sys
from pathlib import Path

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

SECTOR = 0x4000  # BIS partitions use 0x4000-byte XTS sectors


def load_bis0(keys_path: Path) -> bytes:
    for line in keys_path.read_text(errors="ignore").splitlines():
        m = re.match(r"\s*bis_key_00\s*=\s*([0-9a-fA-F]{64})", line)
        if m:
            return bytes.fromhex(m.group(1))
    sys.exit(f"bis_key_00 not found in {keys_path}")


def xts_decrypt(data: bytes, key: bytes) -> bytes:
    out = bytearray()
    for i in range(0, len(data), SECTOR):
        # Nintendo XTS: tweak is the sector index, big-endian
        tweak = i // SECTOR
        dec = Cipher(algorithms.AES(key), modes.XTS(tweak.to_bytes(16, "big"))).decryptor()
        out += dec.update(data[i:i + SECTOR]) + dec.finalize()
    return bytes(out)


def xts_encrypt(data: bytes, key: bytes) -> bytes:
    out = bytearray()
    for i in range(0, len(data), SECTOR):
        enc = Cipher(algorithms.AES(key), modes.XTS((i // SECTOR).to_bytes(16, "big"))).encryptor()
        out += enc.update(data[i:i + SECTOR]) + enc.finalize()
    return bytes(out)


# 16-byte CAL0 blocks: 4-byte RGBA colour, padding, CRC16 at +0xE
COLOR_FIELDS = {"sub": 0x4220, "bezel": 0x4230, "main1": 0x4240, "main2": 0x4250, "main3": 0x4260}


def crc16(data: bytes) -> int:
    t = [0x0000, 0xCC01, 0xD801, 0x1400, 0xF001, 0x3C00, 0x2800, 0xE401,
         0xA001, 0x6C00, 0x7800, 0xB401, 0x5000, 0x9C01, 0x8801, 0x4400]
    c = 0x55AA
    for b in data:
        c = (c >> 4) ^ t[c & 0xF] ^ t[b & 0xF]
        c = (c >> 4) ^ t[c & 0xF] ^ t[b >> 4]
    return c


def patch_colors(dec: bytes, sets: list[str]) -> bytes:
    buf = bytearray(dec)
    for item in sets:
        name, _, hexcol = item.partition("=")
        if name not in COLOR_FIELDS or not re.fullmatch(r"#?[0-9a-fA-F]{6}", hexcol):
            sys.exit(f"Bad --set '{item}'. Use e.g. bezel=1E90FF; fields: {', '.join(COLOR_FIELDS)}")
        off = COLOR_FIELDS[name]
        old = buf[off:off + 3].hex().upper()
        buf[off:off + 4] = bytes.fromhex(hexcol.lstrip("#")) + b"\xff"
        struct.pack_into("<H", buf, off + 0xE, crc16(buf[off:off + 0xE]))
        print(f"  {name:6} @0x{off:x}: #{old} -> #{hexcol.lstrip('#').upper()}")
    body_size = struct.unpack_from("<I", buf, 8)[0]
    buf[0x20:0x40] = hashlib.sha256(buf[0x40:0x40 + body_size]).digest()
    return bytes(buf)


def hexdump(buf: bytes, base: int, length: int) -> None:
    for off in range(base, base + length, 16):
        row = buf[off:off + 16]
        hx = " ".join(f"{b:02x}" for b in row)
        asc = "".join(chr(b) if 32 <= b < 127 else "." for b in row)
        print(f"  {off:08x}: {hx:<47}  {asc}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("prodinfo", type=Path)
    ap.add_argument("--keys", type=Path, help="prod.keys file containing bis_key_00")
    ap.add_argument("--bis0", help="bis_key_00 as 64 hex chars")
    ap.add_argument("--set", action="append", default=[], metavar="FIELD=RRGGBB",
                    help="patch a colour (sub, bezel, main1, main2, main3); repeatable")
    a = ap.parse_args()

    raw = a.prodinfo.read_bytes()
    if raw[:4] == b"CAL0":
        dec = raw
        print("Input is already decrypted.")
    else:
        key = bytes.fromhex(a.bis0) if a.bis0 else load_bis0(a.keys) if a.keys else None
        if key is None:
            sys.exit("File is encrypted: pass --keys prod.keys or --bis0 <hex>.")
        dec = xts_decrypt(raw, key)
        if dec[:4] != b"CAL0":
            sys.exit("Decryption failed (no CAL0 magic) - wrong bis_key_00 for this console.")
        out = a.prodinfo.with_suffix(".dec.bin")
        out.write_bytes(dec)
        print(f"Decrypted -> {out}")

    version, body_size, model, update_count = struct.unpack_from("<IIHH", dec, 4)
    body_hash = dec[0x20:0x40]
    ok = hashlib.sha256(dec[0x40:0x40 + body_size]).digest() == body_hash
    print(f"\nCAL0 version={version} body_size=0x{body_size:x} model={model} update_count={update_count}")
    print(f"Body SHA-256 check: {'OK' if ok else 'MISMATCH'}")
    print(f"ConfigurationId1 : {dec[0x40:0x5e].split(b'\0')[0].decode(errors='replace')}")
    print(f"SerialNumber     : {dec[0x250:0x268].split(b'\0')[0].decode(errors='replace')}")

    print("\nColour / housing region (0x4200-0x4300):")
    hexdump(dec, 0x4200, 0x100)

    if a.set:
        print("\nPatching colours:")
        patched = patch_colors(dec, a.set)
        stem = a.prodinfo.with_name(a.prodinfo.name.split(".")[0])
        out_dec = stem.with_name(stem.name + ".patched.dec.bin")
        out_dec.write_bytes(patched)
        print(f"Wrote decrypted patch -> {out_dec}")
        key = bytes.fromhex(a.bis0) if a.bis0 else load_bis0(a.keys) if a.keys else None
        if key is None:
            print("No key given: NOT re-encrypted. Pass --keys prod.keys to produce the flashable file.")
            return
        enc = xts_encrypt(patched, key)
        if xts_decrypt(enc, key) != patched:
            sys.exit("Re-encryption round-trip failed; nothing written.")
        out_enc = stem.with_name(stem.name + ".patched.enc.bin")
        out_enc.write_bytes(enc)
        print(f"Wrote encrypted patch -> {out_enc}  (flash this as PRODINFO)")


if __name__ == "__main__":
    main()
