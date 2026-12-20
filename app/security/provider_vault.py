"""Encrypted, local-only storage for model-provider credentials.

Windows uses the current user's DPAPI protection. Other platforms use AES-GCM
when ``cryptography`` is installed, with a separate per-user 0600 master-key
file. Secrets never enter SQLite, audit records, API responses or browser state.
"""
from __future__ import annotations

import ctypes
import json
import os
import secrets
import tempfile
import threading
from pathlib import Path
from typing import Any, Callable


class ProviderVaultError(RuntimeError):
    """Credential vault could not safely read or write secrets."""


class _DataBlob(ctypes.Structure):
    _fields_ = [("cbData", ctypes.c_uint32), ("pbData", ctypes.POINTER(ctypes.c_ubyte))]


class ProviderCredentialVault:
    DPAPI_MAGIC = b"FW-DPAPI-1\n"
    AES_MAGIC = b"FW-AESGCM-1\n"
    AAD = b"FarmWeave provider credential vault v1"
    MAX_VAULT_BYTES = 128 * 1024

    def __init__(
        self,
        data_dir: Path,
        *,
        master_key_path: Path | None = None,
        protect: Callable[[bytes], bytes] | None = None,
        unprotect: Callable[[bytes], bytes] | None = None,
    ):
        self.data_dir = Path(data_dir).expanduser().resolve()
        self.path = self.data_dir / "provider-credentials.vault"
        self.master_key_path = Path(master_key_path).expanduser() if master_key_path else (
            Path.home() / ".config" / "farmweave" / "provider-vault.key"
        )
        self._protect_override = protect
        self._unprotect_override = unprotect
        self._lock = threading.RLock()

    @staticmethod
    def _win_dpapi(data: bytes, *, decrypt: bool) -> bytes:
        if os.name != "nt":
            raise ProviderVaultError("Windows DPAPI is unavailable on this platform.")
        crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        crypt32.CryptProtectData.argtypes = [
            ctypes.POINTER(_DataBlob), ctypes.c_wchar_p, ctypes.POINTER(_DataBlob),
            ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32, ctypes.POINTER(_DataBlob),
        ]
        crypt32.CryptProtectData.restype = ctypes.c_int
        crypt32.CryptUnprotectData.argtypes = [
            ctypes.POINTER(_DataBlob), ctypes.POINTER(ctypes.c_wchar_p), ctypes.POINTER(_DataBlob),
            ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32, ctypes.POINTER(_DataBlob),
        ]
        crypt32.CryptUnprotectData.restype = ctypes.c_int
        kernel32.LocalFree.argtypes = [ctypes.c_void_p]
        kernel32.LocalFree.restype = ctypes.c_void_p
        source_buffer = ctypes.create_string_buffer(data)
        source = _DataBlob(len(data), ctypes.cast(source_buffer, ctypes.POINTER(ctypes.c_ubyte)))
        destination = _DataBlob()
        if decrypt:
            ok = crypt32.CryptUnprotectData(
                ctypes.byref(source), None, None, None, None, 0x1, ctypes.byref(destination)
            )
        else:
            description = ctypes.c_wchar_p("FarmWeave model provider credentials")
            ok = crypt32.CryptProtectData(
                ctypes.byref(source), description, None, None, None, 0x1, ctypes.byref(destination)
            )
        if not ok:
            raise ProviderVaultError("The Windows user credential vault operation failed.")
        try:
            return ctypes.string_at(destination.pbData, destination.cbData)
        finally:
            kernel32.LocalFree(ctypes.cast(destination.pbData, ctypes.c_void_p))

    def _get_aes_key(self, *, create: bool) -> bytes:
        try:
            self.master_key_path.parent.mkdir(parents=True, exist_ok=True)
            try:
                os.chmod(self.master_key_path.parent, 0o700)
            except OSError:
                pass
            if self.master_key_path.is_symlink():
                raise ProviderVaultError("The local credential master-key path must not be a symbolic link.")
            if not self.master_key_path.exists():
                if not create:
                    raise ProviderVaultError("The local credential master key is missing.")
                key = secrets.token_bytes(32)
                flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
                descriptor = os.open(self.master_key_path, flags, 0o600)
                with os.fdopen(descriptor, "wb") as stream:
                    stream.write(key)
                    stream.flush()
                    os.fsync(stream.fileno())
            key = self.master_key_path.read_bytes()
            if len(key) != 32:
                raise ProviderVaultError("The local credential master key has an invalid length.")
            try:
                os.chmod(self.master_key_path, 0o600)
            except OSError:
                pass
            return key
        except ProviderVaultError:
            raise
        except OSError as exc:
            raise ProviderVaultError("The local credential master key could not be accessed.") from exc

    def _encrypt(self, plaintext: bytes) -> bytes:
        if self._protect_override:
            return b"FW-TEST-1\n" + self._protect_override(plaintext)
        if os.name == "nt":
            return self.DPAPI_MAGIC + self._win_dpapi(plaintext, decrypt=False)
        try:
            from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        except ImportError as exc:
            raise ProviderVaultError(
                "Secure credential entry requires Windows DPAPI or the optional 'cryptography' package."
            ) from exc
        nonce = secrets.token_bytes(12)
        encrypted = AESGCM(self._get_aes_key(create=True)).encrypt(nonce, plaintext, self.AAD)
        return self.AES_MAGIC + nonce + encrypted

    def _decrypt(self, ciphertext: bytes) -> bytes:
        if ciphertext.startswith(b"FW-TEST-1\n") and self._unprotect_override:
            return self._unprotect_override(ciphertext[len(b"FW-TEST-1\n"):])
        if ciphertext.startswith(self.DPAPI_MAGIC):
            return self._win_dpapi(ciphertext[len(self.DPAPI_MAGIC):], decrypt=True)
        if ciphertext.startswith(self.AES_MAGIC):
            try:
                from cryptography.hazmat.primitives.ciphers.aead import AESGCM
            except ImportError as exc:
                raise ProviderVaultError("Install 'cryptography' to unlock this credential vault.") from exc
            payload = ciphertext[len(self.AES_MAGIC):]
            if len(payload) < 12 + 16:
                raise ProviderVaultError("The local credential vault is truncated.")
            return AESGCM(self._get_aes_key(create=False)).decrypt(payload[:12], payload[12:], self.AAD)
        raise ProviderVaultError("The local credential vault format is not recognised.")

    def _read(self) -> dict[str, dict[str, str]]:
        if not self.path.exists():
            return {}
        if self.path.is_symlink():
            raise ProviderVaultError("The local credential vault must not be a symbolic link.")
        try:
            raw = self.path.read_bytes()
            if len(raw) > self.MAX_VAULT_BYTES:
                raise ProviderVaultError("The local credential vault exceeds its safety limit.")
            payload = json.loads(self._decrypt(raw).decode("utf-8"))
            if not isinstance(payload, dict) or payload.get("version") != 1 or not isinstance(payload.get("providers"), dict):
                raise ProviderVaultError("The local credential vault payload is invalid.")
            result: dict[str, dict[str, str]] = {}
            for provider_id, record in payload["providers"].items():
                if not isinstance(provider_id, str) or not isinstance(record, dict):
                    continue
                clean = {}
                for key in ("api_key", "base_url"):
                    value = record.get(key)
                    if isinstance(value, str) and value:
                        clean[key] = value
                if clean:
                    result[provider_id] = clean
            return result
        except ProviderVaultError:
            raise
        except Exception as exc:
            raise ProviderVaultError("The local credential vault could not be unlocked. Check the Windows user or master key.") from exc

    def _write(self, providers: dict[str, dict[str, str]]) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        if os.name != "nt":
            try:
                os.chmod(self.data_dir, 0o700)
            except OSError:
                pass
        payload = json.dumps({"version": 1, "providers": providers}, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        encrypted = self._encrypt(payload)
        if len(encrypted) > self.MAX_VAULT_BYTES:
            raise ProviderVaultError("The local credential vault would exceed its safety limit.")
        temp_name = None
        try:
            descriptor, temp_name = tempfile.mkstemp(prefix=".provider-vault-", suffix=".tmp", dir=self.data_dir)
            try:
                if os.name != "nt":
                    os.fchmod(descriptor, 0o600)
                with os.fdopen(descriptor, "wb") as stream:
                    stream.write(encrypted)
                    stream.flush()
                    os.fsync(stream.fileno())
                os.replace(temp_name, self.path)
                temp_name = None
                if os.name != "nt":
                    os.chmod(self.path, 0o600)
            finally:
                if temp_name:
                    try:
                        os.unlink(temp_name)
                    except OSError:
                        pass
        except OSError as exc:
            raise ProviderVaultError("The local credential vault could not be written.") from exc

    def get(self, provider_id: str) -> dict[str, str]:
        with self._lock:
            return dict(self._read().get(str(provider_id).lower(), {}))

    def set(self, provider_id: str, *, api_key: str = "", base_url: str = "") -> dict[str, Any]:
        provider_id = str(provider_id).lower()
        clean = {}
        if api_key:
            clean["api_key"] = api_key
        if base_url:
            clean["base_url"] = base_url
        if not clean:
            raise ProviderVaultError("Enter an API key or a provider endpoint.")
        with self._lock:
            providers = self._read()
            # Updating a key should not accidentally erase an existing custom
            # endpoint when the URL field is intentionally left blank.
            updated = dict(providers.get(provider_id, {}))
            updated.update(clean)
            providers[provider_id] = updated
            self._write(providers)
        return {"provider_id": provider_id, "api_key_present": bool(clean.get("api_key")), "base_url_override": bool(clean.get("base_url")), "credential_source": "LOCAL_VAULT"}

    def remove(self, provider_id: str) -> dict[str, Any]:
        provider_id = str(provider_id).lower()
        with self._lock:
            providers = self._read()
            removed = providers.pop(provider_id, None) is not None
            if removed:
                self._write(providers)
        return {"provider_id": provider_id, "removed": removed}

    def metadata(self) -> dict[str, dict[str, Any]]:
        with self._lock:
            providers = self._read()
        return {
            provider_id: {
                "credential_source": "LOCAL_VAULT",
                "has_local_api_key": bool(record.get("api_key")),
                "has_base_url_override": bool(record.get("base_url")),
            }
            for provider_id, record in providers.items()
        }
