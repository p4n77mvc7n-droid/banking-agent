# Banking Intelligence Agent - 容器化部署（手册 Day 13）
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# 密钥通过环境变量注入，不打包进镜像
EXPOSE 8501
HEALTHCHECK CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8501/_stcore/health', timeout=4)"

CMD ["sh","-c","python -m data.pipeline && exec streamlit run app.py --server.address=0.0.0.0 --server.port=8501"]
