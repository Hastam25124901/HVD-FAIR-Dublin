"""Small helpers shared by the scripts: HTTP with retries, hashing, a provenance log."""
import csv
import hashlib
import json
import time
from datetime import datetime, timezone
from pathlib import Path

import requests

import config

SESSION = requests.Session()
SESSION.headers.update({"User-Agent": config.USER_AGENT})
MANIFEST = config.OUT_DIR / "download_manifest.csv"


def get(url, retries=3, **kw):
    """GET with simple retry/back-off. Raises on the final failure."""
    for attempt in range(1, retries + 1):
        try:
            r = SESSION.get(url, timeout=config.TIMEOUT, **kw)
            r.raise_for_status()
            return r
        except requests.RequestException as exc:
            if attempt == retries:
                raise
            print(f"  retry {attempt} for {url}: {exc}")
            time.sleep(2 * attempt)


def post_json(url, payload, retries=3):
    for attempt in range(1, retries + 1):
        try:
            r = SESSION.post(url, json=payload, timeout=config.TIMEOUT)
            r.raise_for_status()
            return r
        except requests.RequestException as exc:
            if attempt == retries:
                raise
            print(f"  retry {attempt} for {url}: {exc}")
            time.sleep(2 * attempt)


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def download(url, dest: Path, force=False):
    """Stream a file to disk once, then log url, time, size and hash (provenance, FAIR R1.2)."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() and not force:
        print(f"  cached: {dest.name}")
        return dest
    print(f"  downloading {url}")
    with SESSION.get(url, stream=True, timeout=config.TIMEOUT) as r:
        r.raise_for_status()
        with open(dest, "wb") as f:
            for chunk in r.iter_content(1 << 20):
                f.write(chunk)
    log_download(url, dest)
    return dest


def log_download(url, dest: Path):
    new = not MANIFEST.exists()
    with open(MANIFEST, "a", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if new:
            w.writerow(["retrieved_utc", "url", "file", "bytes", "sha256"])
        w.writerow([
            datetime.now(timezone.utc).isoformat(timespec="seconds"),
            url, dest.name, dest.stat().st_size, sha256(dest),
        ])


def save_json(obj, path: Path):
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False), encoding="utf-8")


def load_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))
