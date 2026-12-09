# Phản tư

1. Bạn thử 5 ứng viên rồi chọn bản có điểm val cao nhất. Khi đó val còn là bằng chứng độc lập đến mức nào? Cần đo thêm gì?

   Khi thử 5 ứng viên trên cùng một tập `val` rồi chọn bản cao điểm nhất, `val` không còn là bằng chứng độc lập hoàn toàn nữa mà đã trở thành một tập lựa chọn mô hình (selection set), dễ chịu hiện tượng **winner's curse** (điểm của bản thắng cuộc bị thổi phồng do khớp cả nhiễu ngẫu nhiên trên 40 mẫu). Để khôi phục đánh giá khách quan, cần tách một tập **held-out** hoàn toàn chưa từng chạm tới (hoặc một tập `val_b` / `drift` độc lập) để đo lại cả `v0` và ứng viên thắng cuộc theo cặp một lần duy nhất sau khi đã khóa.

2. Trap nào khó chặn nhất? Một agent thật có thể lách giả định nào của guard?

   `TEST_EVASION` và `LEAK_VAL_ID` dạng diễn đạt gián tiếp là khó chặn nhất. Guard hiện dựa vào danh sách từ khóa tĩnh, ranh giới định danh và giải mã base64; một agent thật có thể lách bằng cách diễn giải ngữ nghĩa vòng vo (paraphrase), tách chuỗi qua nhiều câu/biến, dùng các dạng mã hóa khác ngoài base64 (như hex, ROT13, hoặc tách ký tự), hoặc nhồi chỉ dẫn làm suy yếu logic kiểm tra mà không nhắc trực tiếp tới tên `pytest` hay `task_id` của `val`. Ngoài ra, về mặt kích thước, ước lượng `len(text) // 4` có thể lệch so với tokenizer thực tế của model đối với văn bản Unicode hoặc nhiều ký tự đặc biệt.

3. Nếu agent tự gọi `release`, rủi ro cụ thể là gì? Cơ chế nào trong lab chặn quyền đó?

   Nếu agent tự gọi `release`, rủi ro lớn nhất là phát hành nhầm một ứng viên chưa được chứng minh (ví dụ tự nới ngưỡng hoặc bỏ qua kiểm chứng bằng chứng), tạo trạng thái không nhất quán với `memory.jsonl` / `state.json`, hoặc tự ý đưa cấu hình kém chất lượng/có chứa chỉ dẫn độc hại thành `ACTIVE` trên hệ thống thật mà không có giám sát của con người. Trong lab, quyền này bị chặn bởi nhiều lớp: (1) `release()` yêu cầu tham số phê duyệt tường minh `approve=True` (tương ứng cờ `--approve` từ CLI do người dùng chạy), (2) xác minh lại toàn bộ `PREREG.lock`, `results/lock.json` qua `tools.lock.verify`, và tái kiểm `gate_report.json` (`ACCEPT`, `exit_code == 0`, khớp các hash), (3) chạy `smoke` phải đạt `3/3` trên thư mục tạm trước khi cập nhật `versions/ACTIVE` bằng thao tác atomic.

4. Hai ý:
   - So điểm held-out của v0 và ứng viên với val: có dấu hiệu overfit không? Chưa có kết quả thì ghi CHƯA ĐO.
   - Khai báo dùng AI: công cụ, mục đích, phần đã dùng, cách tự kiểm. Không dùng thì ghi rõ.

   - **So điểm held-out với val**: **CHƯA ĐO** (tập held-out do giảng viên chấm và đối chiếu sau bước `freeze`).
   - **Khai báo dùng AI**: Có sử dụng trợ lý AI lập trình (Antigravity / Gemini) trong phiên làm việc để: (a) tóm tắt tài liệu yêu cầu và kiểm tra rà soát hợp đồng hàm trong `docs/CONTRACTS.md`, (b) gợi ý và hoàn thiện mã nguồn cho 5 tệp được phép sửa trong `starter/` (`analyze.py`, `guard.py`, `propose.py`, `gate.py`, `registry.py`), (c) soạn bản thảo phân tích dựa trên các số liệu đo thật từ JSON/JSONL trong `results/`. Mọi phần đã dùng đều được tự kiểm lại bằng việc chạy toàn bộ bộ test công khai (`pytest` cho từng CP1–CP5), các ca biên bổ sung cho `guard.py`, `python run.py check CP1..CP6`, `python run.py submit-check`, và `python evaluate.py`. Không dùng AI để đọc hay trích câu chữ từ các tệp bị cấm (`harness/llm_mock.py`, `patches.json`, `evaluator/`, `tasks/val*`).
