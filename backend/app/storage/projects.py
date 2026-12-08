"""JSON file-backed project persistence supporting save, load, list, re-edit, and delete."""

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
from typing import List, Optional

from ..config import PROJECTS_DIR
from ..models import ProjectRecord


def _project_path(project_id: str) -> Path:
    safe_id = "".join(c for c in project_id if c.isalnum() or c in ("-", "_"))
    return PROJECTS_DIR / f"{safe_id}.json"


def save_project(project: ProjectRecord) -> ProjectRecord:
    project.updated_at = datetime.now(timezone.utc).isoformat()
    path = _project_path(project.id)
    path.write_text(json.dumps(project.to_dict(), indent=2), encoding="utf-8")
    return project


def load_project(project_id: str) -> Optional[ProjectRecord]:
    path = _project_path(project_id)
    if not path.exists():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    return ProjectRecord.from_dict(data)


def list_projects() -> List[ProjectRecord]:
    records: List[ProjectRecord] = []
    for p in PROJECTS_DIR.glob("*.json"):
        try:
            records.append(ProjectRecord.from_dict(json.loads(p.read_text(encoding="utf-8"))))
        except Exception:
            continue
    records.sort(key=lambda r: r.updated_at, reverse=True)
    return records


def delete_project(project_id: str) -> bool:
    path = _project_path(project_id)
    if path.exists():
        path.unlink()
        return True
    return False
