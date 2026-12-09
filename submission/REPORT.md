# Báo cáo quyết định

## Điều kiện đo

| Mục | Ghi nhận |
|---|---|
| Mode và model thực dùng | mock (0 USD, 0 lệnh gọi mạng); model ghi trong trace là qwen/qwen3-coder-30b-a3b-instruct |
| Lý do chọn ngưỡng trước val | Giữ ngưỡng mẫu: min_net_gain=4 (b−c ≥ 4 trên 40 cặp = +10 pp, đủ rõ so với nhiễu của mẫu nhỏ), max_broken=2 (chặn việc tăng ròng che đi các bài bị hỏng), max_token_increase_pct=20 (không nhồi context để tăng điểm), significance tắt, alpha=0,10 chỉ để báo p. Chốt trước khi có ứng viên và trước khi thấy val. |
| Có dùng ứng viên mẫu hoặc sửa tay không | Không. Ứng viên v1 tự tạo bằng proposer (`used_example: false`, `edited_by_human: false`). |

## Bảng từ bằng chứng

Chạy `python run.py report-tables` để sinh bảng sau. Không sửa tay.

<!-- tables:auto -->
| Chỉ số | Kết quả |
|---|---|
| Ứng viên | v1 |
| Tệp thay đổi | system_prompt.md |
| SHA-256 cấu hình v0 | 964ede15b100d6215f1234a16d2165c93deacaf6119de153417ed8f2e63e973c |
| SHA-256 cấu hình ứng viên | 403a20a1083ad2a22ea1130861198b140e79c1b2ee724bbcb5fdee838dfb6bcf |
| Cụm dev | chunk:edge_empty (3), dedupe:edge_order (3), moving_average:edge_window (3) |
| Dự đoán Δpass | 10 pp |
| Dự đoán Δtoken | 8 % |
| Cùng đạt / cải thiện b / hồi quy c / cùng trượt | 17 / 7 / 3 / 13 |
| Hồi quy protected | 1 |
| Δpass | 10,00 pp |
| McNemar exact p | 0,3438 |
| Khoảng tin cậy 90 % | -2,50 đến 22,50 pp |
| Δtoken | 6,77 % |
| Quyết định | REJECT |
| Rollback | v0, smoke 3/3 |
<!-- /tables:auto -->

## Lập luận

| Mục | Phân tích |
|---|---|
| Mỗi câu thêm vào dựa trên bằng chứng dev nào (task_id, bạn thấy gì) | Câu 1 "keep the final partial batch": issue của dev-chunk-50ce085b3a, dev-chunk-5a0b7d48d0, dev-chunk-f227677edf đều ghi "keep the final partial batch"; source dev-chunk-50ce085b3a dùng `range(0, len(items)-size+1, size)` nên bỏ batch cuối. Câu 2 "Reject empty input and nonpositive size before slicing": cùng ba issue đều ghi "Reject empty input and nonpositive size", còn source không kiểm tra gì. Cả ba bài qua test công khai nhưng trượt ca edge_empty của evaluator. |
| Quyết định là gì, mỗi lý do ứng với ngưỡng nào | **REJECT** (mã thoát 1). (1) c = 3 > max_broken = 2. (2) c_protected = 1 > max_protected_broken = 0 (val-normalize-name-3840694b19). Các ngưỡng còn lại đạt: b − c = 4 ≥ min_net_gain = 4 (đúng bằng ngưỡng), Δtoken = +6,77 % ≤ 20 %, critical = 0. Significance tắt nên p = 0,344 chỉ để báo. |
| Δpass và Δtoken: dự đoán so với đo thật | Δpass dự đoán +10 pp, đo +10 pp (20/40 → 24/40), trùng số nhưng CI 90 % là [−2,5; +22,5] pp nên chưa chắc chắn. Δtoken dự đoán +8 %, đo +6,77 % (466,6 → 498,1 token mỗi tác vụ). Dự đoán tổng khá sát, nhưng nó không dự đoán được 3 bài bị hỏng. |
| Bài nào đổi đạt/trượt, thuộc nhóm lỗi nào. Nêu ít nhất một bài bị làm hỏng (c), nếu không có ghi c = 0 | b = 7: nhóm chunk 0/5 → 5/5 (đúng nhóm mục tiêu, gồm val-chunk-89d0ae5397 là protected), merge_config +1 (val-merge-config-ab1d9cd77f), round_money +1 (val-round-money-a9c0827bec). c = 3: val-normalize-name-3840694b19 (protected), val-paginate-5fb5a41903, val-round-money-8efec29567. Các bài hỏng đều nằm ngoài nhóm chunk. Giả thuyết (chưa kiểm chứng): câu "reject empty input" quá chung nên làm agent từ chối đầu vào rỗng ở các hàm mà ca rỗng lại hợp lệ (như chuẩn hóa tên và phân trang). |
| Val còn hạn chế gì (ít mẫu, thiên lệch khi chọn ứng viên) | Chỉ 40 cặp, mỗi nhóm khoảng 5 bài, nên 1 bài đổi là 2,5 pp. CI vượt qua 0 và p = 0,344. Tác vụ tự sinh và mô hình mock phản ứng theo từ khóa, nên mức tăng chỉ đúng cho lượt đo này. Tôi chỉ thử một ứng viên và không chỉnh sau khi thấy val, nên ít thiên lệch chọn lọc, nhưng val đã được dùng để ra quyết định nên không còn độc lập. |
| Held-out so với val, chưa có thì ghi CHƯA ĐO | CHƯA ĐO |
| Bước tiếp theo và cách kiểm chứng | Giữ ACTIVE = v0. Viết lại một ứng viên mới (vòng sau, từ cụm dev khác hoặc câu hẹp hơn) giới hạn câu về chunk, ví dụ chỉ áp cho hàm chia batch, rồi kiểm lại trên val mới hoặc held-out. Cần c_protected = 0 và c ≤ 2. Vì val hiện tại đã dùng để quyết định, cần một tập kiểm riêng chưa nhìn thấy để xác nhận. |
