"""Agent 输出结构（手册 8.1）。

用 Pydantic 定义并校验，不依赖 Prompt 要求模型输出合法 JSON。
区分「可核验事实 facts」「解释/推论 analysis」「局限 limitations」「来源 sources」。
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class Fact(BaseModel):
    statement: str = Field(description="可核验事实陈述")
    value: str = Field(default="", description="数值或原文")
    source: str = Field(default="", description="数据文件 / 报告名称")
    page: int | None = Field(default=None, description="页码，来自真实元数据，不得编造")
    is_demo: bool = Field(default=False, description="来源是否为模拟语料")


class Analysis(BaseModel):
    statement: str = Field(description="解释或推论")
    evidence: list[str] = Field(default_factory=list, description="支持该解释的事实索引")
    confidence: Literal["low", "medium", "high"] = "medium"


class Source(BaseModel):
    name: str
    year: int | None = None
    page: int | None = None
    kind: Literal["structured_data", "annual_report", "other"] = "other"
    is_demo: bool = False


class AgentOutput(BaseModel):
    task_type: str = "general"
    query: str = ""
    summary: str = ""
    facts: list[Fact] = Field(default_factory=list)
    analysis: list[Analysis] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    sources: list[Source] = Field(default_factory=list)
    trace: list[dict] = Field(default_factory=list, description="工具调用与节点执行轨迹")
    elapsed_ms: int = 0

    def model_dump_safe(self) -> dict:
        return self.model_dump(mode="json")
