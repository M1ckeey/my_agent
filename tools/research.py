"""主 Agent 的科研流程与本地 MCP 客户端。"""
from dataclasses import dataclass
from pathlib import Path
import re

import yaml

from .mcp_local.client import research_mcp, servers, _request

ROOT = Path(__file__).resolve().parents[1]
SKILLS = ROOT / "skills"
DEEP_RESEARCH = "deep-research"


@dataclass(frozen=True)
class Skill:
    description: str
    instructions: str
    executor: str = "react"


def catalog() -> dict[str, Skill]:
    entries = {}
    for path in sorted(SKILLS.glob("*/SKILL.md")):
        name = path.parent.name
        if not re.fullmatch(r"[a-z0-9-]{1,64}", name) or not path.resolve().is_relative_to(SKILLS.resolve()):
            continue
        try:
            if path.stat().st_size > 32768:
                continue
            text = path.read_text(encoding="utf-8-sig")
            if not text.startswith("---\n"):
                continue
            header, body = text[4:].split("\n---\n", 1)
            meta = yaml.safe_load(header)
            if (isinstance(meta, dict) and meta.get("name") == name
                    and isinstance(meta.get("description"), str) and body.strip()):
                executor = meta.get("executor", "react")
                if executor not in ("react", "langgraph"):
                    continue
                entries[name] = Skill(meta["description"][:240], body.strip(), executor)
        except (OSError, ValueError, yaml.YAMLError):
            continue
    return entries


def load_skill(name: str) -> str:
    """按名称读取科研工作流程。遵循用户要求，技能本身不提供事实证据。

    Args:
        name: 目录中列出的技能名称。
    """
    entries = catalog()
    if name not in entries:
        raise ValueError(f"未知技能，可用技能 {list(entries)}")
    if entries[name].executor != "react":
        return "该技能需要用户在工作台显式选择。当前对话仍使用 ReAct。"
    return entries[name].instructions
