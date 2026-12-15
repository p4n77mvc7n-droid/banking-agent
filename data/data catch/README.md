# Data Catch

从仓库根目录运行 `python -m data.pipeline`。目录名中保留空格，data 包将本目录注册为子模块搜索路径。

| 文件 | 作用 |
|---|---|
| discover.py | 调用[巨潮资讯招商银行公告页](https://www.cninfo.com.cn/new/disclosure/stock?orgId=gssh0600036&stockCode=600036)对应的公开分页查询，匹配股票代码、机构、标题、报告期、公告编号、附件格式 |
| sources.json、sha256.json | 正式年度范围、已核验 PDF 链接与原件指纹 |
| policies.json | 经人工筛选的利率事件和官方页面，按事件年度与财务数据对照 |
| fetch.py | 仅限固定 HTTPS 主机，禁止重定向。缓存原件，限制文件大小和下载频率，对部分临时错误有限重试 |
| clean.py | 标题和行名定位，全半角、脚注、负数和千分位处理。对年度、单位、列数和财务关系做硬校验 |
| hooks.py | 检查来源和证据，复算面板，失败时验证历史版本 |
| pipeline.py | 构建、发布、读取及回退。默认只处理配置年度 |

## 加入新年报

1. 用 discover 查询候选，例如在项目根目录运行 `python -c "from data.discover import discover; from data.fetch import DATA; print(discover(DATA, [2022]))"`。核对原始公告、全文、修订记录、会计口径。查询渠道是网页使用的公开接口，结构可能变更。
2. 在隔离目录用 fetch.collect 和 pipeline.bundle 检查新文件。不要将新哈希自动写入信任清单。确认签名、页码、正负号和上期可比性后，把年份与直链加入 sources.json，把直链与 SHA-256 配对加入 sha256.json。旧版本所需指纹应保留。
3. 增加回归测试后重新执行完整流程。多份全文、修订、字段缺失或比较列冲突须人工复核。单一 URL 默认复用缓存，定期在隔离目录独立复抓以发现原链接换件。

当前只支持招商银行文本层 A 股年报。主解析器处理标签内空格，严格区分负数与脚注。备用解析器在主解析结构失败后整份重试，失败即停止。没有引入近似数值纠错或自动插补。
