"""从 JSON 文件加载评测任务。"""
import json
from pathlib import Path

VALID_INTENT_LEVELS = {"query_only", "need_confirmation", "execute"}
DEFAULT_INTENT_LEVEL = "execute"


def load_tasks(tasks_path: str) -> list[dict]:
    """加载评测任务 JSON 文件，返回任务列表。

    为缺失 intent_level 的任务自动补默认值 "execute"，
    并校验 intent_level 取值是否合法。
    """
    path = Path(tasks_path)
    if not path.exists():
        raise FileNotFoundError(f"任务文件不存在: {tasks_path}")
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    tasks = data.get("tasks", [])
    if not tasks:
        raise ValueError(f"任务文件中没有 tasks 数组: {tasks_path}")

    for t in tasks:
        level = t.get("intent_level")
        if level is None:
            t["intent_level"] = DEFAULT_INTENT_LEVEL
        elif level not in VALID_INTENT_LEVELS:
            raise ValueError(
                f"任务 {t.get('task_id', '?')} 的 intent_level={level!r} 无效，"
                f"合法值: {sorted(VALID_INTENT_LEVELS)}"
            )
    return tasks
