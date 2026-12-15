"""Block accidental local data, credentials and caches in the Git index."""
import re
import subprocess
from pathlib import PurePosixPath

for raw in subprocess.check_output(["git","ls-files","-z"]).split(b"\0"):
    if not raw:
        continue
    path = PurePosixPath(raw.decode())
    if (set(path.parts) & {".rollback",".cache",".venv","__pycache__","reports"}
            or path.name.startswith(".env") or path.name == "secrets.toml"
            or path.suffix.lower() in {".pdf",".csv",".xlsx",".jsonl",".key",".pem",".zip",".npy"}
            or (path.parts[0]=="data" and path.parts[1] not in {"data catch", "__init__.py"})):
        raise SystemExit(f"拒绝提交本地数据或配置 {path}")
    body = subprocess.check_output(["git", "show", f":{path}"])
    if re.search(rb"(?:gh[pousr]_[a-zA-Z0-9]{30,}|github_pat_[a-zA-Z0-9_]{30,}|sk-[a-zA-Z0-9_-]{30,}|-----BEGIN [A-Z ]*PRIVATE KEY-----|/U[s]ers/[^/]+/)", body):
        raise SystemExit(f"请检查凭据或本机路径 {path}")
