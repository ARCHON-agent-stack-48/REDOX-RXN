"""Deploy the read-only REDOX RXN interactive showcase to an isolated BoxLite Cloud micro-VM.

Security boundaries:
- Reads BOXLITE_API_KEY strictly from the process environment (never stored in the repo).
- Deploys ONLY the sanitized, read-only static showcase (`demo-site/`), containing zero
  secrets, zero canaries, zero outbox records, and zero backend write routes.
- Leaves Canh's loopback-only local operator dashboard (`src/redox/dashboard.py`) untouched
  and isolated on 127.0.0.1.

Usage:
    # Fresh deployment (creates a new isolated micro-VM)
    BOXLITE_API_KEY="<your-boxlite-api-key>" python scripts/deploy_boxlite_demo.py

    # Wake an existing idle-stopped showcase micro-VM (keeps the same preview URL)
    BOXLITE_API_KEY="<your-boxlite-api-key>" python scripts/deploy_boxlite_demo.py --wake <box_id>
"""

from __future__ import annotations

import argparse
import base64
import io
import json
import os
import sys
import tarfile
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
DEMO_SITE_DIR = REPO_ROOT / "demo-site"
DEFAULT_IMAGE = "ghcr.io/boxlite-ai/boxlite-agent-base:v0.1.0"
DEFAULT_REST_URL = "https://api.boxlite.ai"


def _api_request(
    base_url: str,
    api_key: str,
    method: str,
    path: str,
    payload: dict[str, Any] | None = None,
    timeout: int = 120,
) -> dict[str, Any]:
    url = base_url.rstrip("/") + path
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Accept": "application/json",
    }
    data = None
    if payload is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", "replace")
            return json.loads(raw) if raw.strip() else {}
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", "replace")
        raise RuntimeError(f"BoxLite {method} {path} failed ({exc.code}): {body}") from exc


def _pack_demo_site() -> str:
    if not (DEMO_SITE_DIR / "index.html").is_file():
        raise FileNotFoundError(f"Missing demo-site/index.html at {DEMO_SITE_DIR}")
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        for file_path in sorted(DEMO_SITE_DIR.rglob("*")):
            if file_path.is_file():
                arcname = file_path.relative_to(DEMO_SITE_DIR).as_posix()
                tar.add(file_path, arcname=arcname)
    return base64.b64encode(buf.getvalue()).decode("ascii")


def _exec_sync(
    base_url: str,
    api_key: str,
    box_id: str,
    command: str,
    args: list[str],
    timeout_seconds: int = 60,
) -> dict[str, Any]:
    return _api_request(
        base_url,
        api_key,
        "POST",
        f"/v1/default/boxes/{box_id}/exec",
        {
            "command": command,
            "args": args,
            "sync": True,
            "timeout_seconds": timeout_seconds,
        },
        timeout=timeout_seconds + 30,
    )


SERVER_SCRIPT = r"""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path('/tmp/redox-site')

class SecureReadOnlyHandler(SimpleHTTPRequestHandler):
    def end_headers(self):
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Referrer-Policy', 'no-referrer')
        self.send_header(
            'Content-Security-Policy',
            "default-src 'self'; connect-src 'self'; style-src 'self'; script-src 'self'; base-uri 'none'; frame-ancestors 'none'"
        )
        super().end_headers()
    def do_POST(self):
        self.send_error(405, 'Read-only showcase')
    def log_message(self, *args):
        pass

handler = partial(SecureReadOnlyHandler, directory=str(ROOT))
ThreadingHTTPServer(('0.0.0.0', 3000), handler).serve_forever()
"""


def _upload_and_verify_site(base_url: str, api_key: str, box_id: str) -> None:
    b64_archive = _pack_demo_site()
    chunk_size = 32000
    _exec_sync(base_url, api_key, box_id, "sh", ["-c", "rm -rf /tmp/redox-site /tmp/site.b64 && mkdir -p /tmp/redox-site"])
    for idx in range(0, len(b64_archive), chunk_size):
        chunk = b64_archive[idx : idx + chunk_size]
        res = _exec_sync(
            base_url,
            api_key,
            box_id,
            "python3",
            ["-c", "import sys; open('/tmp/site.b64','a').write(sys.argv[1])", chunk],
        )
        if res.get("exit_code", 0) != 0:
            raise RuntimeError(f"Chunk upload failed: {res}")

    extract_and_verify = """
import base64, hashlib, io, json, platform, tarfile
raw = base64.b64decode(open('/tmp/site.b64').read())
with tarfile.open(fileobj=io.BytesIO(raw), mode='r:gz') as tar:
    tar.extractall('/tmp/redox-site')
bundle = json.load(open('/tmp/redox-site/data/demo_bundle.json', encoding='utf-8'))
for key, run in bundle['runs'].items():
    prev = '0' * 64
    items = run.get('chain_items', [])
    assert items, f'Missing chain_items in {key}'
    for ev in items:
        h = hashlib.sha256((prev + ev['canonical_body']).encode('utf-8')).hexdigest()
        assert ev['prev_hash'] == prev and ev['hash'] == h, f'Chain failed in {key} at {ev.get("log_ref")}'
        prev = h
    print(f'BOXLITE_VERIFY_OK {key}: {len(items)} events root={prev[:16]}...')
print('BOXLITE_VM_KERNEL:', platform.platform())
"""
    verify_res = _exec_sync(base_url, api_key, box_id, "python3", ["-c", extract_and_verify])
    print(verify_res.get("stdout", "").strip(), flush=True)
    if verify_res.get("exit_code", 0) != 0:
        raise RuntimeError(f"In-VM verification failed: {verify_res}")


def _launch_server_and_tunnel(base_url: str, api_key: str, box_id: str) -> str:
    _exec_sync(
        base_url,
        api_key,
        box_id,
        "python3",
        ["-c", "import sys; open('/tmp/serve_redox.py','w').write(sys.argv[1])", SERVER_SCRIPT],
    )
    # Stop any stale listener cleanly before launching fresh read-only HTTP server
    _exec_sync(base_url, api_key, box_id, "sh", ["-c", "pkill -f serve_redox.py || true"])
    _api_request(
        base_url,
        api_key,
        "POST",
        f"/v1/default/boxes/{box_id}/exec",
        {"command": "python3", "args": ["-u", "/tmp/serve_redox.py"], "sync": False},
    )
    time.sleep(2)

    tunnel = _api_request(
        base_url,
        api_key,
        "POST",
        f"/v1/default/boxes/{box_id}/network/tunnel?port=3000",
        {"isPublic": True},
    )
    uri = tunnel.get("uri")
    if not uri:
        raise RuntimeError(f"Tunnel response missing uri: {tunnel}")
    return uri


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Deploy or wake the REDOX RXN read-only showcase on BoxLite Cloud.")
    parser.add_argument("--wake", metavar="BOX_ID", help="Wake an existing idle-stopped BoxLite micro-VM and restart the server.")
    parser.add_argument("--sync-site", action="store_true", help="Re-upload demo-site/ when using --wake.")
    args = parser.parse_args(argv)

    api_key = os.environ.get("BOXLITE_API_KEY", "").strip()
    if not api_key:
        print("error: BOXLITE_API_KEY environment variable is required.", file=sys.stderr)
        return 2
    base_url = os.environ.get("BOXLITE_REST_URL", DEFAULT_REST_URL).strip()

    if args.wake:
        box_id = args.wake.strip()
        box_name = "(existing)"
        print(f"[1/3] Starting existing BoxLite micro-VM ({box_id})...", flush=True)
        _api_request(base_url, api_key, "POST", f"/v1/default/boxes/{box_id}/start", {})
        if args.sync_site:
            print("[2/3] Syncing demo-site/ and verifying SHA-256 chains in VM...", flush=True)
            _upload_and_verify_site(base_url, api_key, box_id)
        else:
            check = _exec_sync(base_url, api_key, box_id, "sh", ["-c", "test -f /tmp/redox-site/index.html && echo OK || echo MISSING"])
            if "OK" not in check.get("stdout", ""):
                print("[2/3] /tmp/redox-site missing after cold start — re-uploading demo-site/...", flush=True)
                _upload_and_verify_site(base_url, api_key, box_id)
            else:
                print("[2/3] Existing /tmp/redox-site verified in VM.", flush=True)
        print("[3/3] Restarting read-only showcase server & refreshing HTTPS preview tunnel...", flush=True)
        uri = _launch_server_and_tunnel(base_url, api_key, box_id)
    else:
        box_name = os.environ.get("BOXLITE_BOX_NAME", f"redox-rxn-showcase-{int(time.time())}")
        print(f"[1/5] Creating isolated BoxLite Cloud micro-VM ({box_name})...", flush=True)
        created = _api_request(
            base_url,
            api_key,
            "POST",
            "/v1/default/boxes",
            {
                "name": box_name,
                "image": DEFAULT_IMAGE,
                "cpus": 1,
                "memory_mib": 512,
                "network": {"inbound": {"mode": "enabled"}},
            },
        )
        box_id = created.get("box_id") or created.get("id")
        if not box_id:
            raise RuntimeError(f"Unexpected BoxLite create response: {created}")
        print(f"      Box ID: {box_id}", flush=True)

        print("[2/5] Starting BoxLite micro-VM...", flush=True)
        _api_request(base_url, api_key, "POST", f"/v1/default/boxes/{box_id}/start", {})

        print("[3/5] Uploading sanitized read-only demo-site bundle into isolated VM...", flush=True)
        _upload_and_verify_site(base_url, api_key, box_id)

        print("[4/5] Launching read-only hardened HTTP showcase server on port 3000 inside BoxLite VM...", flush=True)
        print("[5/5] Opening public BoxLite Cloud HTTPS preview tunnel...", flush=True)
        uri = _launch_server_and_tunnel(base_url, api_key, box_id)

    print("\n=== BOXLITE DEPLOYMENT COMPLETE ===", flush=True)
    print(f"Box ID:      {box_id}", flush=True)
    print(f"Box Name:    {box_name}", flush=True)
    print(f"Preview URL: {uri}", flush=True)

    # Verify external HTTPS reachability
    with urllib.request.urlopen(uri, timeout=20) as resp:
        html = resp.read().decode("utf-8", "replace")
        assert resp.status == 200 and "REDOX" in html
        print(f"Live Check:  HTTP {resp.status} OK ({len(html)} bytes)", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
