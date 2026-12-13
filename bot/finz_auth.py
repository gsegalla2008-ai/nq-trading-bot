"""One credential resolution path for setup, polling and local diagnostics."""
import os
import socket
import ssl
import stat
from dataclasses import dataclass, field
from urllib.error import HTTPError, URLError

NAME = "FINZDATA_API_KEY"


@dataclass(frozen=True)
class Credential:
    source: str
    key: str = field(default="", repr=False)
    issue: str = ""
    shadowed: bool = False


def valid_key(key):
    # No undocumented length or prefix requirement. Reject paste artifacts.
    return (bool(key) and key.isascii() and key.isprintable()
            and not any(c.isspace() for c in key)
            and not key.startswith((NAME + "=", "X-API-Key:", "'", '"', "Bearer"))
            and not key.endswith(("'", '"')))


def configuration(root, environ=None):
    from dotenv import dotenv_values
    env = dict(os.environ if environ is None else environ)
    dot = dotenv_values(root / ".env", interpolate=False)
    for k, v in dot.items():
        if v is not None:
            env.setdefault(k, v)
    env.pop(NAME, None)
    path = root / ".env.finz"
    process = os.environ if environ is None else environ
    sources = [(label, value.strip()) for label, value in
               (("environment", process.get(NAME)), (".env", dot.get(NAME)))
               if value and value.strip()]
    if sources:
        name, key = sources[0]
        shadowed = len(sources) > 1 or os.path.lexists(path)
    elif os.path.lexists(path):
        name, shadowed = ".env.finz", False
        try:
            info = path.lstat()
            if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
                    or info.st_uid != os.getuid() or info.st_mode & 0o077):
                return env, Credential(name, issue="unsafe key file permissions or link")
            key = path.read_text(encoding="utf-8").strip()
        except (OSError, UnicodeError):
            return env, Credential(name, issue="unreadable key file")
    else:
        return env, Credential("none", issue="missing credential")
    if not valid_key(key):
        return env, Credential(name, issue="empty or malformed credential", shadowed=shadowed)
    env[NAME] = key
    return env, Credential(name, key, shadowed=shadowed)


def failure(exc):
    """Fixed messages only. Never echo URLs, exception text or response bodies."""
    if isinstance(exc, HTTPError):
        return {
            401: "HTTP 401: authentication rejected (missing or invalid key)",
            403: "HTTP 403: access denied, check plan permissions",
            429: "HTTP 429: rate limit reached",
            400: "HTTP 400: invalid request",
            404: "HTTP 404: endpoint unavailable",
        }.get(exc.code, "HTTP redirect refused" if 300 <= exc.code < 400 else "HTTP request failed")
    reason = exc.reason if isinstance(exc, URLError) else exc
    if isinstance(reason, ssl.SSLCertVerificationError):
        return "TLS certificate verification failed"
    if isinstance(reason, ssl.SSLError):
        return "TLS handshake failed"
    if isinstance(reason, socket.gaierror):
        return "DNS resolution failed"
    if isinstance(reason, TimeoutError):
        return "connection timed out"
    if isinstance(reason, (ValueError, UnicodeError)):
        return "invalid or empty daily response"
    if isinstance(reason, OSError):
        return "connection failed"
    return "daily request or storage failed"
