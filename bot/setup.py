"""One-time, local-only FinzData credential setup."""
import getpass
import os
from pathlib import Path
import sys
import tempfile
import warnings

from .config import Settings


def save_key(root, key):
    if not key.isascii() or not key.isprintable() or any(c.isspace() for c in key) or not key:
        raise ValueError("Invalid key")
    with tempfile.NamedTemporaryFile(mode="w", dir=root, prefix=".env.finz-", delete=False) as tmp:
        tmp.write(key + "\n")
    try:
        os.replace(tmp.name, root / ".env.finz")
    finally:
        Path(tmp.name).unlink(missing_ok=True)


def main():
    from dotenv import load_dotenv
    os.umask(0o077)
    root = Path(__file__).resolve().parent.parent
    load_dotenv(root / ".env", interpolate=False)
    if len(Settings.read(os.environ).users) != 1:
        sys.exit("FinzData personal use requires exactly one authorized Telegram ID.")
    if os.getenv("FINZDATA_API_KEY", "").strip():
        print("Using existing FINZDATA_API_KEY.")
        return
    print("Use only your own free personal research key from https://api.finzdata.com/")
    print("Terms: https://finzdata.com/terms — no redistribution or prop-firm use.")
    if not sys.stdin.isatty():
        sys.exit("Open this command in a private Terminal.")
    warnings.simplefilter("error", getpass.GetPassWarning)
    key = getpass.getpass("Paste API key (hidden), or press Return to leave unchanged: ").strip()
    if key:
        save_key(root, key)
        print("Private key saved locally.")


if __name__ == "__main__":
    main()
