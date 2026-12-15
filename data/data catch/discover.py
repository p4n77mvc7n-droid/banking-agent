"""巨潮资讯网页公开查询，限定招商银行沪市 A 股年报。"""
import datetime as dt
import json
import re
import time
import unicodedata
from pathlib import Path

import requests

ENDPOINT = "https://www.cninfo.com.cn/new/hisAnnouncement/query"
PAGE = "https://www.cninfo.com.cn/new/disclosure/stock?orgId=gssh0600036&stockCode=600036"
REGISTRY = Path(__file__).with_name("sources.json")
STATIC = "https://static.cninfo.com.cn/"
CODE, ORG = "600036", "gssh0600036"


def request_page(page, start, end):
    params = dict(pageNum=page, pageSize=30, column="sse", tabName="fulltext",
                  plate="", stock=f"{CODE},{ORG}", searchkey="", secid="",
                  category="category_ndbg_szsh", trade="", sortName="", sortType="",
                  seDate=f"{start}-01-01~{end}-12-31", isHLtitle="true")
    resp = requests.post(ENDPOINT, data=params, headers={"Referer": PAGE},
                         timeout=(8, 25), allow_redirects=False)
    resp.raise_for_status()
    if resp.status_code != 200:
        raise ValueError("巨潮查询发生跳转或未成功")
    return resp.json()


def query(years, request=request_page, pause=time.sleep):
    rows = []
    start, end = min(years)+1, max(max(years)+1, dt.date.today().year)
    for page in range(1, 21):
        if page > 1:
            pause(1.5)
        result = request(page, start, end)
        items = result.get("announcements")
        if not isinstance(items, list) or not items:
            raise ValueError("巨潮公告为空或查询结构改变")
        rows.extend(items)
        total = int(result["totalAnnouncement"])
        if not result.get("hasMore") and len(rows) == total:
            return rows
        if len(rows) >= total:
            raise ValueError("巨潮分页与总数不一致")
    raise ValueError("公告分页超限")


def select(rows, years):
    candidates = {str(y):set() for y in years}
    for r in rows:
        if (r.get("secCode"), r.get("orgId"), r.get("secName")) != (CODE, ORG, "招商银行"):
            continue
        title = unicodedata.normalize("NFKC", r["announcementTitle"])
        title = re.sub(r"</?em>|\s+", "", title)
        for year in candidates:
            if year not in title or "年度报告" not in title or "半年度" in title or "摘要" in title:
                continue
            if re.search("修订|更正|更新|补充|取消|撤销", title):
                raise ValueError(f"{year} 有修订或更正，需核对版本")
            if not re.fullmatch(rf"(?:招商银行:?)?(?:招商银行股份有限公司)?{year}年?年度报告(?:\(A股\)|全文)?", title):
                continue
            path = r["adjunctUrl"]
            match = re.fullmatch(r"finalpage/(20\d\d-\d\d-\d\d)/(\d+)\.PDF", path)
            if (r.get("adjunctType") == "PDF" and match and match[2] == str(r["announcementId"])
                    and dt.date.fromisoformat(match[1]).year == int(year)+1):
                candidates[year].add(STATIC+path)
    for y, urls in candidates.items():
        if len(urls) != 1:
            raise ValueError(f"{y} 年报全文匹配 {len(urls)} 份，需人工核验")
    return {y:next(iter(urls)) for y, urls in candidates.items()}


def discover(root, years=None):
    registry = json.loads(REGISTRY.read_text())
    years = years or [int(y) for y in registry]
    records = query(years)
    folder = root/"queries"
    folder.mkdir(exist_ok=True, parents=True)
    name = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    (folder/f"{name}.json").write_text(json.dumps(records, ensure_ascii=False, indent=2))
    sources = select(records, years)
    for y, url in sources.items():
        if y in registry and url != registry[y]:
            raise ValueError(f"{y} 巨潮公告编号变化，须先核对修订")
    print(f"巨潮公告 {len(records)} 条，选中 {len(sources)} 份全文", flush=True)
    return sources
