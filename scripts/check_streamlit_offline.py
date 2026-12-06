#!/usr/bin/env python3
"""Start the Streamlit app with every NON-loopback network connection blocked and recorded (Phase 9).

Usage (repository root, venv active):

    python scripts/check_streamlit_offline.py                # start, wait for health, stop, report
    python scripts/check_streamlit_offline.py --serve 8501   # keep serving with the guard (Ctrl+C to stop)

A ``sitecustomize`` module in a temporary directory patches ``socket.connect`` in the app process: connections to
127.0.0.1, ::1 or localhost are allowed, and any other connection is refused and logged. Runtime records go to
a temporary directory. The script exits 1 if the app attempted any external connection.
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

GUARD = r'''
import os, socket
_log = os.environ["PULSE_NET_GUARD_LOG"]
_orig = socket.socket.connect
def _guarded(self, address):
    host = address[0] if isinstance(address, tuple) else str(address)
    if self.family == getattr(socket, "AF_UNIX", None) or host in ("127.0.0.1", "::1", "localhost") \
            or str(host).startswith("127."):
        return _orig(self, address)
    with open(_log, "a") as fh:
        fh.write(f"{host}\n")
    raise OSError("external connection blocked by check_streamlit_offline")
socket.socket.connect = _guarded
'''


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--serve", type=int, default=None, help="keep serving on this port")
    parser.add_argument("--port", type=int, default=8599)
    args = parser.parse_args()
    tmp = Path(tempfile.mkdtemp(prefix="pulse-offline-"))
    (tmp / "guard").mkdir()
    (tmp / "guard" / "sitecustomize.py").write_text(GUARD)
    log = tmp / "attempts.log"
    log.write_text("")
    runtime = tmp / "runtime"
    runtime.mkdir()
    port = args.serve or args.port
    env = {**os.environ, "PYTHONPATH": str(tmp / "guard") + os.pathsep + os.environ.get("PYTHONPATH", ""),
           "PULSE_NET_GUARD_LOG": str(log), "PULSE_RUNTIME_DIR": str(runtime)}
    for k in [k for k in env if k.startswith("PULSE_") and k not in ("PULSE_NET_GUARD_LOG", "PULSE_RUNTIME_DIR",
                                                                       "PULSE_EMBEDDING_MODEL_DIR")]:
        env.pop(k)                                       # approved defaults: offline provider, mock ADO
    cmd = [sys.executable, "-m", "streamlit", "run", str(ROOT / "app.py"), "--server.port", str(port)]
    t = time.time()
    proc = subprocess.Popen(cmd, cwd=ROOT, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    healthy = False
    while time.time() - t < 60 and proc.poll() is None:
        try:
            healthy = urllib.request.urlopen(f"http://localhost:{port}/_stcore/health", timeout=1).read() == b"ok"
        except OSError:
            healthy = False
        if healthy:
            break
        time.sleep(0.2)
    elapsed = time.time() - t
    try:
        if args.serve and healthy:
            print(f"Serving on http://localhost:{port} with the network guard (Ctrl+C to stop).")
            proc.wait()
    except KeyboardInterrupt:
        pass
    finally:
        time.sleep(6.0)                                  # start-up work after health (URL printing)
        proc.terminate()
        try:
            out = proc.communicate(timeout=10)[0] or ""
        except subprocess.TimeoutExpired:
            proc.kill()
            out = ""
    attempts = [a for a in log.read_text().splitlines() if a]
    print(f"healthy: {healthy} after {elapsed:.2f}s; external connection attempts: {len(attempts)}")
    if "External URL" in out:
        print("warning: Streamlit printed an External URL (server.address is not set to localhost)")
    return 0 if healthy and not attempts else 1


if __name__ == "__main__":
    sys.exit(main())
