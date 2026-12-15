"""显式恢复代码副本。在隔离目录解包，不覆盖工作区、不自动执行旧版。"""
from hashlib import sha256
from pathlib import Path
from shutil import copytree
from tempfile import mkdtemp
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]


def restore(archive=ROOT/".rollback/v1.zip"):
    if sha256(archive.read_bytes()).hexdigest() != archive.with_suffix(".sha256").read_text().strip():
        raise ValueError("旧版归档校验失败")
    with ZipFile(archive) as z:
        for name in z.namelist():
            if Path(name).is_absolute() or ".." in Path(name).parts or "\\" in name:
                raise ValueError("归档路径不安全")
        if z.testzip() or "app.py" not in z.namelist():
            raise ValueError("归档不完整")
        target = Path(mkdtemp(prefix="v1-",dir=archive.parent))
        z.extractall(target)
        raw = ROOT/"data/real/raw"
        if raw.is_dir():
            copytree(raw, target/"data/real/raw")
    return target


if __name__ == "__main__":
    print(restore())
