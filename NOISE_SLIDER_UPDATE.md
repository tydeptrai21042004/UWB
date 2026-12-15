# U-FusePF — Mức độ khử nhiễu (0–100%)

Áp dụng cho repository UWB-main commit 13882960211e2c708225756cec9f92a6c4272e1d358f7a9add4a691d3510f6e2.
Giải nén ZIP vào thư mục gốc repository, ghi đè các file cùng tên. Chỉ chứa các file thay đổi; không thay firmware, mô hình, weights hoặc dữ liệu.

- Mode 1: điều chỉnh hệ số lọc thích nghi của TWR; 50% giữ nguyên thuật toán cũ, 0% vẫn giữ chặn outlier. Mẫu nhảy nhất quán vẫn được chấp nhận.
- Mode 2: lọc mượt tọa độ đầu ra trên giao diện, 0% giữ nguyên thuật toán cũ; không sửa CIR, trạng thái PF, dữ liệu phản hồi gốc hoặc trọng số mô hình. Không nối qua khoảng mất tín hiệu.
- Mode 3/4/5: điều chỉnh độ nhạy phát hiện biến động trên điểm tín hiệu chuẩn hóa; 50% giữ nguyên, mức cao tăng ngưỡng. Với Mode 5, điểm fingerprint được lưu ở thang gốc và chuẩn hóa khi sử dụng.
- Lưu riêng mức chỉnh của mỗi mode trong localStorage. Áp dụng khi nhận phép đo mới (Mode 3/4 cũng vẽ lại ngay từ dữ liệu còn mới). Không thay đổi hiệu chuẩn 30 giây. Tăng mức có thể làm chậm phản hồi hoặc bỏ sót chuyển động nhỏ.

Kiểm thử: `cd web && npm test` — 215/215 pass (6 test mới). HTTP local: cả 5 trang và các tài nguyên bổ sung trả 200. Chưa xác minh trên ESP32 thực tế; Chromium trong môi trường kiểm thử chặn localhost nên chưa kiểm tra trực quan đầy đủ bằng browser.

Triển khai: git add web && git commit -m "Add adjustable noise suppression for tracking modes" && git push. Vercel tự triển khai nếu đã bật auto-deploy. Sau đó tải lại trang.
