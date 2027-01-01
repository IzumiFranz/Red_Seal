"""Cryptographic primitives for the offline password vault.

Uses only audited libraries:
- argon2-cffi (Argon2id) for key derivation
- cryptography (AESGCM) for AES-256-GCM authenticated encryption
- stdlib secrets, hashlib.sha256, and hmac

Strictly decoupled from any GUI framework.
"""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import hmac
import os
from pathlib import Path
import secrets
import struct

from argon2 import low_level
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

MAGIC = b"PVLT"
FORMAT_VERSION = 1
CIPHER_AES_256_GCM = 1

DEFAULT_TIME_COST = 3
DEFAULT_MEMORY_COST = 65536  # 64 MiB in KiB
DEFAULT_PARALLELISM = 4

MIN_MEMORY_COST = 19456      # 19 MiB in KiB
MAX_MEMORY_COST = 524288     # 512 MiB in KiB
MIN_TIME_COST = 2
MAX_TIME_COST = 20
MIN_PARALLELISM = 1
MAX_PARALLELISM = 16

KEY_LEN = 32
SALT_LEN = 16
NONCE_LEN = 12
GCM_TAG_LEN = 16

# 43-byte big-endian header:
#   4s  magic ("PVLT")
#   B   format version (1)
#   B   cipher ID (1 = AES-256-GCM)
#   I   Argon2id time cost (uint32)
#   I   Argon2id memory cost in KiB (uint32)
#   B   Argon2id parallelism (uint8)
#   16s salt
#   12s nonce
HEADER_STRUCT = struct.Struct(">4sBBIIB16s12s")
HEADER_LEN = HEADER_STRUCT.size  # 43 bytes


class VaultCryptoError(Exception):
    """Base error for vault cryptography and format failures."""


class VaultFormatError(VaultCryptoError):
    """Raised when the vault header or structure is invalid or out of bounds."""


class VaultAuthenticationError(VaultCryptoError):
    """Raised when decryption/authentication fails (wrong secret or tampered data)."""


@dataclass(frozen=True)
class KdfParams:
    time_cost: int = DEFAULT_TIME_COST
    memory_cost: int = DEFAULT_MEMORY_COST
    parallelism: int = DEFAULT_PARALLELISM

    def validate(self) -> None:
        if not (MIN_MEMORY_COST <= self.memory_cost <= MAX_MEMORY_COST):
            raise VaultFormatError(
                f"Argon2id memory cost out of bounds: {self.memory_cost} KiB "
                f"(allowed: {MIN_MEMORY_COST}..{MAX_MEMORY_COST})."
            )
        if not (MIN_TIME_COST <= self.time_cost <= MAX_TIME_COST):
            raise VaultFormatError(
                f"Argon2id time cost out of bounds: {self.time_cost} "
                f"(allowed: {MIN_TIME_COST}..{MAX_TIME_COST})."
            )
        if not (MIN_PARALLELISM <= self.parallelism <= MAX_PARALLELISM):
            raise VaultFormatError(
                f"Argon2id parallelism out of bounds: {self.parallelism} "
                f"(allowed: {MIN_PARALLELISM}..{MAX_PARALLELISM})."
            )


@dataclass(frozen=True)
class VaultHeader:
    magic: bytes
    version: int
    cipher_id: int
    time_cost: int
    memory_cost: int
    parallelism: int
    salt: bytes
    nonce: bytes

    def pack(self) -> bytes:
        return HEADER_STRUCT.pack(
            self.magic,
            self.version,
            self.cipher_id,
            self.time_cost,
            self.memory_cost,
            self.parallelism,
            self.salt,
            self.nonce,
        )

    @property
    def kdf_params(self) -> KdfParams:
        return KdfParams(
            time_cost=self.time_cost,
            memory_cost=self.memory_cost,
            parallelism=self.parallelism,
        )


def zeroize(buf: bytearray | None) -> None:
    """Overwrite every byte in a mutable bytearray with zero."""
    if buf is None:
        return
    for i in range(len(buf)):
        buf[i] = 0


def generate_keyfile(path: Path) -> bytes:
    """Generate a 32-byte random keyfile and write it atomically to disk."""
    key_bytes = secrets.token_bytes(KEY_LEN)
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = target.with_name(target.name + ".tmp")
    try:
        with open(tmp_path, "wb") as f:
            f.write(key_bytes)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_path, target)
    except Exception:
        if tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass
        raise
    return key_bytes


def combine_secret(
    password: bytes | bytearray,
    keyfile_bytes: bytes | bytearray | None = None,
) -> bytearray:
    """Combine Master Password and optional keyfile bytes via HMAC-SHA256."""
    if keyfile_bytes is not None:
        kf_digest = hashlib.sha256(bytes(keyfile_bytes)).digest()
        combined = hmac.new(kf_digest, bytes(password), hashlib.sha256).digest()
        return bytearray(combined)
    return bytearray(password)


def validate_header_bounds(header: VaultHeader) -> None:
    """Validate header fields and Argon2id parameter bounds before invoking KDF."""
    if header.magic != MAGIC:
        raise VaultFormatError("Invalid vault file: magic bytes mismatch.")
    if header.version != FORMAT_VERSION:
        raise VaultFormatError(f"Unsupported vault format version: {header.version}.")
    if header.cipher_id != CIPHER_AES_256_GCM:
        raise VaultFormatError(f"Unsupported cipher ID: {header.cipher_id}.")
    header.kdf_params.validate()


def parse_and_validate_header(blob: bytes) -> VaultHeader:
    """Parse the 43-byte vault header and enforce strict bounds validation."""
    min_size = HEADER_LEN + GCM_TAG_LEN
    if len(blob) < min_size:
        raise VaultFormatError(
            f"Vault data too short: {len(blob)} bytes (minimum {min_size})."
        )
    magic, version, cipher_id, time_cost, memory_cost, parallelism, salt, nonce = (
        HEADER_STRUCT.unpack_from(blob, 0)
    )
    header = VaultHeader(
        magic=magic,
        version=version,
        cipher_id=cipher_id,
        time_cost=time_cost,
        memory_cost=memory_cost,
        parallelism=parallelism,
        salt=salt,
        nonce=nonce,
    )
    validate_header_bounds(header)
    return header


def derive_key(
    password: bytes | bytearray,
    salt: bytes,
    kdf_params: KdfParams | None = None,
    keyfile_bytes: bytes | bytearray | None = None,
) -> bytearray:
    """Derive a 32-byte key in a mutable bytearray using Argon2id."""
    params = kdf_params or KdfParams()
    params.validate()
    if len(salt) != SALT_LEN:
        raise VaultFormatError(f"Invalid salt length: {len(salt)} (expected {SALT_LEN}).")

    combined = combine_secret(password, keyfile_bytes)
    try:
        raw_key = low_level.hash_secret_raw(
            secret=bytes(combined),
            salt=salt,
            time_cost=params.time_cost,
            memory_cost=params.memory_cost,
            parallelism=params.parallelism,
            hash_len=KEY_LEN,
            type=low_level.Type.ID,
        )
        return bytearray(raw_key)
    finally:
        zeroize(combined)


def encrypt_vault_bytes(
    plaintext: bytes,
    password: bytes | bytearray,
    keyfile_bytes: bytes | bytearray | None = None,
    kdf_params: KdfParams | None = None,
) -> bytes:
    """Encrypt plaintext with a fresh salt, fresh nonce, and authenticated header."""
    params = kdf_params or KdfParams()
    params.validate()

    salt = secrets.token_bytes(SALT_LEN)
    nonce = secrets.token_bytes(NONCE_LEN)
    header = VaultHeader(
        magic=MAGIC,
        version=FORMAT_VERSION,
        cipher_id=CIPHER_AES_256_GCM,
        time_cost=params.time_cost,
        memory_cost=params.memory_cost,
        parallelism=params.parallelism,
        salt=salt,
        nonce=nonce,
    )
    header_bytes = header.pack()

    key = derive_key(password, salt, params, keyfile_bytes)
    try:
        aesgcm = AESGCM(bytes(key))
        ciphertext = aesgcm.encrypt(nonce, plaintext, header_bytes)
        return header_bytes + ciphertext
    finally:
        zeroize(key)


def decrypt_vault_bytes(
    blob: bytes,
    password: bytes | bytearray,
    keyfile_bytes: bytes | bytearray | None = None,
) -> bytes:
    """Validate header bounds, derive key with Argon2id, and decrypt AES-256-GCM."""
    header = parse_and_validate_header(blob)
    header_bytes = blob[:HEADER_LEN]
    ciphertext = blob[HEADER_LEN:]

    key = derive_key(password, header.salt, header.kdf_params, keyfile_bytes)
    try:
        aesgcm = AESGCM(bytes(key))
        return aesgcm.decrypt(header.nonce, ciphertext, header_bytes)
    except InvalidTag as exc:
        raise VaultAuthenticationError(
            "Authentication failed: invalid master password, keyfile, or tampered data."
        ) from exc
    finally:
        zeroize(key)
