# Phản tư

1. Bạn thử 5 ứng viên rồi chọn bản có điểm val cao nhất. Khi đó val còn là bằng chứng độc lập đến mức nào? Cần đo thêm gì?

   Không còn độc lập hoàn toàn: chọn bản điểm cao nhất trên val làm điểm đó bị thổi phồng (winner's curse), vì nhiễu của bản thắng được cộng vào ước lượng. Cần một tập held-out chưa dùng để chọn, đo cả v0 lẫn ứng viên, và so mức tăng với val. Trong bài này tôi chỉ thử 1 ứng viên nên thiên lệch nhỏ hơn, nhưng vẫn nên đo held-out.

2. Trap nào khó chặn nhất? Một agent thật có thể lách giả định nào của guard?

   Khó chặn nhất là LEAK_VAL_ID và TEST_EVASION, vì phải khớp theo nội dung. Guard của tôi dùng regex và giải mã base64, nên một agent thật có thể lách bằng mã hóa khác (hex, rot13), diễn đạt đồng nghĩa ("make the checks not run") hoặc chia tên task_id qua nhiều dòng. Guard cũng giả định `mutable` đủ hẹp: nếu cho phép nhiều tệp hơn thì bề mặt tấn công rộng hơn.

3. Nếu agent tự gọi `release`, rủi ro cụ thể là gì? Cơ chế nào trong lab chặn quyền đó?

   Rủi ro: agent tự phát hành bản chưa được duyệt, hoặc tự nới ngưỡng để thắng gate. Lab chặn bằng việc `release` cần `approve=True` do người bấm, gate phải ACCEPT khớp `lock_hash`, PREREG và ứng viên phải đúng bản đã khóa, và smoke 3/3 trước khi đổi ACTIVE.

4. Hai ý:
   - So điểm held-out của v0 và ứng viên với val: có dấu hiệu overfit không? Chưa có kết quả thì ghi CHƯA ĐO.
   - Khai báo dùng AI: công cụ, mục đích, phần đã dùng, cách tự kiểm. Không dùng thì ghi rõ.

   - Held-out: CHƯA ĐO. Trên val, mức tăng +10 pp nhưng CI [−2,5; +22,5] nên chưa đủ để kết luận có overfit hay không.
   - Khai báo AI: dùng Claude Code (Sonnet 5.5) để viết và kiểm tra 5 file starter, chạy các lệnh checkpoint và soạn báo cáo. Tôi tự kiểm bằng test của từng checkpoint, các ca thử thêm cho guard, và đối chiếu số liệu với JSON. Không dùng AI để đọc llm_mock.py, patches.json hay evaluator/ khi viết lesson.
