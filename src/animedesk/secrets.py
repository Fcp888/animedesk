"""OS keychain integration (pure stdlib) with env-var overrides; never saves plaintext tokens."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from typing import Any

SERVICE = "animedesk"
_ENV_MAP = {
    "bangumi": "BANGUMI_ACCESS_TOKEN",
    "anilist": "ANILIST_ACCESS_TOKEN",
}


def _backend_name() -> str:
    if sys.platform == "win32":
        return "windows-credential-manager"
    if sys.platform == "darwin" and shutil.which("security"):
        return "macos-keychain"
    if shutil.which("secret-tool"):
        return "freedesktop-secret-service"
    return "unavailable"


def get_backend_status() -> dict[str, Any]:
    backend = _backend_name()
    return {
        "backend": backend,
        "available": backend != "unavailable",
        "accounts": {
            name: {
                "connected": bool(get_token(name)),
                "via_env": bool(os.environ.get(env_key, "").strip()),
            }
            for name, env_key in _ENV_MAP.items()
        },
    }


def _win_write(target: str, secret: str) -> None:
    import ctypes
    from ctypes import wintypes

    class CREDENTIALW(ctypes.Structure):
        _fields_ = [
            ("Flags", wintypes.DWORD),
            ("Type", wintypes.DWORD),
            ("TargetName", wintypes.LPWSTR),
            ("Comment", wintypes.LPWSTR),
            ("LastWritten", wintypes.FILETIME),
            ("CredentialBlobSize", wintypes.DWORD),
            ("CredentialBlob", ctypes.c_void_p),
            ("Persist", wintypes.DWORD),
            ("AttributeCount", wintypes.DWORD),
            ("Attributes", ctypes.c_void_p),
            ("TargetAlias", wintypes.LPWSTR),
            ("UserName", wintypes.LPWSTR),
        ]

    blob = secret.encode("utf-16-le")
    buf = ctypes.create_string_buffer(blob, len(blob))
    cred = CREDENTIALW()
    cred.Type = 1  # CRED_TYPE_GENERIC
    cred.TargetName = target
    cred.CredentialBlobSize = len(blob)
    cred.CredentialBlob = ctypes.cast(buf, ctypes.c_void_p)
    cred.Persist = 2  # CRED_PERSIST_LOCAL_MACHINE
    cred.UserName = SERVICE
    advapi = ctypes.WinDLL("advapi32", use_last_error=True)
    advapi.CredWriteW.argtypes = [ctypes.POINTER(CREDENTIALW), wintypes.DWORD]
    advapi.CredWriteW.restype = wintypes.BOOL
    if not advapi.CredWriteW(ctypes.byref(cred), 0):
        raise OSError(ctypes.get_last_error(), "CredWriteW failed")


def _win_read(target: str) -> str:
    import ctypes
    from ctypes import wintypes

    class CREDENTIALW(ctypes.Structure):
        _fields_ = [
            ("Flags", wintypes.DWORD),
            ("Type", wintypes.DWORD),
            ("TargetName", wintypes.LPWSTR),
            ("Comment", wintypes.LPWSTR),
            ("LastWritten", wintypes.FILETIME),
            ("CredentialBlobSize", wintypes.DWORD),
            ("CredentialBlob", ctypes.c_void_p),
            ("Persist", wintypes.DWORD),
            ("AttributeCount", wintypes.DWORD),
            ("Attributes", ctypes.c_void_p),
            ("TargetAlias", wintypes.LPWSTR),
            ("UserName", wintypes.LPWSTR),
        ]

    ptr = ctypes.POINTER(CREDENTIALW)()
    advapi = ctypes.windll.advapi32
    advapi.CredReadW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.POINTER(ctypes.POINTER(CREDENTIALW))]
    advapi.CredReadW.restype = wintypes.BOOL
    advapi.CredFree.argtypes = [ctypes.c_void_p]
    if not advapi.CredReadW(target, 1, 0, ctypes.byref(ptr)):
        return ""
    try:
        cred = ptr.contents
        raw = ctypes.string_at(cred.CredentialBlob, cred.CredentialBlobSize)
        return raw.decode("utf-16-le")
    finally:
        advapi.CredFree(ptr)


def _win_delete(target: str) -> None:
    import ctypes
    from ctypes import wintypes

    advapi = ctypes.windll.advapi32
    advapi.CredDeleteW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD]
    advapi.CredDeleteW.restype = wintypes.BOOL
    advapi.CredDeleteW(target, 1, 0)


def _target(account: str) -> str:
    if account not in _ENV_MAP:
        raise ValueError(f"Unknown account: {account}")
    return f"{SERVICE}:{account}"


def set_token(account: str, token: str) -> dict[str, Any]:
    target = _target(account)
    clean = token.strip()
    if not clean:
        delete_token(account)
        return {"stored": False, "cleared": True, "backend": _backend_name()}
    backend = _backend_name()
    if backend == "windows-credential-manager":
        _win_write(target, clean)
        return {"stored": True, "backend": backend}
    if backend == "macos-keychain":
        # Feed command via stdin (`security -i`) so the secret does not appear in process argv.
        escaped = clean.replace("\\", "\\\\").replace('"', '\\"')
        cmd = f'add-generic-password -U -s "{SERVICE}" -a "{account}" -w "{escaped}"\n'
        proc = subprocess.run(["security", "-i"], input=cmd, text=True, capture_output=True, timeout=10)
        if proc.returncode != 0:
            raise RuntimeError(proc.stderr.strip() or "macOS Keychain write failed")
        return {"stored": True, "backend": backend}
    if backend == "freedesktop-secret-service":
        proc = subprocess.run(
            ["secret-tool", "store", f"--label={SERVICE}:{account}", "service", SERVICE, "account", account],
            input=clean, text=True, capture_output=True, timeout=10,
        )
        if proc.returncode != 0:
            raise RuntimeError(proc.stderr.strip() or "secret-tool store failed")
        return {"stored": True, "backend": backend}
    raise RuntimeError(
        f"No OS keychain backend available. Set {_ENV_MAP[account]} in your environment instead."
    )


def get_token(account: str) -> str:
    target = _target(account)
    env_val = os.environ.get(_ENV_MAP[account], "").strip()
    if env_val:
        return env_val
    backend = _backend_name()
    try:
        if backend == "windows-credential-manager":
            return _win_read(target)
        if backend == "macos-keychain":
            proc = subprocess.run(
                ["security", "find-generic-password", "-s", SERVICE, "-a", account, "-w"],
                text=True, capture_output=True, timeout=10,
            )
            return proc.stdout.strip() if proc.returncode == 0 else ""
        if backend == "freedesktop-secret-service":
            proc = subprocess.run(
                ["secret-tool", "lookup", "service", SERVICE, "account", account],
                text=True, capture_output=True, timeout=10,
            )
            return proc.stdout.strip() if proc.returncode == 0 else ""
    except (OSError, subprocess.SubprocessError):
        return ""
    return ""


def delete_token(account: str) -> None:
    target = _target(account)
    backend = _backend_name()
    try:
        if backend == "windows-credential-manager":
            _win_delete(target)
        elif backend == "macos-keychain":
            subprocess.run(
                ["security", "delete-generic-password", "-s", SERVICE, "-a", account],
                capture_output=True, timeout=10,
            )
        elif backend == "freedesktop-secret-service":
            subprocess.run(
                ["secret-tool", "clear", "service", SERVICE, "account", account],
                capture_output=True, timeout=10,
            )
    except (OSError, subprocess.SubprocessError):
        pass
