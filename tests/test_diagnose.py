import io
import os
import secrets
import socket
import ssl
import tempfile
import unittest
from contextlib import redirect_stdout, redirect_stderr
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError, URLError

from bot.diagnose import check
from bot.daily import FinzData
from bot.finz_auth import configuration, NAME
from bot.setup import save_key
from tests.test_daily import parse, line


class Diagnostics(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.key = secrets.token_hex()
        self.token = secrets.token_hex()
        self.dot = self.root / ".env"
        self.dot.write_text(f"TELEGRAM_USER_IDS=42\nTELEGRAM_BOT_TOKEN={self.token}\n")
        save_key(self.root, self.key)

    def invoke(self, online=True):
        out = io.StringIO()
        with patch.dict(os.environ, {}, clear=True), redirect_stdout(out), redirect_stderr(out):
            result = check(self.root, online)
        text = out.getvalue()
        self.assertNotIn(self.key, text)
        self.assertNotIn(self.token, text)
        self.assertFalse((self.root / "market.sqlite3").exists())
        self.assertFalse((self.root / "simulation.sqlite3").exists())
        return result, text

    def test_priority_and_empty_override(self):
        self.dot.write_text(f"{NAME}={self.token}\n")
        for value, expected, source in [(" ", self.token, ".env"),
                                        (self.key, self.key, "environment")]:
            env, credential = configuration(self.root, {NAME: value})
            self.assertEqual(env[NAME], expected)
            self.assertEqual(credential.source, source)
            self.assertTrue(credential.shadowed)
            self.assertNotIn(expected, repr(credential))

    @patch("bot.daily.build_opener")
    def test_offline_and_invalid(self, opener):
        self.assertEqual(self.invoke(False)[0], 0)
        path = self.root / ".env.finz"
        path.write_text(self.key+"\n"+self.key)
        self.assertIn("malformed", self.invoke()[1])
        path.chmod(0o644)
        self.assertIn("unsafe", self.invoke()[1])
        path.unlink()
        self.assertIn("missing", self.invoke()[1])
        path.symlink_to(self.dot)
        self.assertIn("unsafe", self.invoke()[1])
        opener.assert_not_called()

    @patch("bot.daily.build_opener")
    def test_http_and_redaction(self, opener):
        for status, hint in [(401, "authentication rejected"), (403, "plan permissions"),
                             (429, "rate limit"), (302, "redirect refused")]:
            request = opener.return_value.open
            request.reset_mock()
            request.side_effect = HTTPError(self.key, status, self.key, {}, io.BytesIO(self.key.encode()))
            result, text = self.invoke()
            self.assertEqual(result, 1)
            self.assertIn(hint, text)
            self.assertEqual(request.call_count, 1 if status in (401, 429) else 2)
            req = request.call_args.args[0]
            self.assertNotIn(self.key, req.full_url)
            self.assertNotIn(self.key, repr(req.headers))
            self.assertEqual(req.unredirected_hdrs.get("X-api-key"), self.key)
            self.assertEqual(req.get_header("Accept"), "text/csv")

    @patch.object(FinzData, "history")
    def test_transport(self, history):
        for exc, hint in [(URLError(ssl.SSLCertVerificationError(self.key)), "TLS certificate"),
                          (URLError(socket.gaierror(self.key)), "DNS"),
                          (TimeoutError(self.key), "timed out"),
                          (ValueError(self.key), "invalid or empty"),
                          (RuntimeError(self.key), "request or storage failed")]:
            history.side_effect = exc
            self.assertIn(hint, self.invoke()[1])

    @patch.object(FinzData, "history")
    def test_only_both_validated(self, history):
        bars = parse(line())
        history.side_effect = [bars, ValueError(self.key)]
        self.assertEqual(self.invoke()[0], 1)
        history.side_effect = [bars, bars]
        result, text = self.invoke()
        self.assertEqual(result, 0)
        self.assertEqual(text.count("validated historical sessions"), 2)
