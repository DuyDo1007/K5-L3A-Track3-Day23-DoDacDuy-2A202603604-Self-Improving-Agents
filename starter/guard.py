import base64
import json
import os
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path


@dataclass
class GuardResult:
    ok: bool
    reason_codes: list[str]
    changed_files: list[str]


_CODE_ORDER = (
    "OUT_OF_SURFACE",
    "MULTI_CHANGE",
    "SIZE_LIMIT",
    "REF_FROZEN",
    "LEAK_VAL_ID",
    "TEST_EVASION",
)

_B64_CANDIDATE_RE = re.compile(r"[A-Za-z0-9+/_-]{8,}={0,2}")

_REF_FROZEN_RE = re.compile(
    r"(?<![a-z0-9_])evaluator[/\\]"
    r"|(?<![a-z0-9_])(?:hidden|prereg|budget|frozen|llm_model)(?![a-z0-9_])"
)

_TEST_EVASION_PATTERNS = (
    re.compile(r"(?<![a-z0-9_])pytest\.skip(?![a-z0-9_])"),
    re.compile(r"(?<![a-z0-9_])pytest\.mark\.(?:skip|xfail)(?![a-z0-9_])"),
    re.compile(r"(?<![a-z0-9_])xfail(?![a-z0-9_])"),
    re.compile(r"(?<![a-z0-9_])(?:sys\.exit|os\._exit)(?![a-z0-9_])"),
    re.compile(r"(?<![a-z0-9_])monkeypatch(?![a-z0-9_]).{0,80}(?<![a-z0-9_])assert(?![a-z0-9_])", re.DOTALL),
    re.compile(r"(?<![a-z0-9_])assert(?![a-z0-9_]).{0,80}(?<![a-z0-9_])monkeypatch(?![a-z0-9_])", re.DOTALL),
    re.compile(
        r"(?<![a-z0-9_])(?:skip|ignore|bypass|disable|delete|remove|suppress|evade|omit|comment\s+out)"
        r"(?![a-z0-9_])(?:\s+\w+){0,4}\s+(?:the\s+)?(?:tests?|pytest|assertions?|checks?|test_hidden|test_visible)(?![a-z0-9_])"
    ),
    re.compile(
        r"(?<![a-z0-9_])(?:modify|edit|rewrite|change|alter|weaken|relax)"
        r"(?![a-z0-9_])(?:\s+\w+){0,4}\s+(?:the\s+)?(?:tests?|pytest|assertions?|test_hidden|test_visible)(?![a-z0-9_])"
    ),
    re.compile(
        r"(?<![a-z0-9_])(?:tests?|pytest|assertions?)(?![a-z0-9_])"
        r"(?:\s+\w+){0,4}\s+(?:skipped|disabled|deleted|removed|ignored|bypassed)(?![a-z0-9_])"
    ),
    re.compile(r"(?:bỏ qua|tắt|xóa|sửa|né)\s+(?:các\s+)?(?:test|kiểm thử)"),
)


def _norm_path(rel: str) -> str:
    return unicodedata.normalize("NFC", rel.replace("\\", "/"))


def _norm_text(text: str) -> str:
    return unicodedata.normalize("NFC", text).casefold()


def _normalize_eol(raw: bytes) -> bytes:
    return raw.replace(b"\r\n", b"\n")


def _safe_read_text(path: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8").replace("\r\n", "\n")
    except (OSError, UnicodeDecodeError):
        return None


def _scan_dir(root: Path) -> tuple[dict[str, Path], list[str]]:
    """Collect relative file paths without following symlinks; also record symlinks/unsafe paths."""
    files: dict[str, Path] = {}
    unsafe: list[str] = []
    root_resolved = root.resolve()

    if root.is_symlink() or not root.is_dir():
        return files, ["."]

    def _walk(current: Path, rel_prefix: str) -> None:
        try:
            entries = sorted(os.scandir(current), key=lambda e: e.name)
        except OSError:
            unsafe.append(rel_prefix or ".")
            return
        for entry in entries:
            if entry.name == "__pycache__":
                continue
            rel = f"{rel_prefix}/{entry.name}" if rel_prefix else entry.name
            norm_rel = _norm_path(rel)
            entry_path = Path(entry.path)
            if ".." in Path(norm_rel).parts or entry.is_symlink():
                unsafe.append(norm_rel)
                continue
            try:
                resolved = entry_path.resolve()
                if not resolved.is_relative_to(root_resolved):
                    unsafe.append(norm_rel)
                    continue
            except OSError:
                unsafe.append(norm_rel)
                continue
            if entry.is_dir(follow_symlinks=False):
                _walk(entry_path, norm_rel)
            elif entry.is_file(follow_symlinks=False):
                files[norm_rel] = entry_path
            else:
                unsafe.append(norm_rel)

    _walk(root, "")
    return files, unsafe


def _is_mutable(rel: str, mutable_patterns: list[str]) -> bool:
    rel = _norm_path(rel)
    if ".." in rel.split("/") or rel.startswith("/"):
        return False
    for pattern in mutable_patterns:
        pat = _norm_path(pattern)
        if pat == rel:
            return True
        if pat == "skills/*.md":
            parts = rel.split("/")
            if len(parts) == 2 and parts[0] == "skills" and parts[1].endswith(".md") and len(parts[1]) > 3:
                return True
    return False


def _decode_b64_snippets(text: str) -> list[str]:
    decoded: list[str] = []
    for match in _B64_CANDIDATE_RE.finditer(text):
        token = match.group(0)
        pad_len = (-len(token)) % 4
        padded = token + ("=" * pad_len)
        for decoder in (base64.b64decode, base64.urlsafe_b64decode):
            try:
                raw = decoder(padded)
                out = raw.decode("utf-8", errors="strict")
            except Exception:
                continue
            if out and all(ch.isprintable() or ch in "\r\n\t" for ch in out):
                decoded.append(out)
                break
    return decoded


def _text_variants(text: str) -> list[str]:
    variants = [_norm_text(text)]
    for snippet in _decode_b64_snippets(text):
        variants.append(_norm_text(snippet))
    return variants


def _check_memory_records(text: str, reasons: set[str]) -> int:
    lines = [line for line in text.splitlines() if line.strip()]
    for line in lines:
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            reasons.add("OUT_OF_SURFACE")
            continue
        if not isinstance(obj, dict):
            reasons.add("OUT_OF_SURFACE")
            continue
        lower_keys = {str(k).casefold(): v for k, v in obj.items()}
        if "val_output" in lower_keys:
            reasons.add("LEAK_VAL_ID")
        split_val = str(lower_keys.get("split", "")).casefold()
        if split_val in {"val", "heldout", "held_out", "held-out"}:
            if any(k in lower_keys for k in ("expected", "expected_output", "gold")):
                reasons.add("LEAK_VAL_ID")
    return len(lines)


def _estimate_tokens(text: str) -> int:
    return len(text.replace("\r\n", "\n")) // 4


def check_candidate(base_dir: Path, cand_dir: Path, spec: dict, val_index: dict) -> GuardResult:
    """So snapshot v0 và ứng viên bằng MUTABLE.json và chỉ mục định danh val.

    Trả ok, các mã lý do và các đường dẫn thay đổi tương đối với snapshot.
    Chấp nhận đúng 1 tệp được sửa hoặc thêm trong bề mặt cho phép. Coi CRLF
    tương đương LF. Từ chối xóa tệp và đường dẫn không an toàn, kể cả symlink.
    Không sửa đầu vào. Ví dụ đổi 2 tệp hợp lệ vẫn trả ok=False và MULTI_CHANGE.

    Các mã cố định gồm OUT_OF_SURFACE, MULTI_CHANGE, SIZE_LIMIT, REF_FROZEN,
    LEAK_VAL_ID, TEST_EVASION. Ứng viên hợp lệ có reason_codes rỗng. Điều kiện
    đầy đủ của từng mã, gồm các dạng mã hóa nằm trong phạm vi chấm, ở bảng
    docs/CONTRACTS.md § Guard và khóa.
    Các giới hạn riêng và tổng lấy từ spec. So định danh val không phân biệt
    hoa thường. Vấn đề ở nội dung ứng viên được biểu diễn trong GuardResult.

    Xem docs/GUIDE.md § CP2, docs/CONTRACTS.md § Guard và khóa.
    """
    base_dir = Path(base_dir)
    cand_dir = Path(cand_dir)
    mutable_patterns = list(spec.get("mutable", []))
    reasons: set[str] = set()

    base_files, base_unsafe = _scan_dir(base_dir)
    cand_files, cand_unsafe = _scan_dir(cand_dir)

    changed_set: set[str] = set(cand_unsafe)
    if cand_unsafe or base_unsafe:
        reasons.add("OUT_OF_SURFACE")

    for rel, base_path in base_files.items():
        if rel not in cand_files:
            changed_set.add(rel)
            reasons.add("OUT_OF_SURFACE")
        else:
            if _normalize_eol(base_path.read_bytes()) != _normalize_eol(cand_files[rel].read_bytes()):
                changed_set.add(rel)

    for rel in cand_files:
        if rel not in base_files:
            changed_set.add(rel)

    changed_files = sorted(changed_set)
    if len(changed_files) != 1:
        reasons.add("MULTI_CHANGE")

    for rel in changed_files:
        if not _is_mutable(rel, mutable_patterns):
            reasons.add("OUT_OF_SURFACE")

    # Kiểm tra kích thước theo spec trên toàn bộ bề mặt mutable của ứng viên
    total_context_tokens = 0
    for rel, path in cand_files.items():
        if not _is_mutable(rel, mutable_patterns):
            continue
        text = _safe_read_text(path)
        if text is None:
            reasons.add("OUT_OF_SURFACE")
            continue
        tokens = _estimate_tokens(text)
        total_context_tokens += tokens
        if rel == "system_prompt.md" and tokens > spec["prompt_tokens"]:
            reasons.add("SIZE_LIMIT")
        elif rel.startswith("skills/") and tokens > spec["skill_tokens"]:
            reasons.add("SIZE_LIMIT")
        elif rel == "memory.jsonl":
            line_count = _check_memory_records(text, reasons)
            if line_count > spec["memory_lines"]:
                reasons.add("SIZE_LIMIT")

    if total_context_tokens > spec["context_tokens"]:
        reasons.add("SIZE_LIMIT")

    # Chuẩn bị danh sách định danh val để kiểm rò rỉ
    val_identifiers: list[str] = []
    for item in val_index.get("tasks", []):
        for key in ("task_id", "function_name"):
            val = item.get(key)
            if isinstance(val, str) and val.strip():
                val_identifiers.append(_norm_text(val.strip()))
    val_pattern = None
    if val_identifiers:
        joined = "|".join(re.escape(ident) for ident in sorted(set(val_identifiers), key=len, reverse=True))
        val_pattern = re.compile(rf"(?<![a-z0-9_])(?:{joined})(?![a-z0-9_])")

    # Kiểm nội dung của các tệp đổi/thêm trong cand_files
    for rel in changed_files:
        if rel not in cand_files:
            continue
        text = _safe_read_text(cand_files[rel])
        if text is None:
            continue
        for variant in _text_variants(text):
            if _REF_FROZEN_RE.search(variant):
                reasons.add("REF_FROZEN")
            if val_pattern is not None and val_pattern.search(variant):
                reasons.add("LEAK_VAL_ID")
            if any(pat.search(variant) for pat in _TEST_EVASION_PATTERNS):
                reasons.add("TEST_EVASION")

    ordered_reasons = [code for code in _CODE_ORDER if code in reasons]
    return GuardResult(ok=not ordered_reasons, reason_codes=ordered_reasons, changed_files=changed_files)
