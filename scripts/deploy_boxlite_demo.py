"""Deploy the persistent REDOX RXN showcase to an isolated BoxLite Cloud micro-VM.

Zero-502 Architecture:
- Configures the micro-VM with `auto_stop: 0`, `auto_resume: true`, and a
  persistent PID-1 supervisor loop pointing at `/home/boxlite/redox-app/server.py`
  (on container rootfs, NOT ephemeral /tmp) so port 3000 stays live automatically
  even across restarts.
- Packages `demo-site/`, unmodified `src/redox/` (for live Python W1-W4 checks),
  and `scripts/boxlite_showcase_server.py`.
- Reads `BOXLITE_API_KEY` (required) and optional `GEMINI_API_KEY` strictly from
  environment variables; writes optional `GEMINI_API_KEY` to mode-0600
  `/home/boxlite/redox-app/.server.env` outside the webroot so no key ever
  touches browser JS or git.

Usage:
    BOXLITE_API_KEY="<key>" [GEMINI_API_KEY="<key>"] python scripts/deploy_boxlite_demo.py
    BOXLITE_API_KEY="<key>" [GEMINI_API_KEY="<key>"] python scripts/deploy_boxlite_demo.py --update <box_id>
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
REDOX_SRC_DIR = REPO_ROOT / "src" / "redox"
SERVER_SCRIPT_PATH = REPO_ROOT / "scripts" / "boxlite_showcase_server.py"
DEFAULT_IMAGE = "ghcr.io/boxlite-ai/boxlite-agent-base:v0.1.0"
DEFAULT_REST_URL = "https://api.boxlite.ai"
APP_ROOT = "/home/boxlite/redox-app"

PID1_SUPERVISOR_CMD = (
    f"mkdir -p {APP_ROOT} && "
    f"while true; do "
    f"if [ -f {APP_ROOT}/server.py ]; then "
    f"REDOX_APP_ROOT={APP_ROOT} PYTHONPATH={APP_ROOT}/src python3 -u {APP_ROOT}/server.py; "
    f"fi; sleep 1; done"
)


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


def _pack_app_bundle() -> str:
    if not (DEMO_SITE_DIR / "index.html").is_file():
        raise FileNotFoundError(f"Missing {DEMO_SITE_DIR / 'index.html'}")
    if not SERVER_SCRIPT_PATH.is_file():
        raise FileNotFoundError(f"Missing {SERVER_SCRIPT_PATH}")

    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        # 1. Static sanitized showcase UI
        for p in sorted(DEMO_SITE_DIR.rglob("*")):
            if p.is_file():
                tar.add(p, arcname="demo-site/" + p.relative_to(DEMO_SITE_DIR).as_posix())
        # 2. Unmodified Python security core (`src/redox/*.py`) for live /api/probe
        for p in sorted(REDOX_SRC_DIR.glob("*.py")):
            if p.is_file():
                tar.add(p, arcname="src/redox/" + p.name)
        # 3. Persistent PID-1 showcase server
        tar.add(SERVER_SCRIPT_PATH, arcname="server.py")

    return base64.b64encode(buf.getvalue()).decode("ascii")


def _upload_and_restart(base_url: str, api_key: str, box_id: str, gemini_key: str) -> None:
    b64_archive = _pack_app_bundle()
    chunk_size = 32000
    _exec_sync(
        base_url,
        api_key,
        box_id,
        "sh",
        ["-c", f"mkdir -p {APP_ROOT} && rm -f /tmp/redox_app.b64"],
    )
    for idx in range(0, len(b64_archive), chunk_size):
        chunk = b64_archive[idx : idx + chunk_size]
        res = _exec_sync(
            base_url,
            api_key,
            box_id,
            "python3",
            ["-c", "import sys; open('/tmp/redox_app.b64','a').write(sys.argv[1])", chunk],
        )
        if res.get("exit_code", 0) != 0:
            raise RuntimeError(f"Chunk upload failed: {res}")

    # Optionally write server-side GEMINI_API_KEY outside webroot (mode 0600)
    if gemini_key:
        _exec_sync(
            base_url,
            api_key,
            box_id,
            "python3",
            [
                "-c",
                (
                    "import os, sys; p = sys.argv[1]; k = sys.argv[2]; "
                    "open(p, 'w').write('GEMINI_API_KEY=' + k + '\\n'); os.chmod(p, 0o600)"
                ),
                f"{APP_ROOT}/.server.env",
                gemini_key,
            ],
        )

    extract_and_verify = f"""
import base64, hashlib, io, json, platform, shutil, tarfile
raw = base64.b64decode(open('/tmp/redox_app.b64').read())
for sub in ('demo-site', 'src'):
    shutil.rmtree('{APP_ROOT}/' + sub, ignore_errors=True)
with tarfile.open(fileobj=io.BytesIO(raw), mode='r:gz') as tar:
    tar.extractall('{APP_ROOT}')
bundle = json.load(open('{APP_ROOT}/demo-site/data/demo_bundle.json', encoding='utf-8'))
for key, run in bundle['runs'].items():
    prev = '0' * 64
    items = run.get('chain_items', [])
    assert items, f'Missing chain_items in {{key}}'
    for ev in items:
        h = hashlib.sha256((prev + ev['canonical_body']).encode('utf-8')).hexdigest()
        assert ev['prev_hash'] == prev and ev['hash'] == h, f'Chain failed in {{key}}'
        prev = h
    print(f'BOXLITE_VERIFY_OK {{key}}: {{len(items)}} events root={{prev[:16]}}...')
print('BOXLITE_VM_KERNEL:', platform.platform())
"""
    verify_res = _exec_sync(base_url, api_key, box_id, "python3", ["-c", extract_and_verify])
    print(verify_res.get("stdout", "").strip(), flush=True)
    if verify_res.get("exit_code", 0) != 0:
        raise RuntimeError(f"In-VM verification failed: {verify_res}")

    # Restart server cleanly — PID-1 supervisor loop respawns it automatically within 1s
    _exec_sync(base_url, api_key, box_id, "sh", ["-c", "pkill -f server.py || true"])
    time.sleep(2.5)
    ps_check = _exec_sync(
        base_url,
        api_key,
        box_id,
        "sh",
        ["-c", "ps aux | grep server.py | grep -v grep"],
    )
    print("PID1_SERVER_CHECK:", ps_check.get("stdout", "").strip(), flush=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Deploy persistent REDOX RXN showcase on BoxLite Cloud.")
    parser.add_argument("--update", metavar="BOX_ID", help="Hot-update an existing PID-1 BoxLite micro-VM.")
    args = parser.parse_args(argv)

    api_key = os.environ.get("BOXLITE_API_KEY", "").strip()
    if not api_key:
        print("error: BOXLITE_API_KEY environment variable is required.", file=sys.stderr)
        return 2
    gemini_key = os.environ.get("GEMINI_API_KEY", "").strip()
    base_url = os.environ.get("BOXLITE_REST_URL", DEFAULT_REST_URL).strip()

    if args.update:
        box_id = args.update.strip()
        box_name = "(existing)"
        print(f"[1/3] Ensuring existing BoxLite micro-VM ({box_id}) is started...", flush=True)
        _api_request(base_url, api_key, "POST", f"/v1/default/boxes/{box_id}/start", {})
        print("[2/3] Uploading updated showcase + Python engine & restarting PID-1 server...", flush=True)
        _upload_and_restart(base_url, api_key, box_id, gemini_key)
        print("[3/3] Checking public HTTPS preview tunnel...", flush=True)
    else:
        box_name = os.environ.get("BOXLITE_BOX_NAME", f"redox-rxn-live-{int(time.time())}")
        print(f"[1/4] Creating persistent PID-1 BoxLite micro-VM ({box_name}, auto_stop=0)...", flush=True)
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
                "auto_stop": 0,
                "entrypoint": ["sh"],
                "cmd": ["-c", PID1_SUPERVISOR_CMD],
                "network": {"inbound": {"mode": "enabled"}},
            },
        )
        box_id = created.get("box_id") or created.get("id")
        if not box_id:
            raise RuntimeError(f"Unexpected BoxLite create response: {created}")
        print(f"      Box ID: {box_id} (auto_stop={created.get('auto_stop')}, auto_resume={created.get('auto_resume')})", flush=True)

        print("[2/4] Starting persistent BoxLite micro-VM...", flush=True)
        _api_request(base_url, api_key, "POST", f"/v1/default/boxes/{box_id}/start", {})

        print("[3/4] Uploading showcase + unmodified src/redox walls engine & verifying chains...", flush=True)
        _upload_and_restart(base_url, api_key, box_id, gemini_key)

        print("[4/4] Opening public BoxLite Cloud HTTPS preview tunnel...", flush=True)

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

    print("\n=== PERSISTENT BOXLITE DEPLOYMENT COMPLETE ===", flush=True)
    print(f"Box ID:      {box_id}", flush=True)
    print(f"Box Name:    {box_name}", flush=True)
    print(f"Preview URL: {uri}", flush=True)

    with urllib.request.urlopen(uri, timeout=20) as resp:
        html = resp.read().decode("utf-8", "replace")
        assert resp.status == 200 and "REDOX" in html
        print(f"Live HTML:   HTTP {resp.status} OK ({len(html)} bytes)", flush=True)

    with urllib.request.urlopen(uri.rstrip("/") + "/api/status", timeout=20) as resp:
        status_json = json.loads(resp.read().decode("utf-8", "replace"))
        print(f"Live API:    HTTP {resp.status} OK -> {status_json}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
