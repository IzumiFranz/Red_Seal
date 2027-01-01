"""Crash-proof atomic persistence and rolling backups for .pvlt vault files.

Strictly decoupled from any GUI framework.
"""

from __future__ import annotations

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import shutil

from .crypto import (
    KdfParams,
    decrypt_vault_bytes,
    encrypt_vault_bytes,
    parse_and_validate_header,
)
from .models import Vault

MAX_BACKUPS = 5
BACKUP_PREFIX = "redseal_"
BACKUP_SUFFIX = ".pvlt"


def _prune_backups(backups_dir: Path, max_keep: int = MAX_BACKUPS) -> None:
    """Keep only the most recent `max_keep` backup snapshots."""
    snapshots = sorted(
        backups_dir.glob(f"{BACKUP_PREFIX}*{BACKUP_SUFFIX}"),
        key=lambda p: p.name,
    )
    if len(snapshots) <= max_keep:
        return
    for old_file in snapshots[:-max_keep]:
        try:
            old_file.unlink()
        except OSError:
            pass


def _create_backup(vault_path: Path, max_keep: int = MAX_BACKUPS) -> Path:
    """Copy the current vault file into `backups/` and prune older snapshots."""
    backups_dir = vault_path.parent / "backups"
    backups_dir.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    candidate = backups_dir / f"{BACKUP_PREFIX}{timestamp}{BACKUP_SUFFIX}"
    counter = 1
    while candidate.exists():
        candidate = backups_dir / f"{BACKUP_PREFIX}{timestamp}_{counter:02d}{BACKUP_SUFFIX}"
        counter += 1

    shutil.copy2(vault_path, candidate)
    _prune_backups(backups_dir, max_keep=max_keep)
    return candidate


def _cleanup_tmp(tmp_path: Path) -> None:
    if tmp_path.exists():
        try:
            tmp_path.unlink()
        except OSError:
            pass


def save_vault(
    vault_path: Path,
    vault: Vault,
    password: bytes | bytearray,
    keyfile_bytes: bytes | bytearray | None = None,
    kdf_params: KdfParams | None = None,
) -> None:
    """Persist the vault atomically with integrity verification and rolling backups.

    Pipeline:
    1. Serialize vault JSON (UTF-8) and encrypt with fresh salt and nonce.
    2. Write to `<vault_path>.tmp`, flush, and fsync.
    3. Immediately read back `<vault_path>.tmp` and test-decrypt in memory.
    4. If `<vault_path>` already exists, copy it to `backups/` and keep the latest 5.
    5. Atomically swap `<vault_path>.tmp` into place via `os.replace`.
    """
    target = Path(vault_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = target.with_name(target.name + ".tmp")

    plaintext = json.dumps(vault.to_dict(), ensure_ascii=False, indent=2).encode("utf-8")
    encrypted = encrypt_vault_bytes(
        plaintext=plaintext,
        password=password,
        keyfile_bytes=keyfile_bytes,
        kdf_params=kdf_params,
    )

    try:
        with open(tmp_path, "wb") as f:
            f.write(encrypted)
            f.flush()
            os.fsync(f.fileno())

        # Read back and verify integrity before touching the live vault file.
        verify_blob = tmp_path.read_bytes()
        verify_plain = decrypt_vault_bytes(verify_blob, password, keyfile_bytes)
        Vault.from_dict(json.loads(verify_plain.decode("utf-8")))

        if target.exists():
            _create_backup(target, max_keep=MAX_BACKUPS)

        os.replace(tmp_path, target)
    except Exception:
        _cleanup_tmp(tmp_path)
        raise


def load_vault(
    vault_path: Path,
    password: bytes | bytearray,
    keyfile_bytes: bytes | bytearray | None = None,
) -> Vault:
    """Load, verify, decrypt, and deserialize a vault file."""
    target = Path(vault_path)
    blob = target.read_bytes()
    plaintext = decrypt_vault_bytes(blob, password, keyfile_bytes)
    data = json.loads(plaintext.decode("utf-8"))
    return Vault.from_dict(data)


def export_backup(source_path: Path, dest_path: Path) -> None:
    """Write a verified atomic copy of an encrypted vault file to `dest_path`."""
    source = Path(source_path)
    dest = Path(dest_path)
    blob = source.read_bytes()
    parse_and_validate_header(blob)

    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = dest.with_name(dest.name + ".tmp")
    try:
        with open(tmp_path, "wb") as f:
            f.write(blob)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_path, dest)
    except Exception:
        _cleanup_tmp(tmp_path)
        raise


def change_master_password(
    vault_path: Path,
    current_password: bytes | bytearray,
    new_password: bytes | bytearray,
    current_keyfile_bytes: bytes | bytearray | None = None,
    new_keyfile_bytes: bytes | bytearray | None = None,
    kdf_params: KdfParams | None = None,
) -> Vault:
    """Verify current credentials and atomically re-encrypt the vault with new ones."""
    vault = load_vault(vault_path, current_password, current_keyfile_bytes)
    save_vault(
        vault_path=vault_path,
        vault=vault,
        password=new_password,
        keyfile_bytes=new_keyfile_bytes,
        kdf_params=kdf_params,
    )
    return vault
