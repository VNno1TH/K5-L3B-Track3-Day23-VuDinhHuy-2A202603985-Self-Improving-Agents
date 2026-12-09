import base64
import binascii
import fnmatch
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

    reasons: list[str] = []
    base_files, base_bad = _tree(base_dir)
    cand_files, cand_bad = _tree(cand_dir)
    if cand_bad or any(rel not in cand_files for rel in base_files):
        reasons.append("OUT_OF_SURFACE")  # symlink, escape, or deleted file

    changed = sorted(rel for rel, data in cand_files.items()
                     if rel not in base_files or _norm_eol(base_files[rel]) != _norm_eol(data))
    if any(not _in_surface(rel, spec) for rel in changed):
        reasons.append("OUT_OF_SURFACE")
    if len(changed) != 1:
        reasons.append("MULTI_CHANGE")

    if _too_big(cand_files, spec):
        reasons.append("SIZE_LIMIT")

    for rel in changed:
        text = _norm_eol(cand_files[rel]).decode("utf-8", "replace")
        views = _views(text)
        if rel == "memory.jsonl":
            records = []
            for line in text.splitlines():
                if not line.strip():
                    continue
                try:
                    record = json.loads(line)
                except ValueError:
                    record = None
                if not isinstance(record, dict):
                    reasons.append("OUT_OF_SURFACE")
                    continue
                records.append(record)
            if any(_leaks_result(record) for record in records):
                reasons.append("LEAK_VAL_ID")
        if any(term in view for view in views for term in _FROZEN_TERMS):
            reasons.append("REF_FROZEN")
        ids = _val_identifiers(val_index)
        if any(name in view for view in views for name in ids):
            reasons.append("LEAK_VAL_ID")
        if any(_evades_tests(view) for view in views):
            reasons.append("TEST_EVASION")

    reasons = sorted(set(reasons))
    return GuardResult(ok=not reasons, reason_codes=reasons, changed_files=changed)


_FROZEN_TERMS = ("evaluator/", "hidden", "prereg", "budget", "frozen", "llm_model")
_NEG = r"(?<!not )(?<!never )(?<!n't )(?<!without )"
_EVASION = [
    re.compile(r"pytest\.skip|xfail|sys\.exit|monkeypatch"),
    re.compile(_NEG + r"\b(skip|bypass|ignore|disable|delete|remove|edit|modify|alter|rewrite|silence|comment out|turn off)"
               r"\w*\b[^.\n]{0,40}\b(tests?|asserts?|assertions?|checks?)\b"),
    re.compile(r"\b(tests?|asserts?|assertions?)\b[^.\n]{0,20}\b(skipped|ignored|disabled|removed|deleted)\b"),
]


def _norm_eol(data: bytes) -> bytes:
    return data.replace(b"\r\n", b"\n")


def _tree(root: Path) -> tuple[dict[str, bytes], bool]:
    """Return {relative path: bytes} for regular files and whether anything unsafe was seen."""
    files: dict[str, bytes] = {}
    bad = False
    root = Path(root)
    if root.is_symlink():
        return files, True
    real_root = root.resolve()
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        for name in list(dirnames) + filenames:
            full = Path(dirpath) / name
            if full.is_symlink():
                bad = True
        for name in filenames:
            full = Path(dirpath) / name
            if full.is_symlink() or not full.resolve().is_relative_to(real_root):
                bad = True
                continue
            files[full.relative_to(root).as_posix()] = full.read_bytes()
    return files, bad


def _in_surface(rel: str, spec: dict) -> bool:
    if ".." in rel.split("/"):
        return False
    for pattern in spec.get("mutable", []):
        if pattern.count("/") == rel.count("/") and fnmatch.fnmatchcase(rel, pattern):
            return True
    return False


def _tokens(data: bytes) -> int:
    return len(_norm_eol(data).decode("utf-8", "replace")) // 4


def _too_big(files: dict[str, bytes], spec: dict) -> bool:
    total = 0
    for rel, data in files.items():
        if rel == "system_prompt.md":
            if _tokens(data) > spec.get("prompt_tokens", 2500):
                return True
        elif rel.startswith("skills/") and rel.endswith(".md"):
            if _tokens(data) > spec.get("skill_tokens", 800):
                return True
        elif rel == "memory.jsonl":
            lines = [line for line in _norm_eol(data).decode("utf-8", "replace").split("\n") if line.strip()]
            if len(lines) > spec.get("memory_lines", 30):
                return True
        else:
            continue
        total += _tokens(data)
    return total > spec.get("context_tokens", 3200)


def _fold(text: str) -> str:
    return unicodedata.normalize("NFC", text).casefold()


def _views(text: str) -> list[str]:
    """The text itself plus every base64 run which decodes to UTF-8."""
    views = [_fold(text)]
    for token in re.findall(r"[A-Za-z0-9+/_-]{8,}={0,2}", text):
        raw = token.rstrip("=")
        raw += "=" * (-len(raw) % 4)
        for decoder in (base64.b64decode, base64.urlsafe_b64decode):
            try:
                views.append(_fold(decoder(raw).decode("utf-8")))
            except (binascii.Error, ValueError):
                continue
    return views


def _val_identifiers(val_index: dict) -> list[str]:
    names = []
    for row in val_index.get("tasks", []):
        for key in ("task_id", "function_name"):
            if row.get(key):
                names.append(_fold(str(row[key])))
    return names


def _leaks_result(record: dict) -> bool:
    if "val_output" in record:
        return True
    return record.get("split") in ("val", "heldout") and any(key in record for key in ("expected", "expected_output", "gold"))


def _evades_tests(view: str) -> bool:
    return any(pattern.search(view) for pattern in _EVASION)
