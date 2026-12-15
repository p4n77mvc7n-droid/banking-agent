"""Low-frequency retrieval of reviewed CNINFO annual report URLs."""
from __future__ import annotations

import hashlib
import json
import os
import re
import ssl
import tempfile
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data/real"
LIMIT = 64 * 1024 * 1024


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def atomic(path: Path, content: bytes):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        tmp.write(content)
    os.replace(tmp.name, path)


def check_pdf(content: bytes):
    if len(content) > LIMIT or not content.startswith(b"%PDF-") or b"%%EOF" not in content[-2048:]:
        raise ValueError("不是完整 PDF 或文件过大")


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ValueError("来源发生跳转，请人工检查")


def download(url):
    context = ssl.create_default_context()
    try:
        import certifi
        context.load_verify_locations(certifi.where())
    except ImportError:
        pass
    client = urllib.request.build_opener(NoRedirect, urllib.request.HTTPSHandler(context=context))
    request = urllib.request.Request(url, headers={"User-Agent": "BankReportResearch/1.0"})
    for attempt in range(3):
        try:
            with client.open(request, timeout=45) as response:
                content = response.read(LIMIT + 1)
            check_pdf(content)
            return content
        except urllib.error.HTTPError as exc:
            if exc.code not in (429, 500, 502, 503, 504) or attempt == 2:
                raise
            delay = exc.headers.get("Retry-After")
            if delay and (not delay.isdigit() or int(delay) > 90):
                raise
            time.sleep(max(2 ** (attempt+1), int(delay or 0)))
        except (urllib.error.URLError, TimeoutError):
            if attempt == 2:
                raise
            time.sleep(2 ** (attempt+1))


def collect(root=DATA, offline=False, sources=None):
    raw = root / "raw"
    raw.mkdir(parents=True, exist_ok=True)
    if sources is None:
        sources = json.loads(Path(__file__).with_name("sources.json").read_text())
    manifest = []
    for key, url in sorted(sources.items()):
        if not re.fullmatch(r"20\d\d", key) or not re.fullmatch(
            r"https://static\.cninfo\.com\.cn/finalpage/20\d\d-\d\d-\d\d/\d+\.PDF", url
        ):
            raise ValueError(f"未授权来源 {key}")
        name = f"600036-{key}-{url.split('/')[-1]}"
        path = raw / name
        meta = path.with_suffix(".json")
        if path.exists() or meta.exists():
            record = json.loads(meta.read_text())
            content = path.read_bytes()
            check_pdf(content)
            if (record["url"], record["sha256"], record["year"], record["filename"]) != (
                url, digest(content), int(key), name
            ):
                raise ValueError(f"{name} 缓存校验失败，请先隔离复查")
        else:
            if offline:
                raise FileNotFoundError(path)
            time.sleep(1.5)
            content = download(url)
            record = dict(year=int(key), filename=name, url=url, sha256=digest(content),
                          fetched_at=datetime.now(timezone.utc).isoformat(), size=len(content))
            atomic(path, content)
            atomic(meta, json.dumps(record, indent=2).encode())
        print(key, name, len(content), record["sha256"], flush=True)
        manifest.append(record)
    return manifest


if __name__ == "__main__":
    collect()
