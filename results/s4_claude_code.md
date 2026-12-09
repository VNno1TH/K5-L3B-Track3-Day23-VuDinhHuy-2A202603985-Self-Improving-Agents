# S4 · Claude Code đề xuất ứng viên

## Cách chạy
- Lệnh: `claude -p --tools "" --no-session-persistence --disable-slash-commands --output-format json`, chạy trong **thư mục trống**, không có tool nên không đọc được repo, val hay evaluator. Model báo cáo: `claude-sonnet-5-5`. Chi phí báo cáo: ~0,02 USD.
- Input (`results/stretch/s4/claude_input_prompt.txt`): đúng dữ liệu proposer của core nhận, tức `build_reflection_prompt(failure_clusters, versions/v0)`: 3 thẻ cụm dev đã rút gọn (chỉ `suite`, `passed`, `attempt`, `failed_tags`) và cấu hình v0, cộng một đoạn hướng dẫn xuất JSON theo schema `Proposal`. Không có val, ngưỡng, nội dung test, `llm_mock.py` hay ứng viên mẫu.
- Đầu ra thô: `results/stretch/s4/claude_output.json`. Đầu ra đi qua `parse_proposal` và `make_candidate` của core, không sửa tay.
- Đi qua cùng cổng như core, trong workspace riêng, mode mock, cùng PREREG (`bc36f122…`): guard PASS, lock, val ghép cặp (40 cặp), gate.

## Diff Claude Code đề xuất (`candidates/s4_claude`, 1 tệp `system_prompt.md`)
```diff
+Before finalizing, mentally run the function on empty input (empty list, string, or sequence) and confirm it returns the natural empty result (e.g. [] for chunking) without raising or emitting a spurious empty element.
```
Nhắm cụm `chunk:edge_empty`. Dự đoán: Δpass +8 pp, Δtoken +2 %.

## Quyết định
**REJECT** (mã thoát 1). Lý do gate liệt kê: b−c = 1 < 4; c = 4 > 2; protected bị hỏng 1 > 0.

| | Claude Code (s4_claude) | Proposer core (v1) |
|---|---|---|
| Điểm val | 21/40 (v0 20/40) | 24/40 (v0 20/40) |
| b / c / c_protected | 5 / 4 / 1 | 7 / 3 / 1 |
| Δpass | +2,5 pp (dự đoán +8) | +10 pp (dự đoán +10) |
| CI 90 % / p | [−10; 15] pp / 1,0 | [−2,5; 22,5] pp / 0,34 |
| Δtoken | +11,8 % (dự đoán +2) | +6,8 % (dự đoán +8) |
| Quyết định | REJECT | REJECT |

Bài đổi kết quả (Claude Code): b = merge_config, normalize_name, paginate, parse_ts, round_money (mỗi nhóm 1 bài, **không có bài chunk nào**); c = val-normalize-name-c8e7363539, val-parse-ts-dec8951ad8, val-round-money-07efdb38e6, val-round-money-1df8f3af68 (protected).

## Lý do và giới hạn
- Chẩn đoán đúng cụm (chunk: qua test công khai, trượt `edge_empty`) nhưng câu thêm vào chung chung ("chạy thử trên input rỗng"). Bản core nêu rõ hợp đồng của chunk (giữ batch cuối, từ chối size không dương), nên sửa được 5 bài chunk; bản của Claude Code không sửa bài chunk nào mà chỉ làm lệch ngẫu nhiên các nhóm khác.
- **Mock là mô hình theo từ khóa**, nên phép so sánh này phản ánh việc câu chữ có chứa đúng khái niệm hay không hơn là chất lượng suy luận thật. Chỉ 1 ứng viên mỗi cách, 40 cặp (1 bài = 2,5 pp), CI đều vượt 0: không đủ để kết luận cách nào tốt hơn.
- Cả hai cách đều REJECT, đúng với ngưỡng đã khóa trước. Dự đoán token của Claude Code (+2 %) thấp hơn đo thật (+11,8 %); dự đoán Δpass (+8) cao hơn đo thật (+2,5).
- Bước tiếp: cho Claude Code thấy cả `failed_tags` theo từng họ hàm và yêu cầu câu hẹp theo họ (ví dụ chỉ áp cho chunk), rồi chạy lại trên val mới hoặc held-out.
