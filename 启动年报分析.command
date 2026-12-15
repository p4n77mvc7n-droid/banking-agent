#!/bin/zsh
set -eu
cd "$(dirname "$0")"
export PYTHONDONTWRITEBYTECODE=1
if [[ ! -x .venv/bin/python ]]; then
    echo '请按 README.md 安装项目环境。'
    exit 1
fi
if [[ ! -f data/real/CURRENT && ! -f data/real/LAST_GOOD ]]; then
    .venv/bin/python -m data.pipeline
fi
if curl -fsS --max-time 2 http://127.0.0.1:8516/_stcore/health 2>/dev/null | grep -qx ok; then
    open http://127.0.0.1:8516
else
    exec .venv/bin/python -m streamlit run app.py --server.address 127.0.0.1 --server.port 8516 --server.headless false
fi
