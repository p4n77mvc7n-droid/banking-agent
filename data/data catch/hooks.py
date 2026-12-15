"""发布与读取共用同一套真实来源检查。钩子不接收任意外部命令。"""
import csv
import io
import json
from pathlib import Path

from .clean import BANK, F, RATIOS, BRIDGE, AMOUNT, number, require, reconcile, compact

FILES = {"panel.csv", "manifest.csv", "evidence.csv", "checks.csv"}


def validate_files(files):
    from .pipeline import analyze
    require(set(files) == FILES, "快照文件集合不完整")
    trusted = json.loads(Path(__file__).with_name("sha256.json").read_text())

    def read(name):
        rows = list(csv.DictReader(io.StringIO(files[name+".csv"].decode("utf-8-sig"))))
        require(rows, f"空文件 {name}")
        return rows

    try:
        sources, panel, evidence, checks = map(read, ("manifest", "panel", "evidence", "checks"))
        years = [int(m["year"]) for m in sources]
        require(years == list(range(years[0], years[-1]+1)), "报告年度不连续或重复")
        require(len(panel) == len(years) and len(evidence) == len(years)*45, "数据行数不匹配")
        previous = None
        expected_checks = []
        for source, output, year in zip(sources, panel, years, strict=True):
            require(source["is_demo"] == "False" and source["bank"] == BANK
                    and source.get("code", "600036") == "600036"
                    and trusted.get(source["url"]) == source["sha256"], "未核验的年报来源或文件哈希")
            periods = {year:{}, year-1:{}}
            for row in evidence:
                if row["report_year"] != str(year):
                    continue
                k, period = row["field"], int(row["period"])
                require(row["is_demo"] == "False" and row["scope"] == "集团合并"
                        and row["sha256"] == source["sha256"] and int(row["pdf_page"]) > 0
                        and row["url"] == source["url"]+"#page="+row["pdf_page"]
                        and row["token"] in row["original_line"] and row["label"] == F[k]
                        and row["unit"] == ("%" if k in RATIOS else AMOUNT), "字段证据来源不匹配")
                label = "合计" if k == "earning_assets" else "净利息收入变动" if k in BRIDGE else F[k]
                require(compact(row["original_line"]).startswith(label), "证据原行与字段不符")
                value = number(row["token"], k in RATIOS)
                require(str(value) == row["value"] and k not in periods[period], "字段异常或重复")
                periods[period][k] = value
            require(set(periods[year-1]) == set(F)-set(BRIDGE), "比较期字段缺失")
            expected_checks.extend(reconcile(year, periods, previous))
            expected = {key:str(val) for key,val in analyze(year, periods).items()}
            require(output == expected, "面板与原始字段复算结果不符")
            previous = periods[year]
        require(checks == [{k:str(v) for k,v in c.items()} for c in expected_checks], "校验记录不匹配")
    except (KeyError, TypeError, IndexError, csv.Error) as exc:
        raise ValueError(f"快照结构损坏 {exc}") from exc


def before_publish(files):
    validate_files(files)


def on_failure(root, error):
    """不把本次失败报告成更新成功。仅在指针损坏时切换到已验证版本。"""
    from .pipeline import resolve
    try:
        folder, _ = resolve(root)
        status = f"保留真实快照 {folder.name}"
    except (OSError, ValueError):
        status = "没有有效的历史年报，停止发布"
    print(f"更新失败，{status}。{error}")
