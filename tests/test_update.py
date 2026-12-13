import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path


class UpdateTests(unittest.TestCase):
    def test_fast_forward_preserves_private_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            repo = root / "repo"
            repo.mkdir()
            env = dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")

            def git(*args):
                return subprocess.check_output(["git", *args], cwd=repo, env=env, text=True).strip()

            git("init", "-q", "-b", "main")
            git("config", "user.email", "test@example.invalid")
            git("config", "user.name", "Test")
            git("remote", "add", "origin", "https://github.com/gsegalla2008-ai/nq-trading-bot.git")
            shutil.copy("update.command", repo)
            (repo / ".gitignore").write_text(".env\n*.sqlite3\n")
            git("add", ".")
            git("commit", "-qm", "base")
            base = git("rev-parse", "HEAD")
            for name in ("README.md", "AGENTS.md", "RISK_POLICY.md"):
                (repo / name).write_text("new")
            git("add", ".")
            git("commit", "-qm", "update")
            good = git("rev-parse", "HEAD")
            (repo / ".env").write_text("unsafe")
            git("add", "-f", ".env")
            git("commit", "-qm", "collision")
            bad = git("rev-parse", "HEAD")
            git("checkout", "-q", "-B", "main", base)
            private = {name: os.urandom(64) for name in
                       (".env", ".env.finz", "simulation.sqlite3", "market.sqlite3")}
            for name, content in private.items():
                (repo / name).write_bytes(content)
            # Stub only the fetch transport. All checks and merges use real Git.
            wrapper = root / "git"
            wrapper.write_text('#!/bin/bash\nif [[ " $* " == *" fetch "* ]]; then\n'
                               ' echo "$TARGET" > .git/FETCH_HEAD\n exit 0\nfi\n'
                               'exec "$REAL_GIT" "$@"\n')
            wrapper.chmod(0o700)
            env.update(REAL_GIT=shutil.which("git"), PATH=str(root)+":"+env["PATH"])
            for target, success in ((good, True), (bad, False)):
                result = subprocess.run(["bash", "update.command"], cwd=repo,
                                        env=env | {"TARGET": target}, capture_output=True)
                self.assertEqual(result.returncode == 0, success, result.stderr)
                self.assertEqual(git("rev-parse", "HEAD"), good)
                for name, content in private.items():
                    self.assertEqual((repo / name).read_bytes(), content)
