# Redseal

**Redseal** is a 100% offline, single-user desktop password manager for Windows built with Python 3.11+ and PySide6. It keeps high-value logins sealed locally on your own machine—with zero networking, zero telemetry, zero update checks, and zero cloud accounts.

## Features

- **Strictly offline architecture** — Zero network imports or cloud SDKs. Packaged Windows builds also exclude and strip `Qt6Network.dll`.
- **Authenticated vault format (`.pvlt`)** — Single encrypted binary file using audited libraries only (`argon2-cffi`, `cryptography`, and Python's `secrets`).
- **Crash-proof atomic saves & rolling backups** — Every save writes to a `.tmp` file, calls `flush()` + `os.fsync()`, test-decrypts in memory, backs up the previous vault (keeping the latest 5 snapshots in `backups/`), and swaps atomically via `os.replace()`.
- **Optional 32-byte keyfile** — Pair your Master Password with a local random keyfile combined via HMAC-SHA256.
- **Windows clipboard protection** — Registers Win32 exclusion formats (`ExcludeClipboardContentFromMonitorProcessing`, `Clipboard Viewer Ignore`, `CanIncludeInClipboardHistory = 0`, `CanUploadToCloudClipboard = 0`) so copied secrets stay out of `Win+V` history and cloud clipboard, plus conditional SHA-256 auto-clear (default 30s).
- **Inactivity auto-lock & memory hygiene** — Global Qt activity filter locks after idle timeout (default 3m), optional lock-on-minimize, `Ctrl+L` manual lock, mutable `bytearray` key zeroization, widget clearing, and `gc.collect()`.
- **Offline tools** — CSPRNG password & Diceware passphrase generator with entropy estimator, automatic password history (last 5 old passwords per entry), custom categories, soft-delete Trash, and a strictly local Password Health audit (weak, reused, and over-365-days checks).
- **Warm Paper & Crimson desktop UI** — Frameless Windows 11 shell with integrated window controls, pure typographic entry list & detail view, centered search (`Ctrl+F`), and inline Sidebar-Swap Settings.

## Cryptography & Vault Format

Each `.pvlt` file begins with a **43-byte big-endian header** (`struct.Struct(">4sBBIIB16s12s")`):

| Field | Size | Details |
| --- | --- | --- |
| Magic bytes | 4 B | `PVLT` |
| Format version | 1 B | `1` (`uint8`) |
| Cipher ID | 1 B | `1` = AES-256-GCM (`uint8`) |
| Argon2id time cost | 4 B | Default `3` (validated `2..20`) |
| Argon2id memory cost | 4 B | Default `65536` KiB / 64 MiB (validated `19456..524288` KiB) |
| Argon2id parallelism | 1 B | Default `4` (validated `1..16`) |
| Salt | 16 B | Fresh `secrets.token_bytes(16)` on every save |
| Nonce | 12 B | Fresh `secrets.token_bytes(12)` on every save |
| Ciphertext + Tag | var | UTF-8 JSON payload + 16-byte GCM authentication tag |

- **Header authentication (AAD):** The entire 43-byte header is passed as `associated_data` into `AESGCM.encrypt()` and `AESGCM.decrypt()`, so flipping any single bit in the header, salt, nonce, ciphertext, or tag raises an integrity failure (`InvalidTag`).
- **Pre-KDF bounds validation:** Header KDF parameters are validated before invoking Argon2id so a corrupted or malicious file cannot freeze the machine.
- **No recovery backdoor:** There is no password reset mechanism. Store your Master Password (and any keyfile backup) safely offline.

## Project Structure

```text
redseal/
├── __main__.py                 # Enables `python -m redseal`
├── main.py                     # Entry point, frameless shell, lock controller, idle filter
├── core/                       # Zero GUI or network imports (headless & auditable)
│   ├── crypto.py               # Argon2id KDF, AES-256-GCM, keyfile HMAC, zeroize
│   ├── storage.py              # .pvlt atomic saves, test-decrypt verify, rolling backups
│   ├── models.py               # Vault, Entry, CustomField, PasswordHistory, Settings
│   ├── generator.py            # CSPRNG password & passphrase generator + entropy estimator
│   └── health.py               # Offline weak / reused / old password audit
├── utils/
│   └── clipboard.py            # Win32 Win+V exclusion + SHA-256 conditional auto-clear
├── ui/
│   ├── theme.py                # Warm Paper & Crimson theme, QPainter icons, shared widgets
│   ├── unlock_view.py          # Compact frameless Setup & Unlock card
│   ├── vault_view.py           # Main workspace, inline health view, sidebar-swap host
│   ├── entry_dialog.py         # Add / Edit entry modal
│   ├── generator_dialog.py     # Standalone password / passphrase generator modal
│   └── settings_dialog.py      # Inline 3-section Settings panel & dialog wrapper
└── tests/
    └── test_redseal_security.py
packaging/
├── requirements-build.txt      # Build-only dependency (pyinstaller>=6.0)
├── generate_icon.py            # Generates multi-size packaging/redseal.ico
├── redseal.spec                # Offline PyInstaller --onedir spec (strips Qt6Network.dll)
├── redseal.iss                 # Per-user Inno Setup 6 installer script (no Admin required)
├── build.ps1                   # Build EXE + self-check + ZIP + Setup EXE + SHA256SUMS.txt
└── install_local.ps1           # Local per-user Desktop & Start Menu shortcut installer
```

## Running from Source

```powershell
# Create virtual environment and install runtime dependencies
python -m venv env
.\env\Scripts\pip.exe install -r requirements.txt

# Launch Redseal
.\env\Scripts\python.exe -m redseal

# Run automated security & crypto tests
.\env\Scripts\pytest.exe -v
```

When running from source, Redseal stores the default vault at `.\redseal.pvlt`. When running as the packaged `Redseal.exe`, the default vault is stored separately from the application files at `%LOCALAPPDATA%\Redseal\redseal.pvlt` (so upgrading or uninstalling never touches your vault). You can also open any `.pvlt` file via Settings → **Open / Switch Vault** or by passing its path on the command line.

## Building Windows Releases

```powershell
# Install build-only dependency
.\env\Scripts\pip.exe install -r packaging\requirements-build.txt

# Optional: install Inno Setup 6 to also compile Redseal-1.0.0-Setup.exe
winget install --id JRSoftware.InnoSetup --scope user

# Build portable bundle, ZIP, Setup installer (if Inno Setup is present), and SHA256SUMS.txt
powershell -ExecutionPolicy Bypass -File packaging\build.ps1
```

Build outputs are written to `release/` (gitignored):
- `Redseal-1.0.0-Setup.exe` — Per-user Windows installer (Desktop/Start Menu shortcuts + optional `.pvlt` file association, no Admin/UAC required)
- `Redseal-1.0.0-Windows-Portable.zip` — Portable standalone folder (`Redseal.exe`)
- `SHA256SUMS.txt` — SHA-256 checksums for verifying downloads

To verify a downloaded artifact in PowerShell:

```powershell
Get-FileHash .\Redseal-1.0.0-Setup.exe -Algorithm SHA256
```

To install the locally built `dist\Redseal` folder to your Desktop and Start Menu without Inno Setup:

```powershell
.\packaging\install_local.ps1
```

> **Windows SmartScreen note:** Personal unsigned builds downloaded from GitHub trigger a SmartScreen warning (*More info → Run anyway*) on first launch unless signed with a paid code-signing certificate. Compare the file hash against `SHA256SUMS.txt` before running.
