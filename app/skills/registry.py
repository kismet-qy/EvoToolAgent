"""Skill Registry — load, validate, query skill specs. Zero-runtime, metadata only."""

import json, os, glob

from app.skills.schema import SkillSpec

_SKILLS: dict[str, SkillSpec] = {}
_LOADED = False


def _load_all() -> dict[str, SkillSpec]:
    global _SKILLS, _LOADED
    if _LOADED:
        return _SKILLS

    skills_dir = os.path.join(os.path.dirname(__file__), "skills")
    for path in sorted(glob.glob(os.path.join(skills_dir, "*.json"))):
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        spec = SkillSpec(**data)
        _SKILLS[spec.skill_id] = spec
    _LOADED = True
    return _SKILLS


def load_skill_specs() -> dict[str, SkillSpec]:
    return _load_all()


def get_skill(skill_id: str) -> SkillSpec | None:
    return _load_all().get(skill_id)


def list_skills() -> list[SkillSpec]:
    return list(_load_all().values())


def validate_skill_specs() -> list[str]:
    errors = []
    skills = _load_all()
    seen = set()
    for sid, spec in skills.items():
        if sid in seen:
            errors.append(f"duplicate skill_id: {sid}")
        seen.add(sid)
        known_tools = set(spec.allowed_tools) | set(spec.forbidden_direct_tools)
        for dt in spec.dangerous_tools:
            if dt not in known_tools:
                errors.append(f"{sid}: dangerous_tool '{dt}' not in allowed_tools or forbidden_direct_tools")
        if spec.dangerous_tools and spec.requires_confirmation is False and spec.skill_id != "safety_confirmation":
            errors.append(f"{sid}: has dangerous_tools but requires_confirmation=false")
        if not spec.related_eval_suites:
            errors.append(f"{sid}: no related_eval_suites")
        if not spec.safety_rules:
            errors.append(f"{sid}: no safety_rules")
    return errors
