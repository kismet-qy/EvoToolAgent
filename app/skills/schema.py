"""SkillSpec schema — metadata contracts for workflows, tools, safety rules, and eval links."""

from pydantic import BaseModel


class SkillSpec(BaseModel):
    skill_id: str
    name: str
    version: str = "1.0"
    description: str = ""
    domain: str = "airline"
    workflows: list[str] = []
    trigger_examples: list[str] = []
    query_only_examples: list[str] = []
    execution_examples: list[str] = []
    allowed_tools: list[str] = []
    dangerous_tools: list[str] = []
    forbidden_direct_tools: list[str] = []
    requires_confirmation: bool = False
    confirmation_rules: list[str] = []
    state_keys: list[str] = []
    safety_rules: list[str] = []
    failure_modes: list[str] = []
    related_eval_suites: list[str] = []
    related_eval_cases: list[str] = []
    future_runtime_use: str = ""
    owner: str = ""
