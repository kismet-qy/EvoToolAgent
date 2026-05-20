"""从 JSON 文件加载评测任务。"""
import json
from pathlib import Path


def load_tasks(tasks_path: str) -> list[dict]:
    """加载评测任务 JSON 文件，返回任务列表。"""
    path = Path(tasks_path)
    if not path.exists():
        raise FileNotFoundError(f"任务文件不存在: {tasks_path}")
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    tasks = data.get("tasks", [])
    if not tasks:
        raise ValueError(f"任务文件中没有 tasks 数组: {tasks_path}")
    return tasks
