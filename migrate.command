#!/usr/bin/python3 -I
"""Offline macOS installer. Run the trusted copy in the NEW release folder."""
import hashlib
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import tempfile

# SHA-256 of sorted release paths and file digests, excluding this trusted launcher.
RELEASE = "9bc4b94590c2d542c4601d652cecbfe72fc99235fcaa97368257f1dc74213ba6"
ROOT_FILES = (".env.example", ".gitignore", "README.md", "AGENTS.md", "RISK_POLICY.md", "requirements.txt",
              "start.command", "update.command", "setup.command", "diagnose.command")
FOLDERS = {"bot": ".py", "tests": ".py", "docs": ".md", ".github/workflows": ".yml"}


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def regular(path):
    info = path.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1, "Unsafe or linked file.")


def checksum(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.digest()


def release_files(source):
    files = list(ROOT_FILES)
    for folder, suffix in FOLDERS.items():
        directory = source / folder
        require(directory.resolve() == directory and directory.is_dir(), "Unsafe release directory.")
        for path in directory.iterdir():
            if path.suffix == suffix:
                files.append(path.relative_to(source).as_posix())
    return sorted(files)


def fingerprint(source):
    digest = hashlib.sha256()
    for name in release_files(source):
        regular(source / name)
        digest.update(name.encode() + b"\0" + checksum(source / name))
    return digest.hexdigest()


def stopped(target):
    # The original launcher changes cwd to the installation before running Python.
    proc = subprocess.run(["/usr/sbin/lsof", "-nP", "-a", "-d", "cwd", "-Fpc", "+d",
                           str(target)], capture_output=True, text=True)
    require(proc.returncode in (0, 1) and not proc.stderr, "Cannot verify running processes.")
    require(not any(line.lower().startswith("cpython") for line in proc.stdout.splitlines()),
            "Stop the old bot with Ctrl-C in its Terminal, then retry.")


def private_snapshot(target):
    result = {}
    for path in target.iterdir():
        if path.name in (".env", ".env.finz") or re.search(r"\.(sqlite3?|db)(-(wal|shm|journal))?$", path.name):
            regular(path)
            result[path.name] = checksum(path)
    require(".env" in result and "simulation.sqlite3" in result,
            "Expected the existing .env and simulation.sqlite3. Nothing changed.")
    return result


def dataset_snapshot(target):
    root = target / "market-data"
    if not os.path.lexists(root):
        return {}
    require(root.is_dir() and not root.is_symlink(), "Unsafe data directory.")
    result = {}
    for item in root.rglob("*"):
        require(not item.is_symlink(), "Linked market data needs manual review.")
        if not item.is_dir():
            regular(item)
            result[item.relative_to(root)] = checksum(item)
    return result


def install(source, target):
    require(target.is_dir() and target.resolve() == target and target.stat().st_uid == os.getuid(),
            "Expected your original Downloads/nq-trading-bot-main directory.")
    require(source != target and target not in source.parents, "Run from a separate release folder.")
    require(not os.path.lexists(target / ".git"), "Git checkout detected. Use update.command.")
    require(fingerprint(source) == RELEASE, "Release verification failed. Get a fresh trusted copy.")
    stopped(target)
    state = private_snapshot(target)
    market = dataset_snapshot(target)
    with tempfile.TemporaryDirectory(prefix=".nq-stage-", dir=target.parent) as tmp:
        stage = Path(tmp) / "new"
        stage.mkdir(mode=0o700)
        for name in release_files(source) + ["migrate.command"]:
            src, dst = source / name, stage / name
            regular(src)
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, dst)
            dst.chmod(0o700 if name.endswith(".command") else 0o600)
        require(fingerprint(stage) == RELEASE, "Staged files differ from release.")
        for name in state:
            shutil.copyfile(target / name, stage / name)
            (stage / name).chmod(0o600)
        for name in (".venv", "market-data"):
            old = target / name
            if os.path.lexists(old):
                require(old.is_dir() and not old.is_symlink(), "Unsafe local directory.")
                shutil.copytree(old, stage / name, symlinks=True)
        require(private_snapshot(stage) == state, "Private file verification failed.")
        stopped(target)
        require(private_snapshot(target) == state, "State changed. Stop the bot before updating.")
        require(dataset_snapshot(stage) == market == dataset_snapshot(target),
                "Market data changed. Original retained.")
        # Keep the original OUTSIDE temporary cleanup, even if rollback fails.
        backup = Path(tempfile.mkdtemp(prefix="nq-private-backup-", dir=target.parent)) / target.name
        print("Original installation backup:", backup, flush=True)
        target.rename(backup)
        try:
            stage.rename(target)
        except BaseException:
            if not os.path.lexists(target):
                backup.rename(target)
            raise
        return backup


if __name__ == "__main__":
    os.umask(0o077)
    try:
        install(Path(__file__).resolve().parent, Path.home() / "Downloads/nq-trading-bot-main")
    except (RuntimeError, OSError) as exc:
        sys.exit(f"Migration stopped: {exc}")
    print("Verified and installed. Restart start.command in Downloads/nq-trading-bot-main.")
