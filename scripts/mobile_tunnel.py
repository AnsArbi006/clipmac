"""Supervise an email-protected, temporary tunnel to the read-only observer.

No fallback to an unprotected tunnel, no publisher imports, no shell execution.
Run under a per-user LaunchAgent; the parent process owns its tunnel child.
"""
from __future__ import annotations

import argparse
import fcntl
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
ORIGIN = "http://127.0.0.1:8770"
HOST = "127.0.0.1:8770"
TUNNEL_URL = re.compile(r"https://[a-z0-9]+(?:-[a-z0-9]+)*\.trycloudflare\.com\b")
EMAIL = re.compile(r"[A-Za-z0-9.!#$%&'+/=?^_`{|}~-]+@[A-Za-z0-9](?:[A-Za-z0-9.-]*[A-Za-z0-9])?\.[A-Za-z]{2,63}")


def build_command(binary, email):
    if not isinstance(email, str) or not EMAIL.fullmatch(email) or len(email) > 254:
        raise ValueError("Genau eine gültige E-Mail-Adresse ist erforderlich.")
    return [str(binary), "tunnel", "--config", os.devnull, "--no-autoupdate", "--url", ORIGIN,
            "--http-host-header", HOST, "--allowed-mail", email,
            "--metrics", "127.0.0.1:0", "--management-diagnostics=false"]


def child_environment():
    # CLI options remain authoritative; inherited tunnel tokens, ingress paths,
    # proxies, and debugging settings must not select another service/account.
    return {key: value for key, value in os.environ.items()
            if not key.upper().startswith(("TUNNEL_", "CLOUDFLARED_"))
            and key.upper() not in {"HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "NO_PROXY"}}


def require_protected_support(binary):
    result = subprocess.run([str(binary), "tunnel", "--help"], capture_output=True,
                            text=True, timeout=15, check=False)
    if result.returncode or "--allowed-mail" not in result.stdout:
        raise RuntimeError("cloudflared unterstützt den verpflichtenden E-Mail-Schutz nicht.")


def write_status(directory, state, url="", started_at=None):
    directory.mkdir(parents=True, exist_ok=True)
    value = {"state": state, "url": url if state == "online" else "",
             "updated_at": time.time(), "temporary": True}
    if started_at is not None:
        value["started_at"] = started_at
    fd, temporary = tempfile.mkstemp(prefix=".mobile-status-", dir=directory)
    try:
        with os.fdopen(fd, "w") as stream:
            os.fchmod(stream.fileno(), 0o600)
            json.dump(value, stream)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, directory / "mobile-access.json")
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def read_email(config):
    if config.stat().st_mode & 0o077:
        raise ValueError("Die lokale Tunnelkonfiguration muss private Dateirechte haben (600).")
    if config.stat().st_size > 4096:
        raise ValueError("Ungültige Tunnelkonfiguration.")
    value = json.loads(config.read_text())
    email = value.get("allowed_email")
    build_command("cloudflared", email)
    return email


def run(config, binary):
    directory = config.parent
    directory.mkdir(parents=True, exist_ok=True)
    with (directory / "mobile-tunnel.lock").open("a") as lock:
        os.fchmod(lock.fileno(), 0o600)
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise RuntimeError("Der Handy-Tunnel läuft bereits.") from None
        child = None
        stopping = False
        failed = False
        previous_handlers = {}

        def stop(signum, frame):
            nonlocal stopping
            stopping = True
            if child is not None and child.poll() is None:
                child.terminate()

        try:
            write_status(directory, "connecting")
            email = read_email(config)
            require_protected_support(binary)
            for sig in (signal.SIGTERM, signal.SIGINT):
                previous_handlers[sig] = signal.signal(sig, stop)
            # Logs can contain connection identifiers. Do not copy raw output to
            # stdout, the dashboard, or Git; only publish the protected base URL.
            child = subprocess.Popen(build_command(binary, email), stdout=subprocess.PIPE,
                                     stderr=subprocess.STDOUT, text=True, bufsize=1,
                                     env=child_environment())
            started_at = time.time()
            url = ""
            connected = False
            online = False
            for line in child.stdout:
                match = TUNNEL_URL.search(line)
                if match:
                    url = match.group(0)
                if "Registered tunnel connection" in line:
                    connected = True
                if url and connected and not online:
                    write_status(directory, "online", url, started_at)
                    online = True
                    print("Geschützter Handy-Zugang verbunden.", flush=True)
                if stopping:
                    break
            result = child.wait(timeout=15)
            if result and not stopping:
                raise RuntimeError("Der geschützte Tunnel wurde unterbrochen.")
            return 0
        except Exception:
            failed = True
            raise
        finally:
            if child is not None and child.poll() is None:
                child.terminate()
                try:
                    child.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    child.kill()
                    child.wait(timeout=5)
            write_status(directory, "error" if failed else "offline")
            for sig, handler in previous_handlers.items():
                signal.signal(sig, handler)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=ROOT / "runtime/mobile-tunnel.json")
    parser.add_argument("--cloudflared", default=shutil.which("cloudflared"))
    args = parser.parse_args()
    if not args.cloudflared:
        parser.error("cloudflared ist nicht installiert; kein ungeschützter Ersatz wird gestartet.")
    try:
        return run(args.config.expanduser().resolve(), args.cloudflared)
    except Exception:
        # Do not echo configuration contents, email addresses, or raw child logs.
        print("Handy-Zugang konnte nicht verbunden werden. Konfiguration und cloudflared prüfen.", flush=True)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
