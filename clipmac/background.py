"""Headless launchd entry point; wait for local inference before restoring work."""
import json
import os
import sys
import time
from urllib.request import urlopen

from .environment import require_live


def wait_for_models(timeout=60):
    deadline = time.monotonic() + timeout
    while True:
        try:
            with urlopen('http://127.0.0.1:11435/api/tags', timeout=2) as response:
                payload = json.load(response)
            if isinstance(payload, dict) and isinstance(payload.get('models'), list):
                return
        except (OSError, ValueError):
            pass
        if time.monotonic() >= deadline:
            raise RuntimeError('Lokaler Modelldienst nicht erreichbar; Start wird durch launchd erneut versucht.')
        time.sleep(1)


def main():
    require_live('Hintergrunddienst')
    wait_for_models()
    os.execv(sys.executable, [sys.executable, '-m', 'clipmac.server'])


if __name__ == '__main__':
    main()
