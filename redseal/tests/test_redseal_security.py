"""Automated security, cryptography, tampering, and persistence tests."""

from __future__ import annotations

import ast
from datetime import datetime, timedelta, timezone
from pathlib import Path
import struct

from argon2 import low_level
from cryptography.exceptions import InvalidTag
import pytest

from redseal.core import crypto, generator, health, models, storage
from redseal.utils.clipboard import SecureClipboard

# Faster KDF parameters strictly for unit tests (still within valid bounds).
TEST_KDF = crypto.KdfParams(time_cost=2, memory_cost=19456, parallelism=1)


def _sample_vault() -> models.Vault:
    e1 = models.Entry.create(
        title="Google Primary",
        category="Email & Google",
        url="https://accounts.google.com",
        username="user@example.com",
        password="InitialPassword#1234",
        notes="Recovery code stored offline.",
        custom_fields=[
            models.CustomField(label="Recovery Email", value="backup@example.com", is_secret=False),
            models.CustomField(label="Backup PIN", value="904218", is_secret=True),
        ],
        tags=["primary", "2fa"],
        is_favorite=True,
    )
    e1.update_password("RotatedPassword#5678")
    e1.update_password("CurrentPassword#9012")

    e2 = models.Entry.create(
        title="Bank Checking",
        category="Finance",
        url="https://bank.example.com",
        username="bankuser",
        password="UniqueBank!Password42",
        notes="Account #1234",
    )
    return models.Vault(
        entries=[e1, e2],
        settings=models.VaultSettings(
            auto_lock_minutes=5,
            clipboard_clear_seconds=25,
            lock_on_minimize=True,
        ),
    )


def test_round_trip_encrypt_decrypt_with_history_and_custom_fields(tmp_path: Path) -> None:
    vault_path = tmp_path / "redseal.pvlt"
    vault = _sample_vault()
    password = bytearray(b"CorrectHorseBatteryStaple!99")

    storage.save_vault(vault_path, vault, password, kdf_params=TEST_KDF)
    loaded = storage.load_vault(vault_path, password)

    assert loaded.schema_version == vault.schema_version
    assert loaded.settings == vault.settings
    assert len(loaded.entries) == 2

    g = loaded.find_entry(vault.entries[0].id)
    assert g is not None
    assert g.title == "Google Primary"
    assert g.category == "Email & Google"
    assert g.is_favorite is True
    assert g.tags == ["primary", "2fa"]
    assert g.password == "CurrentPassword#9012"
    assert len(g.custom_fields) == 2
    assert g.custom_fields[1].label == "Backup PIN"
    assert g.custom_fields[1].is_secret is True
    assert g.custom_fields[1].value == "904218"
    assert [h.password for h in g.password_history] == [
        "InitialPassword#1234",
        "RotatedPassword#5678",
    ]


def test_password_history_caps_at_five() -> None:
    entry = models.Entry.create(title="Test", password="pw0")
    for i in range(1, 8):
        entry.update_password(f"pw{i}")
    assert entry.password == "pw7"
    assert [h.password for h in entry.password_history] == [
        "pw2",
        "pw3",
        "pw4",
        "pw5",
        "pw6",
    ]


def test_header_is_exactly_43_bytes_big_endian() -> None:
    assert crypto.HEADER_LEN == 43
    blob = crypto.encrypt_vault_bytes(b"hello", b"pw", kdf_params=TEST_KDF)
    header = crypto.parse_and_validate_header(blob)
    assert header.magic == b"PVLT"
    assert header.version == 1
    assert header.cipher_id == 1
    assert header.time_cost == TEST_KDF.time_cost
    assert header.memory_cost == TEST_KDF.memory_cost
    assert header.parallelism == TEST_KDF.parallelism
    assert len(header.salt) == 16
    assert len(header.nonce) == 12


def test_wrong_password_and_keyfile_authentication_failures(tmp_path: Path) -> None:
    pw = b"MasterSecret!2027"
    kf_path = tmp_path / "vault.key"
    wrong_kf_path = tmp_path / "wrong.key"
    kf = crypto.generate_keyfile(kf_path)
    wrong_kf = crypto.generate_keyfile(wrong_kf_path)
    assert len(kf) == 32

    blob = crypto.encrypt_vault_bytes(b'{"ok":true}', pw, keyfile_bytes=kf, kdf_params=TEST_KDF)
    assert crypto.decrypt_vault_bytes(blob, pw, keyfile_bytes=kf) == b'{"ok":true}'

    # Wrong password with correct keyfile
    with pytest.raises(crypto.VaultAuthenticationError) as exc_info:
        crypto.decrypt_vault_bytes(blob, b"WrongPassword", keyfile_bytes=kf)
    assert isinstance(exc_info.value.__cause__, InvalidTag)

    # Correct password with wrong keyfile
    with pytest.raises(crypto.VaultAuthenticationError) as exc_info:
        crypto.decrypt_vault_bytes(blob, pw, keyfile_bytes=wrong_kf)
    assert isinstance(exc_info.value.__cause__, InvalidTag)

    # Correct password missing required keyfile
    with pytest.raises(crypto.VaultAuthenticationError) as exc_info:
        crypto.decrypt_vault_bytes(blob, pw, keyfile_bytes=None)
    assert isinstance(exc_info.value.__cause__, InvalidTag)

    # Vault encrypted without keyfile fails if extra keyfile is supplied
    blob_no_kf = crypto.encrypt_vault_bytes(b'{"ok":true}', pw, kdf_params=TEST_KDF)
    with pytest.raises(crypto.VaultAuthenticationError) as exc_info:
        crypto.decrypt_vault_bytes(blob_no_kf, pw, keyfile_bytes=kf)
    assert isinstance(exc_info.value.__cause__, InvalidTag)


def test_single_bit_flip_in_every_section_fails_integrity() -> None:
    pw = b"IntegrityCheck!Password"
    # Choose params where flipping LSB keeps values inside valid bounds
    # so we prove AAD authentication rejects header tampering via InvalidTag.
    params = crypto.KdfParams(time_cost=3, memory_cost=65536, parallelism=4)
    blob = bytearray(crypto.encrypt_vault_bytes(b"sensitive payload", pw, kdf_params=params))

    # Header layout:
    # 0..3   magic ("PVLT")
    # 4      version
    # 5      cipher_id
    # 6..9   time_cost (uint32 BE) -> byte 9 LSB flips 3 <-> 2 (in bounds)
    # 10..13 memory_cost (uint32 BE) -> byte 13 LSB flips 65536 <-> 65537 (in bounds)
    # 14     parallelism (uint8) -> byte 14 LSB flips 4 <-> 5 (in bounds)
    # 15..30 salt (16B)
    # 31..42 nonce (12B)
    # 43..-17 ciphertext
    # -16..-1 GCM tag

    # Format fields reject cleanly via VaultFormatError
    for idx in (0, 4, 5):
        tampered = bytearray(blob)
        tampered[idx] ^= 0x01
        with pytest.raises(crypto.VaultFormatError):
            crypto.decrypt_vault_bytes(bytes(tampered), pw)

    # Authenticated header params, salt, nonce, ciphertext, and tag MUST raise InvalidTag
    for idx in (9, 13, 14, 15, 22, 30, 31, 37, 42, 43, len(blob) - 17, len(blob) - 16, len(blob) - 1):
        tampered = bytearray(blob)
        tampered[idx] ^= 0x01
        with pytest.raises(crypto.VaultAuthenticationError) as exc_info:
            crypto.decrypt_vault_bytes(bytes(tampered), pw)
        assert isinstance(exc_info.value.__cause__, InvalidTag), f"Failed at byte offset {idx}"


@pytest.mark.parametrize(
    "time_cost,memory_cost,parallelism",
    [
        (1, 65536, 4),        # time too low
        (21, 65536, 4),       # time too high
        (3, 19455, 4),        # memory too low
        (3, 524289, 4),       # memory too high
        (3, 0xFFFFFFFF, 4),   # extreme memory DoS
        (3, 65536, 0),        # parallelism too low
        (3, 65536, 17),       # parallelism too high
    ],
)
def test_extreme_argon2id_params_rejected_before_kdf(
    monkeypatch: pytest.MonkeyPatch,
    time_cost: int,
    memory_cost: int,
    parallelism: int,
) -> None:
    called = False

    def _fail_if_called(*args, **kwargs):
        nonlocal called
        called = True
        raise AssertionError("Argon2id should not be invoked for invalid header params!")

    monkeypatch.setattr(low_level, "hash_secret_raw", _fail_if_called)

    bad_header = struct.pack(
        ">4sBBIIB16s12s",
        crypto.MAGIC,
        crypto.FORMAT_VERSION,
        crypto.CIPHER_AES_256_GCM,
        time_cost,
        memory_cost,
        parallelism,
        b"\x01" * 16,
        b"\x02" * 12,
    )
    fake_blob = bad_header + (b"\x00" * 32)

    with pytest.raises(crypto.VaultFormatError):
        crypto.decrypt_vault_bytes(fake_blob, b"password")
    assert called is False


def test_saving_identical_data_uses_fresh_salt_nonce_ciphertext() -> None:
    pw = b"SamePassword"
    data = b'{"entries":[]}'
    blob1 = crypto.encrypt_vault_bytes(data, pw, kdf_params=TEST_KDF)
    blob2 = crypto.encrypt_vault_bytes(data, pw, kdf_params=TEST_KDF)

    h1 = crypto.parse_and_validate_header(blob1)
    h2 = crypto.parse_and_validate_header(blob2)

    assert h1.salt != h2.salt
    assert h1.nonce != h2.nonce
    assert blob1[crypto.HEADER_LEN :] != blob2[crypto.HEADER_LEN :]


def test_atomic_save_rolling_backups_and_no_tmp_leftover(tmp_path: Path) -> None:
    vault_path = tmp_path / "redseal.pvlt"
    vault = _sample_vault()
    pw = b"BackupTest!2027"

    # First save creates redseal.pvlt (no prior file to back up yet)
    storage.save_vault(vault_path, vault, pw, kdf_params=TEST_KDF)
    assert vault_path.exists()
    assert not vault_path.with_name("redseal.pvlt.tmp").exists()

    # 7 more saves should produce 7 backups pruned down to 5
    for i in range(7):
        vault.entries[0].notes = f"revision {i}"
        storage.save_vault(vault_path, vault, pw, kdf_params=TEST_KDF)
        assert not vault_path.with_name("redseal.pvlt.tmp").exists()

    backups_dir = tmp_path / "backups"
    backups = sorted(backups_dir.glob("redseal_*.pvlt"))
    assert len(backups) == storage.MAX_BACKUPS == 5
    assert list(tmp_path.glob("*.tmp")) == []


def test_atomic_save_cleans_tmp_on_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    vault_path = tmp_path / "redseal.pvlt"
    vault = _sample_vault()
    pw = b"AtomicFail!2027"

    storage.save_vault(vault_path, vault, pw, kdf_params=TEST_KDF)
    original_bytes = vault_path.read_bytes()

    # Simulate verification failure during save
    monkeypatch.setattr(
        storage,
        "decrypt_vault_bytes",
        lambda *args, **kwargs: (_ for _ in ()).throw(crypto.VaultAuthenticationError("boom")),
    )
    with pytest.raises(crypto.VaultAuthenticationError):
        storage.save_vault(vault_path, vault, pw, kdf_params=TEST_KDF)

    assert vault_path.read_bytes() == original_bytes
    assert not vault_path.with_name("redseal.pvlt.tmp").exists()


def test_export_backup_and_change_master_password(tmp_path: Path) -> None:
    vault_path = tmp_path / "redseal.pvlt"
    export_path = tmp_path / "usb" / "redseal_backup.pvlt"
    vault = _sample_vault()
    old_pw = b"OldMaster!2027"
    new_pw = b"NewMaster!2028#Strong"

    storage.save_vault(vault_path, vault, old_pw, kdf_params=TEST_KDF)
    storage.export_backup(vault_path, export_path)
    assert export_path.read_bytes() == vault_path.read_bytes()

    # Wrong current password fails
    with pytest.raises(crypto.VaultAuthenticationError):
        storage.change_master_password(vault_path, b"WrongOld", new_pw, kdf_params=TEST_KDF)

    storage.change_master_password(vault_path, old_pw, new_pw, kdf_params=TEST_KDF)

    with pytest.raises(crypto.VaultAuthenticationError):
        storage.load_vault(vault_path, old_pw)

    reloaded = storage.load_vault(vault_path, new_pw)
    assert len(reloaded.entries) == 2


def test_generator_constraints_and_strength_estimator() -> None:
    pw = generator.generate_password(
        length=24,
        use_upper=True,
        use_lower=True,
        use_digits=True,
        use_symbols=True,
        exclude_ambiguous=True,
    )
    assert len(pw) == 24
    assert any(c.isupper() for c in pw)
    assert any(c.islower() for c in pw)
    assert any(c.isdigit() for c in pw)
    assert any(c in generator.SYMBOLS for c in pw)
    assert not any(c in generator.AMBIGUOUS_CHARS for c in pw)

    strength = generator.estimate_strength(pw)
    assert strength.entropy_bits >= 80.0
    assert strength.label == "Very Strong"

    assert generator.estimate_strength("abc").label == "Weak"

    with pytest.raises(ValueError):
        generator.generate_password(length=8)
    with pytest.raises(ValueError):
        generator.generate_password(
            length=16, use_upper=False, use_lower=False, use_digits=False, use_symbols=False
        )

    phrase = generator.generate_passphrase(
        word_count=6, separator="-", capitalize=True, include_number=True
    )
    parts = phrase.split("-")
    assert len(parts) == 6
    assert any(any(ch.isdigit() for ch in p) for p in parts)


def test_health_audit_detects_reused_weak_and_old_and_ignores_trash() -> None:
    now = datetime(2027, 1, 1, tzinfo=timezone.utc)
    old_ts = (now - timedelta(days=400)).isoformat()

    e1 = models.Entry.create(title="Site A", password="SharedPassword!123")
    e2 = models.Entry.create(title="Site B", password="SharedPassword!123")
    e_weak = models.Entry.create(title="Weak Site", password="short")
    e_old = models.Entry.create(title="Old Site", password="VeryStrong!OldPassword99")
    e_old.password_updated_at = old_ts
    e_trashed = models.Entry.create(title="Trashed", password="SharedPassword!123")
    e_trashed.is_trashed = True

    vault = models.Vault(entries=[e1, e2, e_weak, e_old, e_trashed])
    report = health.audit_vault(vault, old_days=365, now=now)

    assert len(report.reused_groups) == 1
    assert {e.title for e in report.reused_groups[0]} == {"Site A", "Site B"}
    assert [e.title for e, _ in report.weak_entries] == ["Weak Site"]
    assert [(e.title, days) for e, days in report.old_entries] == [("Old Site", 400)]
    assert report.flagged_entry_count == 4

    # An entry that is both weak and reused is counted only once in flagged_entry_count
    e_dup1 = models.Entry.create(title="Dup Weak 1", password="123")
    e_dup2 = models.Entry.create(title="Dup Weak 2", password="123")
    dup_report = health.audit_vault(models.Vault(entries=[e_dup1, e_dup2]), now=now)
    assert len(dup_report.reused_groups) == 1
    assert len(dup_report.weak_entries) == 2
    assert dup_report.flagged_entry_count == 2


def test_zeroize_clears_bytearray() -> None:
    buf = bytearray(b"super-secret-key-material-32byte")
    crypto.zeroize(buf)
    assert all(b == 0 for b in buf)


def test_core_has_no_gui_or_forbidden_crypto_imports() -> None:
    core_dir = Path(__file__).resolve().parent.parent / "core"
    forbidden = {"PySide6", "PyQt5", "PyQt6", "tkinter", "random", "requests", "urllib", "socket", "http"}
    for py_file in core_dir.glob("*.py"):
        source = py_file.read_text(encoding="utf-8")
        tree = ast.parse(source, filename=str(py_file))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    root = alias.name.split(".")[0]
                    assert root not in forbidden, f"{py_file.name} imports forbidden module {alias.name}"
            elif isinstance(node, ast.ImportFrom) and node.module:
                root = node.module.split(".")[0]
                assert root not in forbidden, f"{py_file.name} imports forbidden module {node.module}"
        assert "md5" not in source.lower()
        assert "sha1" not in source.lower()


def test_secure_clipboard_conditional_clear_only_when_hash_matches() -> None:
    class FakeBackend:
        def __init__(self) -> None:
            self.value: str | None = None
            self.last_is_secret: bool | None = None
            self.clear_count = 0

        def set_text(self, text: str, is_secret: bool) -> None:
            self.value = text
            self.last_is_secret = is_secret

        def get_text(self) -> str | None:
            return self.value

        def clear(self) -> None:
            self.value = None
            self.clear_count += 1

    scheduled: list = []
    backend = FakeBackend()
    clip = SecureClipboard(
        backend=backend,
        schedule_fn=lambda secs, cb: scheduled.append((secs, cb)),
        cancel_fn=lambda: None,
    )

    # Matching content -> cleared
    clip.copy("SecretPassword!42", is_secret=True, clear_after_seconds=30)
    assert backend.last_is_secret is True
    assert backend.value == "SecretPassword!42"
    assert scheduled and scheduled[-1][0] == 30
    assert clip.clear_if_matching() is True
    assert backend.value is None
    assert backend.clear_count == 1

    # User copied something else in the meantime -> untouched
    clip.copy("AnotherSecret!99", is_secret=True, clear_after_seconds=30)
    backend.value = "UserCopiedSomethingElse"
    assert clip.clear_if_matching() is False
    assert backend.value == "UserCopiedSomethingElse"
    assert backend.clear_count == 1

    # Non-secret copy (username) -> not scheduled for auto-clear
    scheduled.clear()
    clip.copy("user@example.com", is_secret=False, clear_after_seconds=30)
    assert backend.last_is_secret is False
    assert scheduled == []
    assert clip.clear_if_matching() is False


def test_custom_categories_persist_dedupe_and_clear(tmp_path: Path) -> None:
    vault_path = tmp_path / "redseal.pvlt"
    vault = models.Vault()

    assert vault.add_category("  Crypto  ") == "Crypto"
    assert vault.add_category("crypto") == "Crypto"  # case-insensitive dedupe
    assert vault.add_category("FINANCE") == "Finance"  # built-in dedupe
    with pytest.raises(ValueError):
        vault.add_category("   ")

    entry = models.Entry.create(title="Hardware Wallet", category="Crypto", password="Strong!Password123")
    vault.entries.append(entry)

    cats = vault.all_categories()
    assert "Crypto" in cats
    assert cats[-1] == "Other"
    assert cats.count("Crypto") == 1

    pw = b"CategoryTest!2027"
    storage.save_vault(vault_path, vault, pw, kdf_params=TEST_KDF)
    loaded = storage.load_vault(vault_path, pw)

    assert "Crypto" in loaded.custom_categories
    assert loaded.entries[0].category == "Crypto"
    assert loaded.all_categories()[-1] == "Other"

    loaded.clear_sensitive_data()
    assert loaded.custom_categories == []
    assert loaded.entries == []


