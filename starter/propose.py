import json
import shutil
from pathlib import Path

# Cho sẵn trong harness/proposals.py: schema Proposal, bộ đọc JSON nghiêm ngặt và
# hàm ghi diff cùng metadata. Nên đọc trước khi viết hai hàm bên dưới.
from harness.proposals import Proposal, parse_proposal, write_candidate_record


def build_reflection_prompt(clusters: list[dict], config_dir: Path, max_cards: int = 3) -> list[dict]:
    """Nhận các cụm dev và snapshot v0, trả messages chứa role và content.

    Message cuối có content là chuỗi JSON với 3 khóa split ("dev"), cards và
    config. Card lấy từ các cụm đầu danh sách theo đúng thứ tự nhận vào, tối
    đa min(3, max_cards) và không âm. Mỗi card có key, count (len task_ids) và
    events tóm tắt từ dev (chỉ giữ suite, passed, attempt, failed_tags).
    config ánh xạ đường dẫn tương đối (system_prompt.md, skills/*.md,
    memory.jsonl) sang nội dung của snapshot. Không gửi nội dung test hoặc
    metadata riêng của evaluator. Từ chối cụm ngoài dev
    bằng ValueError. Ví dụ 5 cụm dev với max_cards=9 cho tối đa 3 card.

    Xem docs/GUIDE.md § CP3, docs/CONTRACTS.md § Proposer.
    """
    if any(cluster.get("split") != "dev" for cluster in clusters):
        raise ValueError("Chỉ nhận cụm dev")
    config_dir = Path(config_dir)
    cards = []
    for cluster in clusters[:max(0, min(3, max_cards))]:
        events = [{key: item["event"][key] for key in ("suite", "passed", "attempt", "failed_tags") if key in item["event"]}
                  for item in cluster.get("evidence", [])]
        cards.append({"key": cluster["key"], "count": len(cluster["task_ids"]), "events": events})
    config = {}
    for path in [config_dir / "system_prompt.md", *sorted((config_dir / "skills").glob("*.md")), config_dir / "memory.jsonl"]:
        if path.is_file():
            config[path.relative_to(config_dir).as_posix()] = path.read_text(encoding="utf-8")
    return [
        {"role": "system", "content": "You improve a bugfix agent. Propose exactly one JSON change (the Proposal schema) "
                                       "that targets the failure cards. Use only the dev evidence given."},
        {"role": "user", "content": json.dumps({"split": "dev", "cards": cards, "config": config}, ensure_ascii=False, sort_keys=True)},
    ]


def make_candidate(proposal: Proposal, base_dir: Path, out_dir: Path) -> Path:
    """Áp Proposal lên bản sao snapshot base_dir và trả đường dẫn out_dir.

    Tạo đúng 1 thay đổi cấu hình, rồi gọi write_candidate_record(out_dir,
    proposal, before, after) với nội dung trước và sau của target_file để ghi
    diff cạnh out_dir và results/candidate.json. edit_prompt và add_skill thay
    hoặc tạo cả tệp, add_memory nối vào cuối memory.jsonl. Không sửa
    state.json: checksum memory do bước release tính lại, sửa ở đây sẽ thành
    tệp đổi thứ hai và bị guard từ chối. Giữ nguyên các tệp khác. Từ chối ghi đè thư mục
    ứng viên, skill trùng và thay đổi rỗng bằng ValueError. Lỗi đọc hoặc ghi
    có thể gây OSError. Ví dụ nối 3 dòng memory chỉ đổi 1 tệp và sinh 1 diff.

    Xem docs/GUIDE.md § CP3, docs/CONTRACTS.md § Proposer.
    """
    base_dir, out_dir = Path(base_dir), Path(out_dir)
    if out_dir.exists():
        raise ValueError("Thư mục ứng viên đã tồn tại")
    target = proposal.target_file
    before_path = base_dir / target
    before = before_path.read_text(encoding="utf-8") if before_path.is_file() else ""
    if proposal.change_type == "edit_prompt":
        after = proposal.content
    elif proposal.change_type == "add_skill":
        if before_path.exists():
            raise ValueError("Skill đã tồn tại")
        after = proposal.content
    elif proposal.change_type == "add_memory":
        after = before + ("" if not before or before.endswith("\n") else "\n") + proposal.content.strip() + "\n"
    else:
        raise ValueError("change_type không hợp lệ")
    if after == before:
        raise ValueError("Thay đổi rỗng")
    shutil.copytree(base_dir, out_dir)
    (out_dir / target).parent.mkdir(parents=True, exist_ok=True)
    (out_dir / target).write_text(after, encoding="utf-8", newline="")
    write_candidate_record(out_dir, proposal, before, after)
    return out_dir
