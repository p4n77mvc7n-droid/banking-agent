import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def test_layout():
    assert (ROOT/"data/data catch/clean.py").is_file()
    assert not any((ROOT/p).exists() for p in ("data/demo", "data/index", "reports/output"))
    assert "demo" not in (ROOT / "app.py").read_text().lower()


def test_select_and_reject_ambiguous():
    from data.discover import select
    row = dict(secCode="600036", orgId="gssh0600036", secName="招商银行",
               announcementId="1225047590", announcementTitle="招商银行股份有限公司2025年度报告",
               adjunctType="PDF", adjunctUrl="finalpage/2026-03-28/1225047590.PDF")
    bad = [dict(row, announcementTitle=row["announcementTitle"]+s) for s in ("摘要", "英文版", "董事会决议")]
    bad += [dict(row, secCode="000001"), dict(row, adjunctUrl="https://example.org/a.pdf"),
            dict(row, announcementTitle="招商银行2025年半年度报告")]
    assert select(bad+[row, row], [2025]) == {"2025": "https://static.cninfo.com.cn/"+row["adjunctUrl"]}
    with pytest.raises(ValueError):
        select(bad, [2025])
    for change in [dict(announcementId="1225047591", adjunctUrl="finalpage/2026-03-28/1225047591.PDF"),
                   dict(announcementTitle="招商银行股份有限公司2025年度报告（修订版）")]:
        with pytest.raises(ValueError):
            select([row, dict(row, **change)], [2025])


def test_query_pagination():
    from data.discover import query
    def request(page, start, end):
        assert start == 2024 and end == 2026
        return {"announcements": [{"id": page}], "totalAnnouncement":2, "hasMore": page == 1}
    assert query([2023,2024,2025], request=request, pause=lambda _:None) == [{"id":1},{"id":2}]


def test_split_labels():
    from data.clean import row
    assert row(["净 手续费及佣金收入 75,258 72,094"], "净手续费及佣金收入", 2)[1][0] == "75,258"
    with pytest.raises(ValueError):
        row(["净手续费及佣金收入 75 258 72,094"], "净手续费及佣金收入", 2)


def test_scope():
    from data.clean import number
    with pytest.raises(ValueError):
        number("10 30")


@pytest.fixture
def real_files():
    from data.pipeline import latest
    if not (ROOT/"data/real/CURRENT").exists():
        pytest.skip("需要本地快照")
    return {f.name:f.read_bytes() for f in latest().glob("*.csv")}


def test_rollback(tmp_path, real_files):
    from data.pipeline import publish, latest, rollback, resolve
    first = publish(real_files, tmp_path)
    second = publish(dict(real_files, **{"panel.csv": real_files["panel.csv"].replace(b"\r\n", b"\n")}), tmp_path)
    assert second != first
    assert latest(tmp_path) == second
    assert rollback(tmp_path) == first
    assert latest(tmp_path) == first
    publish({f.name:f.read_bytes() for f in second.glob("*.csv")}, tmp_path)
    (second/"panel.csv").write_bytes(b"broken")
    active, reason = resolve(tmp_path)
    assert reason and active == first
    assert latest(tmp_path) == first
    (first/"panel.csv").write_bytes(b"broken")
    with pytest.raises(ValueError):
        resolve(tmp_path)


def test_no_untrusted_publish(tmp_path, real_files):
    from data.pipeline import publish, latest
    first = publish(real_files, tmp_path)
    for name, contents in [("evidence.csv", real_files["evidence.csv"].replace(b"False", b"True",1)),
                           ("manifest.csv",real_files["manifest.csv"].replace(b"cninfo", b"untrusted")),
                           ("panel.csv",real_files["panel.csv"].replace(b"3375.32", b"8888.88")),
                           ("checks.csv",b"")]:
        with pytest.raises(ValueError):
            publish(dict(real_files, **{name:contents}), tmp_path)
        assert latest(tmp_path)==first


def test_recovery_guard(tmp_path, real_files):
    from data.pipeline import publish, resolve
    good = publish(real_files, tmp_path)
    (tmp_path/"CURRENT").write_text("../../wrong")
    assert resolve(tmp_path)[0] == good


def test_real_agent(real_files):
    from agent.graph import run_agent
    result = run_agent("招商银行2025年净息差和营业收入")
    assert {f.value for f in result.facts} == {"1.87%", "3375.32 亿元"}
    assert {f.page for f in result.facts} == {14,16}
    for query in ["2025年未知指标", "2020年招商银行净息差", "工商银行2025年净息差", "招行和平安银行2025年营收"]:
        assert not run_agent(query).facts


def test_negative_cells_not_footnotes():
    from data.clean import row
    assert row(["其他资产减值损失 (189) (843)"], "其他资产减值损失", 2)[1] == ["(189)", "(843)"]


def test_archive_guard(tmp_path):
    from hooks.restore_v1 import restore
    from zipfile import ZipFile
    from hashlib import sha256
    bundle = tmp_path/"v1.zip"
    with ZipFile(bundle,"w") as z:
        z.writestr("../app.py", "")
    bundle.with_suffix(".sha256").write_text(sha256(bundle.read_bytes()).hexdigest())
    with pytest.raises(ValueError):
        restore(bundle)
    assert not (tmp_path/"app.py").exists()


def test_publication_failure_preserves_last_good(tmp_path, real_files):
    from data.pipeline import run, publish, latest
    first = publish(real_files, tmp_path)
    with pytest.raises(FileNotFoundError):
        run(tmp_path, offline=True)
    assert latest(tmp_path) == first


def test_non_report_cannot_be_released(tmp_path, real_files):
    from data.pipeline import publish
    from data.hooks import validate_files
    import csv, io
    from data.pipeline import as_csv
    rows = list(csv.DictReader(io.StringIO(real_files["evidence.csv"].decode("utf-8-sig"))))
    rows[0]["original_line"] = "不对应的表格行 " + rows[0]["token"]
    with pytest.raises(ValueError):
        validate_files(dict(real_files, **{"evidence.csv":as_csv(rows)}))
