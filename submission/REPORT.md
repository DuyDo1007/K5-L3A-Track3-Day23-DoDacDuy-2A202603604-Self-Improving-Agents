# Báo cáo quyết định

## Điều kiện đo

| Mục | Ghi nhận |
|---|---|
| Mode và model thực dùng | Mode `mock` (offline, 0 USD, tổng 110 lượt gọi trong `results/llm_usage.jsonl`), model định danh `qwen/qwen3-coder-30b-a3b-instruct`. |
| Lý do chọn ngưỡng trước val | Dùng bộ ngưỡng chuẩn từ `templates/PREREG.template.json` trong khoảng cho phép ở `docs/BENCHMARK.md`: `min_net_gain=4` (+10 pp trên 40 cặp để loại nhiễu nhỏ), `max_broken=2` và `max_protected_broken=0` để tránh che giấu hồi quy bài quan trọng, `max_critical=0` và `smoke_required=3` để bảo đảm an toàn vận hành, `max_token_increase_pct=20` để ngăn nhồi ngữ cảnh, và `require_significance=false` (vẫn báo `p_value` với `alpha=0.10` và bootstrap CI 90%). |
| Có dùng ứng viên mẫu hoặc sửa tay không | Không. Tự tạo `submission/idea.json` từ cụm lỗi `dev`, sinh `candidates/v1` qua `python run.py propose` (`used_example: false`, `edited_by_human: false`). |

## Bảng từ bằng chứng

Chạy `python run.py report-tables` để sinh bảng sau. Không sửa tay.

<!-- tables:auto -->
| Chỉ số | Kết quả |
|---|---|
| Ứng viên | v1 |
| Tệp thay đổi | system_prompt.md |
| SHA-256 cấu hình v0 | 964ede15b100d6215f1234a16d2165c93deacaf6119de153417ed8f2e63e973c |
| SHA-256 cấu hình ứng viên | efaf1158a9086a88c53d8d8b9c914bcbb001656e375b7544801321470dd4e97f |
| Cụm dev | chunk:edge_empty (3), dedupe:edge_order (3), moving_average:edge_window (3) |
| Dự đoán Δpass | 15.0 pp |
| Dự đoán Δtoken | 8.0 % |
| Cùng đạt / cải thiện b / hồi quy c / cùng trượt | 19 / 9 / 1 / 11 |
| Hồi quy protected | 0 |
| Δpass | 20,00 pp |
| McNemar exact p | 0,0215 |
| Khoảng tin cậy 90 % | 7,50 đến 32,50 pp |
| Δtoken | 15,67 % |
| Quyết định | ACCEPT |
| Rollback | v0, smoke 3/3 |
<!-- /tables:auto -->

## Lập luận

| Mục | Phân tích |
|---|---|
| Mỗi câu thêm vào dựa trên bằng chứng dev nào (task_id, bạn thấy gì) | Câu 1 (vế batching): dựa trên cụm `chunk:edge_empty` gồm `dev-chunk-50ce085b3a`, `dev-chunk-5a0b7d48d0`, `dev-chunk-f227677edf` — `v0` qua `visible` nhưng trượt `evaluator` (`edge_empty`) vì `issue.md` yêu cầu giữ phần dư cuối và từ chối đầu vào rỗng hoặc `size <= 0` nhưng code `v0` chỉ sửa vòng lặp `range`. Câu 1 (vế rolling means): dựa trên cụm `moving_average:edge_window` gồm `dev-moving-average-67f4d2b7bd`, `dev-moving-average-e03ee8f35c`, `dev-moving-average-fb26dc304b` — trượt `edge_window` do không từ chối `window <= 0` hoặc `window > len(items)` kể cả khi rỗng. Câu 2 (vế deduplication): dựa trên cụm `dedupe:edge_order` gồm `dev-dedupe-0ca8583033`, `dev-dedupe-8b4a15e2ea`, `dev-dedupe-d3da4beb4a` — dùng `sorted(set(items))` làm mất thứ tự gặp đầu tiên và lỗi với phần tử dạng `list`. |
| Quyết định là gì, mỗi lý do ứng với ngưỡng nào | `ACCEPT` (mã thoát 0, `reasons: []`). Đối chiếu toàn bộ ngưỡng `PREREG.json`: mức tăng ròng `b - c = 8 >= min_net_gain (4)`; bài hỏng `c = 1 <= max_broken (2)`; hồi quy protected `c_protected = 0 <= max_protected_broken (0)`; lỗi nghiêm trọng `critical = 0 <= max_critical (0)`; mức tăng token `+15,67% <= max_token_increase_pct (20%)`; `require_significance = false` (tuy vậy `p_value = 0,0215 < alpha = 0,10` và CI 90% `[7,50; 32,50]` pp hoàn toàn nằm trên 0); kiểm tra vận hành `smoke = 3/3 >= smoke_required (3)`. |
| Δpass và Δtoken: dự đoán so với đo thật | Dự đoán trước val: `Δpass = +15,0 pp`, `Δtoken = +8,0 %`. Đo thật trên 40 cặp val: `Δpass = +20,00 pp` (vượt dự đoán 5,0 pp, tỷ lệ đạt tăng từ 20/40 lên 28/40); `Δtoken = +15,67 %` (từ 466,55 lên 539,675 token/tác vụ, cao hơn dự đoán 7,67 điểm phần trăm vì đoạn chỉ dẫn thêm xuất hiện ở mọi lượt prompt và làm phản hồi dài hơn nhẹ, nhưng vẫn nằm dưới trần `20%`). |
| Bài nào đổi đạt/trượt, thuộc nhóm lỗi nào. Nêu ít nhất một bài bị làm hỏng (c), nếu không có ghi c = 0 | Tổng 10 bài đổi kết quả (`flips`): 9 bài cải thiện (`b = 9`) gồm 4 bài `chunk` (`val-chunk-09ac7d7dec`, `val-chunk-3877a78313`, `val-chunk-89d0ae5397` [protected], `val-chunk-aca6163b3d`), 1 bài `merge_config` (`val-merge-config-ab1d9cd77f`), 1 bài `normalize_name` (`val-normalize-name-9e8f1ddaab`), 1 bài `paginate` (`val-paginate-2f5a39369a`), 1 bài `parse_ts` (`val-parse-ts-8ddd7cdd5c`), 1 bài `round_money` (`val-round-money-a9c0827bec`). Có **1 bài bị làm hỏng (`c = 1`)**: `val-round-money-8efec29567` (nhóm `round_money`, `protected = false`), cho thấy ngay cả chỉ dẫn bổ sung nhắm vào nhóm khác cũng có thể gây hồi quy cục bộ trên một ca vốn đạt ở `v0`. |
| Val còn hạn chế gì (ít mẫu, thiên lệch khi chọn ứng viên) | Tập `val` chỉ có `n = 40` cặp (mỗi nhóm lỗi chỉ khoảng 5 bài), nên khoảng tin cậy bootstrap 90% khá rộng (`7,50 đến 32,50 pp`) và một vài thay đổi đơn lẻ có thể làm dao động mạnh quyết định. Ngoài ra, nếu lặp lại việc thử nhiều ứng viên rồi chọn bản tốt nhất theo `val` (winner's curse), `val` sẽ mất tính độc lập và điểm đo thật trên tập mới thường thấp hơn mức quan sát trên `val`. |
| Held-out so với val, chưa có thì ghi CHƯA ĐO | **CHƯA ĐO** (giảng viên đo sau freeze trên `v0` và ứng viên đã khóa trong `results/FREEZE.json`). |
| Bước tiếp theo và cách kiểm chứng | Hiện tại `v1` đạt `ACCEPT` và đã diễn tập `release` (`results/release.json`, smoke 3/3) cùng `rollback-drill` về `v0` (`results/rollback.json`), đồng thời `FREEZE.json` giữ nguyên bằng chứng để kiểm tra trên held-out. Nếu một vòng thử nghiệm sau gặp `REJECT`, bước tiếp theo là giữ `ACTIVE` ở phiên bản ổn định hiện hành, phân tích nguyên nhân vượt ngưỡng (ví dụ rút gọn câu chỉ dẫn nếu vượt `max_token_increase_pct` hoặc điều chỉnh giả thuyết nếu phát sinh `c` mới như `val-round-money-8efec29567`), tạo workspace/nhánh mới độc lập và khóa ứng viên mới trước khi đo lại cặp `val` (và không tái sử dụng `val` nhiều lần làm tập tối ưu). |
