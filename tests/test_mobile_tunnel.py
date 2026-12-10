"""Protected tunnel contract without contacting Cloudflare or starting children."""
import importlib.util
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

SPEC = importlib.util.spec_from_file_location(
    "mobile_tunnel", Path(__file__).resolve().parents[1] / "scripts/mobile_tunnel.py")
tunnel = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(tunnel)


class MobileTunnelTests(unittest.TestCase):
    def test_command_is_email_protected_and_cannot_target_admin_origin(self):
        command = tunnel.build_command("/synthetic/cloudflared", "owner@example.test")
        self.assertEqual(command[command.index("--allowed-mail") + 1], "owner@example.test")
        self.assertEqual(command[command.index("--url") + 1], "http://127.0.0.1:8770")
        self.assertEqual(command[command.index("--http-host-header") + 1], "127.0.0.1:8770")
        self.assertNotIn("8768", " ".join(command))
        self.assertIn("--management-diagnostics=false", command)
        self.assertEqual(command[command.index("--config") + 1], tunnel.os.devnull)

    def test_inherited_tunnel_settings_cannot_override_fixed_service(self):
        with patch.dict(tunnel.os.environ, {"TUNNEL_TOKEN": "synthetic", "CLOUDFLARED_CONFIG": "/synthetic/config", "HTTPS_PROXY": "synthetic", "PATH": "/safe"}, clear=True):
            self.assertEqual(tunnel.child_environment(), {"PATH": "/safe"})

    def test_no_wildcard_multiple_addresses_or_missing_email(self):
        for value in (None, "", "*@example.test", "a@example.test,b@example.test", "--hello-world",
                      "a@example.test\n--hello-world", "a@example.test "):
            with self.subTest(value=value), self.assertRaises(ValueError):
                tunnel.build_command("cloudflared", value)

    def test_unsupported_cloudflared_fails_without_fallback(self):
        with patch.object(tunnel.subprocess, "run", return_value=SimpleNamespace(returncode=0, stdout="--url")), self.assertRaises(RuntimeError):
            tunnel.require_protected_support("cloudflared")
        with patch.object(tunnel.subprocess, "run", return_value=SimpleNamespace(returncode=0, stdout="--allowed-mail")):
            tunnel.require_protected_support("cloudflared")

    def test_disconnected_status_removes_stale_url_and_is_private(self):
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder)
            tunnel.write_status(base, "online", "https://synthetic-link.trycloudflare.com")
            target = base / "mobile-access.json"
            self.assertEqual(target.stat().st_mode & 0o777, 0o600)
            self.assertEqual(json.loads(target.read_text())["state"], "online")
            tunnel.write_status(base, "offline", "https://synthetic-link.trycloudflare.com")
            value = json.loads(target.read_text())
            self.assertEqual(value["url"], "")
            self.assertNotIn("allowed_email", value)

    def test_read_config_requires_private_file(self):
        with tempfile.TemporaryDirectory() as folder:
            config = Path(folder) / "config.json"
            config.write_text(json.dumps({"allowed_email": "owner@example.test"}))
            config.chmod(0o644)
            with self.assertRaises(ValueError):
                tunnel.read_email(config)
            config.chmod(0o600)
            self.assertEqual(tunnel.read_email(config), "owner@example.test")


if __name__ == "__main__":
    unittest.main()
