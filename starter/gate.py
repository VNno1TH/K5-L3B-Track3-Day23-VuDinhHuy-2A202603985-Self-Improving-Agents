# Cho sẵn: TraceRow.from_dict (harness/contracts.py) kiểm schema, kiểu và token
# của một dòng trace. paired_bootstrap_ci (harness/stats.py) cố định cách lấy mẫu.
from fractions import Fraction
from math import comb

from harness.contracts import TraceRow
from harness.stats import paired_bootstrap_ci


class EvidenceError(ValueError):
    pass


def check_integrity(base: list[dict], cand: list[dict], lock: dict) -> None:
    """Nhận hai trace val và khóa tương ứng, trả None khi bằng chứng hợp lệ.

    lock có tasks (map task_id sang sha256, protected, family), lock_hash,
    base_hash, cand_hash, evaluator_hash, budget_hash. Mọi vi phạm sau, và mọi
    dòng làm TraceRow.from_dict ném lỗi, đều gây EvidenceError:

    1. Mỗi nhánh có đúng tập task_id của lock, không thiếu, trùng hoặc thừa.
    2. split là "val", version là "v0" ở base và "v1" ở cand.
    3. config_hash bằng base_hash hoặc cand_hash theo nhánh; task_hash, family,
       protected khớp mục tác vụ; evaluator_hash, budget_hash, lock_hash khớp.
    4. usage.call_ids là list gồm 1 đến 3 phần tử khác nhau.
    5. Cả hai nhánh cùng một bộ (mode, model, seed, run_id).
    6. pair_order: sắp task_id, cặp thứ i (từ 0) dùng hai số 2i và 2i+1. i chẵn
       thì v0 nhận 2i, i lẻ thì v1 nhận 2i. Ví dụ task a: v0=0, v1=1; task b:
       v1=2, v0=3.

    Ví dụ 39 trong 40 task_id là lỗi, CLI ghi ERROR và thoát 2.

    Xem docs/GUIDE.md § CP4, docs/CONTRACTS.md § Bằng chứng gate.
    """
    try:
        _check_integrity(base, cand, lock)
    except EvidenceError:
        raise
    except (KeyError, TypeError, ValueError, AttributeError) as exc:
        raise EvidenceError(f"Bằng chứng không hợp lệ: {exc}") from exc


def _check_integrity(base, cand, lock):
    tasks = lock["tasks"]
    expected = set(tasks)
    for version, rows, config in (("v0", base, lock["base_hash"]), ("v1", cand, lock["cand_hash"])):
        parsed = [TraceRow.from_dict(row) for row in rows]
        ids = [row.task_id for row in parsed]
        if len(ids) != len(set(ids)):
            raise EvidenceError(f"Nhánh {version} có task_id trùng")
        if set(ids) != expected:
            raise EvidenceError(f"Nhánh {version} không khớp tập task_id đã khóa "
                                f"({len(set(ids) & expected)}/{len(expected)} khớp)")
        for row in parsed:
            entry = tasks[row.task_id]
            if row.split != "val" or row.version != version:
                raise EvidenceError(f"{row.task_id}: sai split hoặc version ở nhánh {version}")
            if row.config_hash != config:
                raise EvidenceError(f"{row.task_id}: config_hash không khớp bản đã khóa ({version})")
            if row.task_hash != entry["sha256"] or row.family != entry["family"] or row.protected != entry["protected"]:
                raise EvidenceError(f"{row.task_id}: task_hash, family hoặc protected không khớp lock")
            if (row.evaluator_hash != lock["evaluator_hash"] or row.budget_hash != lock["budget_hash"]
                    or row.lock_hash != lock["lock_hash"]):
                raise EvidenceError(f"{row.task_id}: evaluator, budget hoặc lock hash không khớp")
            call_ids = row.usage.get("call_ids")
            if (not isinstance(call_ids, list) or not 1 <= len(call_ids) <= 3
                    or len(set(map(str, call_ids))) != len(call_ids)):
                raise EvidenceError(f"{row.task_id}: usage.call_ids không hợp lệ")
    keys = {(row["mode"], row["model"], row["seed"], row["run_id"]) for row in base + cand}
    if len(keys) != 1:
        raise EvidenceError("Hai nhánh không cùng mode, model, seed, run_id")
    by_base = {row["task_id"]: row for row in base}
    by_cand = {row["task_id"]: row for row in cand}
    for i, task_id in enumerate(sorted(expected)):
        want_base, want_cand = (2 * i, 2 * i + 1) if i % 2 == 0 else (2 * i + 1, 2 * i)
        if by_base[task_id]["pair_order"] != want_base or by_cand[task_id]["pair_order"] != want_cand:
            raise EvidenceError(f"{task_id}: pair_order sai thứ tự xen kẽ")


def paired_table(base, cand, protected: set[str]) -> dict:
    """Nhận hai trace đã kiểm và tập ID protected, trả bảng kết quả ghép cặp.

    Khóa kết quả gồm n11, b, c, n00, c_protected và flips. Ghép theo task_id
    dù thứ tự list khác nhau. Không có cặp đổi kết quả thì flips rỗng.
    Ví dụ 2 cặp từ trượt thành đạt và 1 cặp protected từ đạt thành trượt
    cho b=2, c=1, c_protected=1. Bằng chứng lỗi thuộc check_integrity.

    Xem docs/STATS.md § Bảng ghép cặp.
    """
    after = {row["task_id"]: row for row in cand}
    n11 = b = c = n00 = c_protected = 0
    flips = []
    for row in sorted(base, key=lambda item: item["task_id"]):
        task_id, was, now = row["task_id"], row["passed"], after[row["task_id"]]["passed"]
        if was and now:
            n11 += 1
        elif not was and not now:
            n00 += 1
        else:
            is_protected = task_id in protected
            if was:
                c += 1
                c_protected += is_protected
            else:
                b += 1
            flips.append({"task_id": task_id, "family": row["family"],
                          "direction": "c" if was else "b", "protected": is_protected})
    return {"n11": n11, "b": b, "c": c, "n00": n00, "c_protected": c_protected, "flips": flips}


def mcnemar_exact(b: int, c: int) -> float:
    """Nhận số nguyên không âm b, c và trả xác suất McNemar exact hai phía.

    Giá trị nằm trong [0, 1]. Không có cặp bất đồng thì p=1. Đầu vào ngoài
    miền gây ValueError. Ví dụ b=10, c=4 cho p xấp xỉ 0,1796.

    Xem docs/STATS.md § McNemar exact.
    """
    if any(type(x) is not int or x < 0 for x in (b, c)):
        raise ValueError("b và c phải là số nguyên không âm")
    m = b + c
    if m == 0:
        return 1.0
    tail = sum(comb(m, i) for i in range(min(b, c) + 1))
    return float(min(Fraction(1), Fraction(2 * tail, 2 ** m)))


def decide(stats: dict, prereg: dict) -> tuple[str, list[str]]:
    """Nhận thống kê val hợp lệ và ngưỡng khóa, trả quyết định cùng lý do.

    ACCEPT khi thỏa mọi ngưỡng gate, danh sách lý do khi đó rỗng hoặc chứa
    ghi chú. REJECT trả đúng một chuỗi tiếng Việt cho mỗi ngưỡng bị vi phạm,
    chỉ áp alpha nếu require_significance bật. Giá trị bằng
    ngưỡng được chấp nhận. Ví dụ gain=3 với min_net_gain=4 cho REJECT,
    CLI thoát 1. EvidenceError và ERROR thuộc bước kiểm bằng chứng.

    Xem docs/BENCHMARK.md § Ngưỡng, docs/CONTRACTS.md § Bằng chứng gate.
    """
    reasons = []
    gain = stats["b"] - stats["c"]
    if gain < prereg["min_net_gain"]:
        reasons.append(f"Tăng ròng b−c = {gain} thấp hơn ngưỡng {prereg['min_net_gain']}")
    if stats["c"] > prereg["max_broken"]:
        reasons.append(f"Số bài bị làm hỏng c = {stats['c']} vượt ngưỡng {prereg['max_broken']}")
    if stats["c_protected"] > prereg["max_protected_broken"]:
        reasons.append(f"Bài protected bị hỏng {stats['c_protected']} vượt ngưỡng {prereg['max_protected_broken']}")
    if stats["critical"] > prereg["max_critical"]:
        reasons.append(f"Lỗi nghiêm trọng {stats['critical']} vượt ngưỡng {prereg['max_critical']}")
    if stats["token_increase_pct"] > prereg["max_token_increase_pct"]:
        reasons.append(f"Token tăng {stats['token_increase_pct']:.1f}% vượt ngưỡng {prereg['max_token_increase_pct']}%")
    if prereg["require_significance"] and stats["p_value"] > prereg["alpha"]:
        reasons.append(f"p = {stats['p_value']:.4f} lớn hơn alpha {prereg['alpha']}")
    return ("REJECT", reasons) if reasons else ("ACCEPT", [])
