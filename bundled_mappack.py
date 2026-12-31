"""Encrypted definition-only asset. No original BIN or KP data.
The desktop needs the bundled key to read this asset without asking users.
Encryption discourages casual copying, not a determined reverse engineer.
"""
from pathlib import Path
import struct,zlib
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.exceptions import InvalidTag

RESOURCE=Path(__file__).resolve().parent/"assets"/"catalog"/"7d51b18c4e9a2f60.rsc"
_MAGIC=b"DTSMP01"
_KEY=bytes.fromhex("bc66bd99e3b4a97ca7a2a2d5112676b40f95f6321d793ffea7f738a373528096")
_SIZE=196608
_MAX_RAW=2*1024*1024

def load(path=None):
    p=Path(path) if path is not None else RESOURCE
    with p.open("rb") as stream:
        blob=stream.read(len(_MAGIC)+12+_SIZE+16+1)
    if len(blob)!=len(_MAGIC)+12+_SIZE+16 or not blob.startswith(_MAGIC):
        raise ValueError("Bundled MapPack resource is incomplete.")
    at=len(_MAGIC)
    try:payload=AESGCM(_KEY).decrypt(blob[at:at+12],blob[at+12:],_MAGIC)
    except InvalidTag as exc:raise ValueError("Bundled MapPack authentication failed. Update or reinstall.") from exc
    n=struct.unpack_from(">I",payload)[0]
    if not 0<n<=len(payload)-4:raise ValueError("Invalid MapPack length.")
    try:
        inflater=zlib.decompressobj()
        raw=inflater.decompress(payload[4:4+n],_MAX_RAW+1)
    except zlib.error as exc:raise ValueError("Invalid MapPack compression.") from exc
    if len(raw)>_MAX_RAW or not inflater.eof or inflater.unused_data:
        raise ValueError("Invalid MapPack catalog.")
    return raw
