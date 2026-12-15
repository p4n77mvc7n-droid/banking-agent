# Banking Agent

**v0.11 · 银行年度经营分析**

基于巨潮资讯披露的招商银行 A 股年报，比较 2023—2025 年经营表现。每项财务指标都可以追溯到 PDF 页码和原始表格行。年报计算、问答、图表与导出在本地完成，无需模型密钥。

## 从一个问题开始

在侧边栏选择报告年度，进入以下专题。默认展示经营概览。

| 专题 | 可以回答的问题 |
| --- | --- |
| 经营概览 | 净利息收入和营业收入分别由哪些项目推动？ |
| 净息差 | 生息资产规模与利率变化分别带来多少净利息收入变动？ |
| 盈利能力 | 归母净利润和加权 ROE 的方向是否一致？ |
| 成本效率 | 成本收入比与管理费用如何变化？ |
| 资产质量 | 不良贷款率和拨备覆盖率是否同向变化？ |
| 收入结构 | 净手续费及佣金、其他净收入如何变化？ |
| 政策对照 | 报告期内有哪些利率政策和 LPR 报价变化？ |

在问答框输入「2025 年营业收入同比」「2023 至 2025 年净息差和营业收入」或「降息对净息差有什么影响」。指标问答按规则识别已支持的指标和专题。政策事件仅提供同期背景，单家银行的年度数据无法识别单项政策的因果贡献。

## 本机运行

使用 Python 3.12。在项目根目录运行以下命令。

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m data.pipeline
.venv/bin/python -m streamlit run app.py --server.address 127.0.0.1 --server.port 8516
```

首次运行需要联网下载三份年报，约 42 MiB。打开 [本机页面](http://127.0.0.1:8516)。macOS 可使用 [启动年报分析.command](启动年报分析.command)，启动器优先使用已配置的 `.cache/v011` 隔离环境，其他情况下使用 `.venv`。Apple Silicon 的完整依赖版本见 [Lock File](requirements-macos-py312.lock)。

## 可选的 AI 解读

在「解读方式」选择供应商，在当前专题下方选择密钥来源，点击「生成本页解读」。输入问题、切换年度和查看图表均不会触发模型调用。

| 方式 | 配置 |
| --- | --- |
| 个人 API Key | 在密码框临时输入所选供应商的密钥，经 Streamlit 服务转发。切回仅本地计算可清除输入 |
| 服务端配置 | 在进程环境或项目根目录的本地 `.env` 提供 `BANKING_DEEPSEEK_KEY` 或 `BANKING_QWEN_KEY`，进程环境优先 |
| 本机服务 | 使用运行应用的主机上的 `http://127.0.0.1:11434/v1/chat/completions`，填入该服务已安装的模型名，无云端密钥 |

[DeepSeek](https://api-docs.deepseek.com/zh-cn/) 和 [通义千问](https://help.aliyun.com/en/model-studio/compatibility-of-openai-with-dashscope) 使用固定的 Chat Completions 地址。通义千问预设为中国内地公共服务地址。模型需支持 JSON 对象输出。仅向所选服务发送当前专题的公开指标和摘要，不发送整份 PDF 或问答框文本。外部调用可能产生费用。连接失败或引用不合规时仍可查看本地分析。

个人密钥只应用于本人信任的应用实例。服务端密钥会为能够访问该实例的用户提供调用能力。默认仅监听回环地址，公开部署前请先配置访问控制和调用额度。不要把密钥放入代码、网页地址、Git 或镜像。

## 数据维护与验证

下表中的 `python` 指向安装好依赖的项目解释器。

| 命令 | 用途 |
| --- | --- |
| `python -m data.pipeline` | 复查公告，下载缺失原件，复算并发布真实快照 |
| `python -m data.pipeline --pinned` | 公告查询不可用时改用已审核直链，仍检查指纹 |
| `python -m data.pipeline --offline` | 仅使用本地已验证原件重新构建 |
| `python -m data.pipeline --rollback` | 切换至上一份通过验证的快照 |
| `python -m pytest tests -q` | 回归测试，完整覆盖需要本地原件与快照 |
| `git config --local core.hooksPath hooks` | 在新克隆中启用提交前检查 |

[采集与清洗](data/data%20catch/README.md) · [财务口径](docs/年报口径.md) · [分析方法](docs/分析方法.md) · [验证记录](docs/evaluation.md)
