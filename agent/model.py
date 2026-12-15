"""Opt-in Chat Completions. The model can only refer to recorded amounts by token."""

import json
import os
import re
import string
from pathlib import Path

import httpx
from dotenv import dotenv_values

from .schemas import AgentOutput, Fact

# A browser-supplied URL must never receive a server credential.
PROVIDERS = {
    "DeepSeek": (
        "https://api.deepseek.com/chat/completions",
        "deepseek-flash",
        "BANKING_DEEPSEEK_KEY",
    ),
    "通义千问": (
        "https://dashscope.aliyuncs.com/compatible-mode/v1/chat/completions",
        "qwen-plus",
        "BANKING_QWEN_KEY",
    ),
    "本机服务": ("http://127.0.0.1:11434/v1/chat/completions", "qwen3:4b", None),
}
ENV_FILE = Path(__file__).resolve().parents[1] / ".env"


def server_key(provider):
    name = PROVIDERS[provider][2]
    if not name:
        return ""
    return (os.getenv(name) or dotenv_values(ENV_FILE, interpolate=False).get(name) or "").strip()


def render(text: str, facts: list[Fact]) -> str:
    if not isinstance(text, str):
        raise TypeError("响应结构无效")
    tokens = {letter: f for letter, f in zip(string.ascii_uppercase, facts)}
    used = re.findall(r"\{([A-Z])\}", text)
    body = re.sub(r"\{[A-Z]\}", "", text)
    if (
        not used
        or not set(used) <= tokens.keys()
        or len(text) > 600
        or re.search(r"[\d{}<>%％/#@\[\]]|https?:|www\.", body, re.I)
    ):
        raise ValueError("未通过引用核对")

    def replace(m):
        f = tokens[m[1]]
        return f"{f.value}（第 {f.page} 页）"

    return re.sub(r"\{([A-Z])\}", replace, text).strip()


def explain(out: AgentOutput, provider: str, key: str, model: str) -> str:
    url, _, variable = PROVIDERS[provider]
    if not out.facts or any(f.is_demo or not f.page for f in out.facts):
        raise ValueError("缺少年报依据")
    if not re.fullmatch(r"[a-zA-Z0-9_.:/-]{1,96}", model):
        raise ValueError("模型名无效")
    headers = {}
    if variable:
        if not key.strip():
            raise ValueError("未提供密钥")
        headers["Authorization"] = "Bearer " + key.strip()
    facts = {
        letter: f"{f.statement} {f.value}" for letter, f in zip(string.ascii_uppercase, out.facts)
    }
    system = (
        "你是银行年报研究员。根据所给事实写一段简短的中文解读，提出一个待核实的问题。"
        '仅输出 JSON 对象，格式为 {"text":"净息差为{A}。"}。'
        "引用至少一个事实，花括号内使用对应字母，系统自动替换为数值、单位及页码。"
        "禁止直接书写数字、链接、金额或页码。不要推断单项政策的因果贡献或提供投资建议。"
    )
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": system},
            {
                "role": "user",
                "content": json.dumps(
                    {"topic": out.task_type, "facts": facts, "context": out.summary},
                    ensure_ascii=False,
                ),
            },
        ],
        "stream": False,
        "max_tokens": 1800,
        "response_format": {"type": "json_object"},
    }
    if provider == "DeepSeek":
        payload["thinking"] = {"type": "disabled"}
    with httpx.Client(
        timeout=httpx.Timeout(45, connect=6), follow_redirects=False, trust_env=False
    ) as client:
        response = client.post(url, headers=headers, json=payload)
        response.raise_for_status()
        content = response.json()["choices"][0]["message"]["content"]
    if not isinstance(content, str) or (key and key in content):
        raise ValueError("响应无效")
    return render(json.loads(content)["text"], out.facts)
