# Hướng dẫn cộng tác cho Claude

Tệp này dành cho Claude làm việc trên repo `Stork108/mcp-phap-luat` và kho dữ liệu VanLuat, đặc biệt khi được nhờ **kiểm tra và nạp thêm văn bản**. Có thể có hơn một account Claude cùng làm trên repo này, nên đọc hết tệp này và `README.md` trước khi bắt đầu.

Chủ dự án: Vân (GitHub `Stork108`).

## 1. Mục tiêu dự án

- Xây MCP server **VanLuat** (dịch vụ `vanluat-mcp`) tra cứu văn bản pháp luật Việt Nam, thay thế Lawgical, phục vụ công việc pháp lý của một công ty luật. Thông tin phải chính xác tuyệt đối: không suy đoán số hiệu, điều khoản, tình trạng hiệu lực.
- Nguồn chính là nguồn nhà nước chính thống (vbpl.vn). Văn bản, phụ lục cần tải thủ công thì **ưu tiên timluat.vn**; Thư viện Pháp luật chỉ dùng khi timluat.vn không có, vì Thư viện Pháp luật yêu cầu tài khoản và hạn chế tải tự động.
- Phạm vi: văn bản trung ương, toàn quốc; văn bản địa phương của TP. Hồ Chí Minh, Đồng Nai, Tây Ninh theo địa giới sau sắp xếp 2025 (gồm Bình Dương, Bà Rịa – Vũng Tàu, Bình Phước, Long An cũ).
- Lĩnh vực ưu tiên: doanh nghiệp, đầu tư, lao động, hợp đồng, dân sự, tố tụng, thuế, bảo hiểm xã hội, đất đai.
- Không lưu bản dịch tiếng Anh.

## 2. Cấu trúc repo và kho

| Thành phần | Vị trí | Ghi chú |
| --- | --- | --- |
| Mã nguồn | `src/phapluat/` | Python, lệnh dòng lệnh `phapluat` (xem `cli.py`) |
| Kiểm thử | `tests/`, văn bản mẫu ở `tests/fixtures/` | Văn bản mẫu là hư cấu (số hiệu năm 2099) |
| Kho dữ liệu | `data/phapluat.db` (SQLite, FTS5) | **Không nằm trong git**, chỉ có trên máy cục bộ |
| Tệp tải thủ công | `VBPL/timluat/` (tải từ timluat.vn), `VBPL/`, `VBPL/phu-luc/` | Không đưa lên git |
| Bản đóng gói lên cloud | `dong-goi/phapluat.db` | Không đưa lên git |
| Triển khai | `Dockerfile`, `.gcloudignore` | Google Cloud Run |

Các lệnh chính (chi tiết trong `README.md`):

- `phapluat thu-thap-vbpl <số ký hiệu | url> [--tu-tep tệp] --chi-con-hieu-luc`: tải và nạp từ vbpl.vn.
- `phapluat nhap <tệp>`: nạp từ tệp tải thủ công. Chỉ dùng cho văn bản **chưa có** trong kho, vì lệnh ghi đè toàn bộ thông tin văn bản.
- `phapluat nhap-phu-luc <số> <tệp...>`: thêm phụ lục vào văn bản đã có.
- `phapluat ra-soat-phu-luc`, `tach-lai`, `doc-quan-he`, `cap-nhat-hieu-luc`, `thong-ke`.
- `phapluat xoa <số> [--co-quan ...] --ly-do "..."`: xóa văn bản.
- `phapluat dong-goi dong-goi\phapluat.db --ghi-de`: đóng gói trước khi triển khai.

Các lệnh ghi vào kho mặc định chỉ xem trước; phải thêm `--xac-nhan` mới ghi.

## 3. Quy tắc nội dung kho

Áp dụng cho toàn bộ kho, cả trung ương lẫn địa phương, cả văn bản đã có lẫn văn bản nạp mới. Không có ngoại lệ.

1. **Không giữ văn bản hết hiệu lực toàn bộ.** Văn bản hết hiệu lực một phần vẫn giữ.
2. **Chỉ giữ văn bản còn hiệu lực mới nhất.** Không giữ bản cũ để tham khảo. Có văn bản hợp nhất (VBHN) thì nạp VBHN mới nhất, cùng văn bản gốc và các văn bản sửa đổi còn hiệu lực.
3. **Bảng giá đất:** bỏ quyết định, nghị quyết về giá đất ban hành trước năm 2020; giữ từ 2020 trở đi.
4. Văn bản địa phương của tỉnh cũ (trước 01/7/2025) mà còn hiệu lực thì giữ, vì văn bản tỉnh cũ còn áp dụng đến khi bị thay. Không xóa hàng loạt chỉ vì văn bản "cũ".
5. Khi nạp từ vbpl.vn luôn dùng `--chi-con-hieu-luc`. vbpl.vn không cập nhật tình trạng hiệu lực đồng loạt, nên với văn bản quan trọng cần đối chiếu điều khoản hiệu lực của văn bản thay thế.
6. Văn bản **không chắc** tình trạng hiệu lực: không xóa, không nạp, ghi vào danh sách gửi Vân xem.

## 4. Phụ lục

- Đã nạp phụ lục của các văn bản trung ương hay dùng (Nhóm 1 và 1b).
- **Phụ lục văn bản địa phương (Nhóm 2): chưa nạp, Vân chưa muốn nạp lúc này.** MCP tự báo "phụ lục chưa có trong bản đang lưu" kèm tên văn bản để Vân tải sau.
- Tệp đính kèm trên vbpl.vn có reCAPTCHA và nằm ở đường dẫn robots.txt cấm: không tìm cách vượt. Tải phụ lục theo mục 5a rồi dùng `nhap-phu-luc`.

## 5. Quy trình nạp và kiểm tra văn bản

1. **Xác định văn bản cần nạp.** Tra kho bằng connector VanLuat (`tim_van_ban`, `kiem_tra_hieu_luc`) theo số ký hiệu đơn lẻ để tránh nạp trùng. Số ký hiệu văn bản địa phương thường trùng giữa nhiều tỉnh: luôn kiểm tra cơ quan ban hành.
2. **Kiểm tra từng văn bản trước khi nạp:** số ký hiệu, cơ quan ban hành, ngày ban hành, ngày có hiệu lực, tình trạng hiệu lực kèm căn cứ (Điều, Khoản quy định hiệu lực hoặc thay thế); văn bản này thay thế hoặc làm hết hiệu lực văn bản nào đang có trong kho; có phụ lục ở tệp đính kèm không.
3. **Sao lưu kho** trước mỗi đợt ghi: chép `data\phapluat.db` thành `data\phapluat.db.bak-YYYYMMDD-<mô tả>`.
4. **Nạp:** dùng `thu-thap-vbpl --chi-con-hieu-luc` (nhiều văn bản thì `--tu-tep`). Văn bản không có trên vbpl.vn hoặc chỉ có PDF/scan thì tải thủ công theo mục 5a rồi dùng `nhap`.
5. **Kiểm tra sau khi nạp:** `thong-ke`; đối chiếu trích yếu, số Điều với bản gốc; xem cảnh báo của từng văn bản; chạy `ra-soat-phu-luc` nếu văn bản có phụ lục.
6. **Dọn kho theo mục 3:** văn bản cũ đã bị thay thế toàn bộ thì liệt kê kèm căn cứ, xóa bằng `phapluat xoa ... --ly-do "..." --xac-nhan` sau khi sao lưu. Trường hợp không chắc thì gửi Vân xem.
7. **Báo cáo** cho Vân: đã nạp gì, đã xóa gì (kèm căn cứ), lỗi, văn bản cần tải thủ công, văn bản cần Vân xem.
8. **Triển khai lại Cloud Run** để connector VanLuat có dữ liệu mới: `dong-goi --ghi-de` rồi chạy lệnh triển khai lại (dùng `--update-secrets`, không dùng `--set-secrets`) như hướng dẫn "Cập nhật kho" trong `README.md`. Nếu máy chưa đăng nhập gcloud hoặc không có quyền triển khai thì **báo Vân**, không tự tìm cách khác.

### 5a. Tải văn bản, phụ lục thủ công

- **Ưu tiên tải từ timluat.vn.** Chỉ dùng Thư viện Pháp luật khi timluat.vn không có văn bản hoặc phụ lục cần tìm, và nói rõ lý do.
- Tải bằng **Chrome ở chế độ không hỏi nơi lưu khi tải** (tắt "Hỏi vị trí lưu từng tệp trước khi tải xuống"), thư mục tải về là `C:\mcp-phap-luat-git\VBPL\timluat`.
- Sau khi tải, kiểm tra tệp đã nằm đúng thư mục và mở được (không phải tệp `.tmp` dở dang), đối chiếu số ký hiệu và trích yếu trong tệp với văn bản cần nạp, rồi mới `nhap` hoặc `nhap-phu-luc`.
- Đi chậm, tải từng văn bản; không tải hàng loạt bằng robot. Gặp captcha hoặc trang kiểm tra người dùng thì dừng và nhờ Vân.

Lưu ý kỹ thuật:

- Tôn trọng máy chủ nguồn: giữ độ trễ mặc định (ít nhất 4 giây), không gọi `/api/` hay `/Pages/` của vbpl.vn, không vượt captcha, không tải hàng loạt từ thuvienphapluat.vn.
- Tài khoản Thư viện Pháp luật dùng chung, giới hạn số người đăng nhập cùng lúc: không tự đăng nhập; cần thì nhờ Vân.
- Sau khi cập nhật mã (`pip install -e .`), phải đóng và mở lại Claude Code để MCP dùng mã mới.

## 6. Nên làm và không nên làm

**Nên:**

- Đọc nguyên văn điều khoản hiệu lực trước khi kết luận văn bản còn hay hết hiệu lực; ghi rõ căn cứ (số ký hiệu, Điều, Khoản).
- Khi không chắc, ghi "cần kiểm tra" và hỏi Vân, thay vì khẳng định.
- Tra pháp luật theo thứ tự connector: VanLuat, rồi Tìm Luật (khi VanLuat không có văn bản, kết quả ghi "Cần kiểm tra", hoặc cần văn bản mới ban hành), rồi Lawgical (khi cả hai không có, cần đối chiếu thêm, hoặc Vân yêu cầu; Lawgical giới hạn lượt theo ngày). Nói rõ lý do mỗi khi dùng Tìm Luật hoặc Lawgical. Với Tìm Luật, đối chiếu lại tình trạng hiệu lực và quan hệ sửa đổi vì dữ liệu này có thể sai.
- Tự quyết việc nhỏ; chỉ hỏi Vân khi cần thao tác tay hoặc quyết định lớn.
- Sửa mã thì thêm hoặc cập nhật kiểm thử, chạy `pytest` trước khi mở PR.
- Viết tiếng Việt có dấu; không dùng dấu gạch ngang dài (em dash), nếu cần dùng en dash (–).

**Không nên:**

- Không đẩy thẳng lên `main`, không force-push, không tự gộp PR.
- Không ghi vào kho khi chưa sao lưu.
- Không nạp văn bản hết hiệu lực toàn bộ, không nạp phụ lục địa phương (Nhóm 2), không nạp bản dịch tiếng Anh.
- Không commit tệp kho (`*.db`), thư mục `data/`, `dong-goi/`, `VBPL/`, tệp tải về, báo cáo tạm.
- Không ghi vào repo, PR, bình luận hay tệp bất kỳ: token, mật khẩu, khóa truy cập, đường dẫn tệp bí mật, thông tin tài khoản Thư viện Pháp luật hay Google Cloud.
- Không đổi cấu hình triển khai (`Dockerfile`, `.gcloudignore`), tên dịch vụ, biến môi trường cloud khi chưa hỏi Vân.
- Không bịa số ký hiệu, điều khoản, ngày hiệu lực.

## 7. Tránh xung đột khi nhiều bên cùng làm

- Kho dữ liệu chỉ có một bản trên máy cục bộ: mỗi lúc chỉ một phiên ghi vào kho. Trước khi ghi, kiểm tra không có phiên khác đang nạp hoặc tách lại.
- Mỗi việc sửa mã hoặc tài liệu làm trên **một nhánh riêng**, tạo từ `origin/main` mới nhất (`git fetch origin` trước).
- Mở **Pull Request** vào `main` để Vân duyệt và gộp. Giữ PR nhỏ, một chủ đề.
- Nếu `main` thay đổi trong lúc làm: `git fetch origin && git merge origin/main` vào nhánh của mình rồi đẩy lại; không rebase hoặc force-push nhánh đã có PR.
- Không sửa nhánh, PR của phiên khác. Có xung đột mà không rõ nên giữ bên nào thì dừng lại và hỏi Vân.
- Trước khi sửa mã trên máy cục bộ, kiểm tra thư mục repo đang ở nhánh nào và có thay đổi chưa commit không (`git status`), để không ghi đè việc đang dở.
