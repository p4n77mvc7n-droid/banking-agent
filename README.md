# Banking Agent · 招商银行年报分析

从巨潮资讯公开公告发现 A 股年报全文，保存 PDF 和 SHA-256，提取集团财务表格，复算后发布本地快照。当前正式样本为招商银行 2023—2025 年。支持跨年对照、规模与利率分解、收入增量分解、逐字段原文核查、指标问答及 CSV、JSON、Excel、PDF 导出。

## 运行

使用 Python 3.12，在项目根目录执行。首次联网下载三份公开年报，约 42 MiB。无需 API 密钥或浏览器登录。

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m data.pipeline
.venv/bin/python -m streamlit run app.py --server.address 127.0.0.1 --server.port 8516
```

macOS 配好环境后可以双击「启动年报分析.command」。[本地页面](http://127.0.0.1:8516)支持查询“2025年归母净利润”“2023至2025年净息差和营业收入”。只答已验证字段，原因推断、跨行对比和全文自由问答尚未开放。

## 数据与版本

| 命令 | 操作 |
|---|---|
| `.venv/bin/python -m data.pipeline` | 从巨潮网页查询接口发现公告，核对来源，下载缺失的原件并更新 |
| `.venv/bin/python -m data.pipeline --offline` | 禁止联网，仅用本地已验证的 PDF 复算 |
| `.venv/bin/python -m data.pipeline --pinned` | 查询接口不可用时，直接使用已核对的巨潮公告直链，仍验证哈希 |
| `.venv/bin/python -m data.pipeline --rollback` | 将当前快照切换到上一个可用真实版本 |
| `.venv/bin/python -m pytest tests -q` | 运行测试，涉及原件的测试需先构建 |
| `.venv/bin/python hooks/restore_v1.py` | 仅原电脑可用，验证本地旧版压缩包，在独立目录恢复旧程序，不切换线上数据 |

- [data catch 采集与清洗](data/data%20catch/README.md) 是 data 下第一个业务目录。Python 入口为 data.pipeline，保留 src.pipeline 兼容入口。
- data/real/raw 保管年报及下载记录。queries 保存公告候选。snapshots 的每个版本包含 panel.csv、manifest.csv、evidence.csv、checks.csv 和完整性清单。
- 发布前核验来源、原件指纹、字段、证据行、跨年关系和面板复算结果。失败时命令返回非零，旧版本保持可用。读取失败时依次验证 LAST_GOOD、PREVIOUS，全部不可用则停止展示。
- 仅上传代码、测试、说明、公开链接和校验指纹。年报、数据快照、旧版归档、缓存与本机密钥均在 Git 之外。新克隆可用 `git config --local core.hooksPath hooks` 启用提交前检查。
- 测试中用构造的边界输入验证缺失、异常等情形。业务系统不读取测试数据。档案恢复只用于显式回看旧代码，旧版中仍含原模拟模块。

详细说明见 [口径](docs/年报口径.md)、[验证记录](docs/evaluation.md) 和 [项目评价](docs/项目评价与下一步.md)。
