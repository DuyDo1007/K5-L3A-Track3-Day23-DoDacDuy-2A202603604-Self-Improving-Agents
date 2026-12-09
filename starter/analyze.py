import json
from dataclasses import dataclass
from pathlib import Path


class SplitError(ValueError):
    pass


@dataclass
class Cluster:
    key: str
    task_ids: list[str]
    evidence: list[dict]
    hypothesis: str = ""
    split: str = "dev"


def load_dev_trace(path: str) -> list[dict]:
    """Đọc tệp UTF-8 JSONL tại path, trả danh sách object theo thứ tự tệp.

    Bỏ dòng trắng, tệp rỗng cho danh sách rỗng. Một dòng thiếu split hoặc
    có split khác dev làm hỏng cả lượt đọc và gây SplitError. Tệp thiếu gây
    OSError, JSON lỗi gây ValueError. Ví dụ 2 dòng dev và 1 dòng trắng cho 2 row.

    Xem docs/GUIDE.md § CP1, docs/CONTRACTS.md § Tác vụ và trace.
    """
    text = Path(path).read_text(encoding="utf-8")
    rows: list[dict] = []
    for line in text.splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        if not isinstance(row, dict):
            raise ValueError("Mỗi dòng trace phải là JSON object")
        if row.get("split") != "dev":
            raise SplitError("Chỉ chấp nhận trace thuộc split dev")
        rows.append(row)
    return rows


def _first_failed_tag(row: dict) -> str | None:
    tags = row.get("failed_tags") or []
    if isinstance(tags, list) and tags and isinstance(tags[0], str) and tags[0]:
        return tags[0]
    for event in row.get("events") or []:
        if isinstance(event, dict) and event.get("type") == "test_result":
            ev_tags = event.get("failed_tags") or []
            if isinstance(ev_tags, list) and ev_tags and isinstance(ev_tags[0], str) and ev_tags[0]:
                return ev_tags[0]
    return None


def cluster_failures(rows: list[dict], min_size: int = 3) -> list[Cluster]:
    """Nhận trace dev và kích thước cụm tối thiểu, trả các Cluster tất định.

    Cụm dùng khóa family:tag đầu tiên, chỉ gồm tác vụ trượt, tính task_id
    duy nhất. Evidence lưu tối thiểu 2 event test_result thật dưới dạng
    {task_id, split, event}. hypothesis ban đầu rỗng. Loại cụm nhỏ hoặc
    thiếu evidence. Từ chối split khác dev bằng SplitError và min_size < 1
    bằng ValueError. Ví dụ 3 tác vụ cùng họ và tag đủ evidence tạo 1 cụm
    với min_size=3, còn 2 tác vụ tạo 0 cụm.

    Xem docs/GUIDE.md § CP1, docs/CONTRACTS.md § Hàm học viên.
    """
    if type(min_size) is not int or min_size < 1:
        raise ValueError("min_size phải là số nguyên >= 1")

    for row in rows:
        if not isinstance(row, dict) or row.get("split") != "dev":
            raise SplitError("Chỉ chấp nhận các dòng trace thuộc split dev")

    grouped: dict[str, dict[str, dict]] = {}
    for row in rows:
        if row.get("passed") is True:
            continue
        task_id = row.get("task_id")
        family = row.get("family")
        tag = _first_failed_tag(row)
        if not isinstance(task_id, str) or not task_id or not isinstance(family, str) or not family or not tag:
            continue
        key = f"{family}:{tag}"
        bucket = grouped.setdefault(key, {})
        bucket.setdefault(task_id, row)

    clusters: list[Cluster] = []
    for key in sorted(grouped):
        tasks_map = grouped[key]
        task_ids = sorted(tasks_map)
        if len(task_ids) < min_size:
            continue
        evidence: list[dict] = []
        for task_id in task_ids:
            row = tasks_map[task_id]
            for event in row.get("events") or []:
                if isinstance(event, dict) and event.get("type") == "test_result":
                    evidence.append({"task_id": task_id, "split": "dev", "event": event})
        if len(evidence) < 2:
            continue
        clusters.append(Cluster(key=key, task_ids=task_ids, evidence=evidence, hypothesis="", split="dev"))

    clusters.sort(key=lambda item: (-len(item.task_ids), item.key))
    return clusters
