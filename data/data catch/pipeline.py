"""Run from the repository root with python -m data.pipeline [--offline]."""
from __future__ import annotations

import argparse
import csv
import io
import json
import tempfile
import re
from .discover import discover, REGISTRY
from .hooks import before_publish, on_failure, validate_files
from pathlib import Path

from .clean import BANK, F, RATIOS, parse_pdf, pct, reconcile, require
from .fetch import DATA, atomic, collect, digest


def as_csv(rows):
    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=list(rows[0]))
    writer.writeheader()
    writer.writerows(rows)
    return out.getvalue().encode("utf-8-sig")


def analyze(y, periods):
    current, base = periods[y], periods[y-1]
    require(set(current) == set(F), "字段不完整")
    record = {"年度": y, "银行": BANK, "口径": "集团合并"}
    for key, label in F.items():
        record[label + ("（%）" if key in RATIOS else "（亿元）")] = (
            current[key] if key in RATIOS else f"{current[key]/100:.2f}")
    for key in ("revenue", "profit", "parent_profit", "nii", "fees", "other", "earning_assets"):
        delta = current[key] - base[key]
        record[F[key]+"增量（亿元）"] = f"{delta/100:.2f}"
        record[F[key]+"同比（%）"] = pct(delta, base[key])
    record["净利息收益率变动（基点）"] = int((current["nim"] - base["nim"]) * 100)
    return record


def bundle(root, manifest):
    checks, evidence, panel = [], [], []
    prior = prior_year = None
    for m in manifest:
        y = m["year"]
        require(prior_year is None or y == prior_year+1, "报告年份重复或不连续")
        periods, cells = parse_pdf(root / "raw" / m["filename"], m)
        checks.extend(reconcile(y, periods, prior))
        panel.append(analyze(y, periods))
        evidence.extend(cells)
        prior, prior_year = periods[y], y
    require(panel, "未配置来源")
    sources = [dict(**m, code="600036", bank=BANK, title=f"招商银行股份有限公司{m['year']}年度报告（A股）",
                    is_demo=False) for m in manifest]
    return {"panel.csv": as_csv(panel), "evidence.csv": as_csv(evidence),
            "checks.csv": as_csv(checks), "manifest.csv": as_csv(sources)}


def publish(files, root):
    before_publish(files)
    hashes = {name: digest(body) for name, body in files.items()}
    index = json.dumps(hashes, sort_keys=True, indent=2).encode()
    version = digest(index)[:16]
    folder = root / "snapshots" / version
    folder.parent.mkdir(parents=True, exist_ok=True)
    if not folder.exists():
        with tempfile.TemporaryDirectory(dir=folder.parent) as tmp:
            for name, body in files.items():
                (Path(tmp) / name).write_bytes(body)
            (Path(tmp) / "hashes.json").write_bytes(index)
            Path(tmp).rename(folder)
    verify(folder)
    try:
        old = latest(root)
    except (OSError, ValueError):
        old = None
    if old is not None and old != folder:
        atomic(root/"PREVIOUS", old.name.encode())
    atomic(root/"CURRENT", version.encode())
    atomic(root/"LAST_GOOD", version.encode())
    return folder


def verify(folder):
    from .hooks import FILES
    index = (folder/"hashes.json").read_bytes()
    require(digest(index)[:16] == folder.name, "校验清单已改变")
    hashes = json.loads(index)
    require(isinstance(hashes, dict) and set(hashes) == FILES, "快照校验清单无效")
    files = {}
    for name, sha in hashes.items():
        files[name] = (folder/name).read_bytes()
        require(digest(files[name]) == sha, f"{name} 校验失败")
    validate_files(files)


def latest(root=DATA, pointer="CURRENT"):
    name = (root/pointer).read_text().strip()
    require(re.fullmatch("[0-9a-f]{16}", name), "非法版本号")
    folder = root/"snapshots"/name
    verify(folder)
    return folder


def resolve(root=DATA):
    try:
        return latest(root), ""
    except (OSError, ValueError) as error:
        for pointer in ("LAST_GOOD", "PREVIOUS"):
            try:
                backup = latest(root, pointer)
            except (OSError, ValueError):
                continue
            atomic(root/"CURRENT", backup.name.encode())
            atomic(root/"LAST_GOOD", backup.name.encode())
            return backup, f"当前数据不可用，已回退到 {backup.name}。{error}"
        raise ValueError("没有可用的已验证真实快照") from error


def rollback(root=DATA):
    previous = latest(root, "PREVIOUS")
    try:
        active = latest(root)
    except (OSError, ValueError):
        active = None
    atomic(root/"CURRENT", previous.name.encode())
    atomic(root/"LAST_GOOD", previous.name.encode())
    if active and active != previous:
        atomic(root/"PREVIOUS", active.name.encode())
    return previous


def run(root=DATA, offline=False, pinned=False):
    try:
        sources = None if offline or pinned else discover(root)
        manifest = collect(root, offline, sources)
        require([str(m["year"]) for m in manifest] == sorted(json.loads(REGISTRY.read_text())),
                "未完整覆盖配置年度")
        pins = json.loads(Path(__file__).with_name("sha256.json").read_text())
        for record in manifest:
            require(pins.get(record["url"]) == record["sha256"], "原件指纹变化，需人工核对")
        return publish(bundle(root, manifest), root)
    except Exception as exc:
        on_failure(root, exc)
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--offline", action="store_true", help="仅使用本地缓存")
    mode.add_argument("--pinned", action="store_true", help="直接下载已核验直链，跳过在线查询")
    mode.add_argument("--rollback", action="store_true", help="切换回上一份已验证的真实快照")
    args = parser.parse_args()
    print(rollback() if args.rollback else run(offline=args.offline, pinned=args.pinned))


if __name__ == "__main__":
    main()
