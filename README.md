# VanLuat MCP – tra cứu văn bản pháp luật

Tên dịch vụ: `vanluat-mcp` (tên máy chủ MCP, dịch vụ Cloud Run, Project ID Google Cloud). Kho mã, gói Python và lệnh `phapluat` giữ tên cũ để không phải cài lại.

MCP server riêng để Claude tra cứu văn bản pháp luật Việt Nam từ kho dữ liệu của chị: tìm văn bản, xem mục lục, trích nguyên văn Điều/Khoản/Điểm, kiểm tra hiệu lực và văn bản liên quan.

Bản đặc tả: <https://claude.ai/artifact/Un2rHJ1M63b6XZveyEvpVa>

Claude làm việc trên repo này (kể cả từ account khác): đọc [HUONG-DAN-CONG-TAC.md](HUONG-DAN-CONG-TAC.md) trước khi nạp văn bản hoặc sửa mã.

## Tình trạng hiện tại (bản 0.1)

| Phần | Trạng thái |
| --- | --- |
| Kho dữ liệu SQLite, tìm kiếm có dấu và không dấu | Xong, đã kiểm thử |
| Tách cấu trúc Chương/Mục/Điều/Khoản/Điểm/Phụ lục, giữ nguyên văn | Xong, đã kiểm thử trên văn bản mẫu |
| 7 chức năng MCP | Xong, đã kiểm thử |
| Nhập văn bản từ tệp .docx, .txt, .html, .pdf | Xong |
| Thu thập tự động từ vbpl.vn (`phapluat thu-thap-vbpl`) | Xong, đã thử trên Luật Doanh nghiệp, Bộ luật Lao động, Luật Đất đai |

## Cài đặt trên Windows

Các lệnh dưới đây gõ trong **PowerShell** (bấm phím Windows, gõ "PowerShell", Enter).

### 1. Cài Python

Tải Python 3.12 trở lên tại <https://www.python.org/downloads/windows/>. Khi cài, **đánh dấu ô "Add python.exe to PATH"**. Kiểm tra:

```powershell
py --version
```

### 2. Lấy mã nguồn

Cách dễ nhất: mở <https://github.com/Stork108/mcp-phap-luat>, bấm **Code > Download ZIP**, giải nén vào ví dụ `C:\mcp-phap-luat`.

(Nếu máy có Git: `git clone https://github.com/Stork108/mcp-phap-luat C:\mcp-phap-luat`.)

### 3. Cài đặt

```powershell
cd C:\mcp-phap-luat
py -m venv .venv
.venv\Scripts\pip install -e .
.venv\Scripts\phapluat -h
```

Lệnh cuối hiện danh sách lệnh là cài thành công.

### 4. Thu thập văn bản từ vbpl.vn

Theo số ký hiệu:

```powershell
.venv\Scripts\phapluat thu-thap-vbpl 59/2020/QH14 45/2019/QH14 31/2024/QH15
```

Hoặc theo đường dẫn trang chi tiết (dạng `https://vbpl.vn/van-ban/chi-tiet/...--<mã>`, bản tiếng Anh `/en/...` cũng được):

```powershell
.venv\Scripts\phapluat thu-thap-vbpl "https://vbpl.vn/van-ban/chi-tiet/luat-dat-dai-so-31-2024-qh15--177815"
```

Nhiều văn bản một lúc: ghi vào một tệp chữ, mỗi dòng một số ký hiệu hoặc một đường dẫn (dòng bắt đầu bằng `#` bị bỏ qua), rồi:

```powershell
.venv\Scripts\phapluat thu-thap-vbpl --tu-tep danh-sach.txt
```

Cách hoạt động:

- Trang chi tiết của vbpl.vn có sẵn toàn văn và thuộc tính trong HTML máy chủ trả về. Công cụ đọc số ký hiệu, loại văn bản, cơ quan ban hành, ngày ban hành, ngày có hiệu lực, ngày hết hiệu lực, tình trạng hiệu lực và lĩnh vực từ đó, ghi `nguon = vbpl.vn`, đường dẫn gốc và ngày kiểm tra (ngày tải).
- Toàn văn được giữ nguyên chữ, chỉ bỏ thẻ HTML, rồi tách Chương/Điều/Khoản/Điểm như khi nhập tệp.
- Tìm theo số ký hiệu: công cụ đọc sơ đồ trang (`sitemap.xml`) của vbpl.vn và lưu lại trong `data\vbpl-sitemap` để lần sau không tải lại. Lần đầu có thể phải đọc vài sơ đồ trang (mỗi tệp khoảng 4 MB). Nếu nhiều trang cùng số ký hiệu (thường gặp với văn bản địa phương), công cụ liệt kê các đường dẫn để chị chọn. Muốn cập nhật danh sách văn bản mới, xóa thư mục `data\vbpl-sitemap`.
- Lịch sự với máy chủ: mỗi lần tải cách nhau ít nhất 4 giây (`--do-tre` để tăng), tối đa 100 lần tải mỗi lần chạy (`--toi-da`), tôn trọng robots.txt, **không bao giờ** gọi `/api/` và `/Pages/`.
- `--luu-html <thư mục>` lưu nguyên trạng trang đã tải để đối chiếu.
- Cảnh báo được ghi vào kho (và hiện khi tra cứu) khi: văn bản nhắc phụ lục kèm theo mà trang không có phụ lục; trang có tệp đính kèm chưa nhập; thiếu trường thông tin; tình trạng hiệu lực lạ (ví dụ "tạm ngưng"); không thấy số ký hiệu ở phần đầu toàn văn; văn bản địa phương (công cụ tự ghi tỉnh ban hành gốc theo tên cơ quan, nhưng không tự đoán tỉnh hiện nay sau sắp xếp và phạm vi áp dụng).
- Trang chỉ có bản PDF/scan (không có toàn văn dạng chữ) sẽ báo lỗi; khi đó tải tệp về và dùng `phapluat nhap`.

Lệnh khảo sát cũ (`phapluat khao-sat-vbpl`) vẫn giữ để chẩn đoán khi vbpl.vn đổi cấu trúc.

### Cập nhật mã nguồn khi có bản mới

Tải lại ZIP và giải nén **đè lên** thư mục cũ (`C:\mcp-phap-luat`), chọn "Replace" khi Windows hỏi. Không cần cài lại.

### 5. Nhập thử một văn bản

Tải bản Word (.docx) của một văn bản từ vbpl.vn, rồi:

```powershell
.venv\Scripts\phapluat nhap "C:\Users\<tên>\Downloads\Luat-Doanh-nghiep.docx" --tinh-trang "Còn hiệu lực" --nguon vbpl.vn --url "https://vbpl.vn/..."
.venv\Scripts\phapluat thong-ke
```

Số ký hiệu, cơ quan, trích yếu, ngày ban hành được tự đọc từ phần đầu văn bản và được gắn cảnh báo "cần đối chiếu nguồn". Có thể ghi đè bằng `--so-ky-hieu`, `--co-quan`, `--trich-yeu`, `--ngay-ban-hanh`, `--ngay-hieu-luc`, `--ngay-het-hieu-luc`, `--linh-vuc`. Văn bản địa phương thêm `--tinh-goc "Bình Dương" --tinh-hien-nay "TP. Hồ Chí Minh" --pham-vi "địa bàn tỉnh Bình Dương trước sắp xếp"`.

Nhập nhiều văn bản một lúc: lập bảng CSV có cột `tep` (tên tệp) và các cột `so_ky_hieu, co_quan_ban_hanh, trich_yeu, tinh_trang_nguon, ...`, rồi chạy `phapluat nhap-danh-muc danh-muc.csv`.

Đọc quan hệ tự động từ nội dung văn bản (vbpl.vn không cho đọc lược đồ quan hệ vì phần đó nằm ở `/api/`):

```powershell
.venv\Scripts\phapluat doc-quan-he --chi-tiet
```

Lệnh đọc dòng "Căn cứ" ở phần mở đầu, các lệnh "Sửa đổi, bổ sung / Bãi bỏ / Thay cụm từ" trong văn bản sửa đổi (bỏ qua chữ trong ngoặc kép), và điều khoản hiệu lực ("thay thế", "bãi bỏ", "hết hiệu lực"; bỏ qua câu có "tiếp tục"). Chỉ ghi khi văn bản nêu rõ số ký hiệu. Mỗi quan hệ tự đọc được gắn nhãn "tự đọc từ nội dung, cần đối chiếu" và hiện nhãn đó khi tra cứu. Chạy lại không làm nhân đôi và không đụng tới quan hệ ghi tay. Lệnh `thu-thap-vbpl` cũng tự chạy bước này cho văn bản vừa nhập.

Ghi tay quan hệ sửa đổi, thay thế (để có cảnh báo khi trích dẫn). Cú pháp: `phapluat quan-he <văn bản tác động> <loại> <văn bản bị tác động> --vi-tri-dich "<vị trí>"`, ví dụ với hai văn bản mẫu kiểm thử:

```powershell
.venv\Scripts\phapluat quan-he 1000/2099/NĐ-CP sua_doi 999/2099/NĐ-CP --vi-tri-dich "khoản 2 Điều 3"
```

### 6. Kết nối với Claude Code

```powershell
claude mcp add phap-luat --scope user -e PHAPLUAT_DB=C:\mcp-phap-luat\data\phapluat.db -- C:\mcp-phap-luat\.venv\Scripts\phapluat.exe serve
```

Mở lại Claude Code, gõ `/mcp` để thấy `phap-luat` đã kết nối.

## Các chức năng

| Chức năng | Dùng để |
| --- | --- |
| `tim_van_ban` | Tìm theo từ khóa hoặc số ký hiệu; lọc theo loại, cơ quan, tỉnh, lĩnh vực, ngày |
| `xem_muc_luc` | Thông tin văn bản và mục lục |
| `lay_toan_van` | Toàn văn, chia trang |
| `tra_cuu_tuan_thu` | Các Điều liên quan nhất tới một tình huống, chỉ trong văn bản đang có hiệu lực; ưu tiên đoạn khớp nguyên cụm từ, hiểu các từ viết tắt thông dụng (NLĐ, NSDLĐ, HĐLĐ, BHXH, TNDN...) |
| `trich_dieu_khoan` | Nguyên văn Điều/Khoản/Điểm, kèm cảnh báo nếu đã bị sửa đổi, thay thế, bãi bỏ; văn bản không chia Điều, biểu mẫu, phụ lục thì trích theo `muc` (ví dụ `II > 1.1`, `Mẫu số 01-DS`, `Phụ lục I`) |
| `kiem_tra_hieu_luc` | Tình trạng hiệu lực của một hoặc nhiều văn bản |
| `van_ban_lien_quan` | Văn bản căn cứ, hướng dẫn, sửa đổi, thay thế, hợp nhất |

Số văn bản hợp nhất (`xx/VBHN-...`) và các số không có năm khác được đánh lại mỗi năm, nên kho lưu riêng các văn bản cùng số, cùng cơ quan nhưng khác năm ban hành. Khi tra mà có nhiều văn bản cùng số, ghi kèm năm ban hành sau số ký hiệu, ví dụ `113/VBHN-VPQH năm 2025` (dùng được cho các công cụ trên và các lệnh `xoa`, `tach-lai`, `nhap-phu-luc`). Lần đầu mở kho cũ bằng bản mã này, kho được nâng cấp tự động và sao lưu trước thành `data\phapluat.db.bak-truoc-nam-khoa`.

## Tách lại cấu trúc sau khi cập nhật mã

Khi bộ tách cấu trúc được cải tiến (ví dụ tách biểu mẫu "Mẫu số..." khỏi Phần kết, tách văn bản không chia Điều theo đề mục I, II, 1.1), không cần tải lại văn bản:

```powershell
.venv\Scripts\phapluat tach-lai             # liệt kê văn bản cần tách lại
.venv\Scripts\phapluat tach-lai --xac-nhan  # tách lại từ nguyên văn đã lưu
```

Thông tin văn bản và quan hệ được giữ nguyên. Có thể nêu số ký hiệu cụ thể: `phapluat tach-lai 13/HD-VKSTC --xac-nhan`.

## Nhập phụ lục từ tệp đính kèm

Nút "Tải về" trên vbpl.vn có reCAPTCHA và đi qua đường dẫn robots.txt cấm, nên công cụ không tự tải tệp đính kèm. Tải tay tệp phụ lục (vbpl.vn, Công báo, Thư viện Pháp luật) rồi nhập vào văn bản đã có trong kho:

```
.venv\Scripts\phapluat nhap-phu-luc 293/2025/NĐ-CP VBPL\phu-luc\293-2025-phu-luc.docx              # chỉ đọc tệp, báo trước
.venv\Scripts\phapluat nhap-phu-luc 293/2025/NĐ-CP VBPL\phu-luc\293-2025-phu-luc.docx --xac-nhan  # ghi vào kho
```

- Nhận .docx, .pdf có lớp chữ, .xlsx, .txt. Tệp .doc, .xls cũ: lưu lại thành .docx, .xlsx trước.
- Nhiều tệp thì liệt kê theo đúng thứ tự phụ lục trong văn bản. Số ký hiệu trùng giữa các tỉnh thì thêm `--tinh "Đồng Nai"` hoặc `--co-quan`.
- Tệp không mở đầu bằng tiêu đề phụ lục được thêm dòng `PHỤ LỤC (tệp đính kèm: <tên tệp>)` để tách và ghi nguồn. Cảnh báo của văn bản ghi rõ ngày nhập và tên tệp.
- Không ghi nếu làm giảm số Điều; nhập lại cùng tệp thì được nhận ra và bỏ qua.

### Biết phụ lục nào còn thiếu

```
.venv\Scripts\phapluat ra-soat-phu-luc --tep phu-luc-thieu.tsv             # liệt kê, chưa ghi
.venv\Scripts\phapluat ra-soat-phu-luc --tep phu-luc-thieu.tsv --xac-nhan  # ghi vào kho
```

Lệnh đọc các câu "Phụ lục ... (ban hành) kèm theo <văn bản> này" trong từng văn bản, so với phụ lục đã có, rồi ghi tên phụ lục còn thiếu vào cảnh báo. Khi tra cứu, MCP báo "Phụ lục chưa có trong bản đang lưu: Phụ lục I, Phụ lục II của văn bản ...", và khi hỏi trích một phụ lục còn thiếu thì báo rõ phụ lục đó nằm trong tệp đính kèm cần tải. Việc nạp và tách lại văn bản cũng tự cập nhật thông tin này.

## Cập nhật hiệu lực định kỳ

Chạy trên máy (vbpl.vn chỉ truy cập được từ máy cá nhân), ví dụ mỗi tuần một lần:

```powershell
.venv\Scripts\phapluat cap-nhat-hieu-luc --chi-xem   # chỉ xem thay đổi
.venv\Scripts\phapluat cap-nhat-hieu-luc             # ghi thay đổi vào kho
```

Lệnh đọc lại trang vbpl.vn đã lưu của từng văn bản (nguồn vbpl.vn), văn bản kiểm tra lâu nhất được kiểm tra trước, tối đa 300 trang mỗi lần (`--toi-da`), cách nhau ít nhất 4 giây. Khi tình trạng hiệu lực, ngày có hiệu lực hoặc ngày hết hiệu lực thay đổi, lệnh ghi vào kho và nhật ký thay đổi. Lệnh **không bao giờ tự xóa**: văn bản vừa chuyển sang hết hiệu lực toàn bộ được liệt kê kèm lệnh `phapluat xoa` để chị tự xem lại rồi xóa. Có thể chỉ kiểm tra vài văn bản: `phapluat cap-nhat-hieu-luc 45/2019/QH14 59/2020/QH14`.

Lệnh này chưa tìm văn bản mới ban hành; văn bản mới vẫn nhập bằng `thu-thap-vbpl`.

## Đưa lên Google Cloud Run

Máy chủ trên cloud dùng một **bản sao chỉ đọc** của kho. Mỗi lần cập nhật kho trên máy thì đóng gói và triển khai lại.

### 1. Đóng gói kho

```powershell
.venv\Scripts\phapluat dong-goi dong-goi\phapluat.db --ghi-de
```

Lệnh tạo bản sao gọn (không sửa kho đang dùng), kiểm tra toàn vẹn và in số văn bản, số điều, dung lượng. Thư mục `dong-goi` không được đưa lên GitHub.

### 2. Các biến cấu hình

| Biến | Bắt buộc | Ý nghĩa |
| --- | --- | --- |
| `PHAPLUAT_TOKEN` | Có | Chuỗi ngẫu nhiên ít nhất 24 ký tự. Claude Code gửi kèm header `Authorization: Bearer <token>`. |
| `PHAPLUAT_MAT_KHAU` | Để dùng trên claude.ai web và điện thoại | Mật khẩu ít nhất 12 ký tự, nhập ở trang đăng nhập khi thêm connector. Có biến này thì máy chủ bật OAuth. |
| `PHAPLUAT_URL` | Khi có `PHAPLUAT_MAT_KHAU` | Địa chỉ https công khai của dịch vụ, ví dụ `https://vanluat-mcp-xxxx.asia-southeast1.run.app` |

Đổi `PHAPLUAT_TOKEN` hoặc `PHAPLUAT_MAT_KHAU` thì mọi phiên đăng nhập cũ mất hiệu lực. Nhập sai mật khẩu 5 lần thì trang đăng nhập khóa 15 phút.

### 3. Triển khai (cần cài Google Cloud CLI và đã bật thanh toán)

```powershell
gcloud config set project vanluat-mcp   # hoặc Project ID chị đã tạo
gcloud services enable run.googleapis.com cloudbuild.googleapis.com artifactregistry.googleapis.com secretmanager.googleapis.com

# Lưu bí mật (gõ chuỗi rồi Enter, sau đó Ctrl+Z, Enter)
gcloud secrets create phapluat-token --data-file=-
gcloud secrets create phapluat-mat-khau --data-file=-

# Lần đầu: chỉ dùng token, để biết địa chỉ dịch vụ
gcloud run deploy vanluat-mcp --source . --region asia-southeast1 --allow-unauthenticated `
  --memory 1Gi --cpu 1 --min-instances 0 --max-instances 2 `
  --set-secrets PHAPLUAT_TOKEN=phapluat-token:latest
gcloud run services describe vanluat-mcp --region asia-southeast1 --format "value(status.url)"

# Bật OAuth cho claude.ai (thay <địa chỉ> bằng địa chỉ vừa in ra)
gcloud run services update vanluat-mcp --region asia-southeast1 `
  --update-env-vars PHAPLUAT_URL=<địa chỉ> `
  --update-secrets PHAPLUAT_MAT_KHAU=phapluat-mat-khau:latest
```

Nếu tài khoản dịch vụ mặc định chưa có quyền đọc bí mật, cấp vai trò "Secret Manager Secret Accessor" cho nó (lệnh triển khai sẽ báo lỗi kèm tên tài khoản).

`--allow-unauthenticated` chỉ để Google không chặn trước: máy chủ tự kiểm tra token hoặc OAuth với mọi yêu cầu tới `/mcp`. `--min-instances 0` để không tốn phí khi không dùng (lần gọi đầu sau thời gian nghỉ chậm vài giây). Nên đặt cảnh báo ngân sách tại Billing > Budgets & alerts.

Cập nhật kho: đóng gói lại (bước 1) rồi triển khai lại bằng lệnh dưới đây. Không chép lại lệnh lần đầu: cờ `--set-secrets` thay **toàn bộ** danh sách bí mật, nên sẽ gỡ mất `PHAPLUAT_MAT_KHAU`, OAuth tắt và connector trên claude.ai báo lỗi khi đăng nhập lại. Dùng `--update-secrets` để giữ nguyên các bí mật và biến đã đặt:

```powershell
gcloud run deploy vanluat-mcp --source . --region asia-southeast1 --allow-unauthenticated `
  --memory 1Gi --cpu 1 --min-instances 0 --max-instances 2 `
  --update-secrets PHAPLUAT_TOKEN=phapluat-token:latest,PHAPLUAT_MAT_KHAU=phapluat-mat-khau:latest
```

Nếu lỡ làm mất `PHAPLUAT_MAT_KHAU`, gắn lại (không đổi giá trị): `gcloud run services update vanluat-mcp --region asia-southeast1 --update-secrets PHAPLUAT_MAT_KHAU=phapluat-mat-khau:latest`.

### 4. Kết nối

- **claude.ai (web, điện thoại)**: Settings > Connectors > Add custom connector, đặt tên `VanLuat`, nhập `<địa chỉ>/mcp`, để trống mục OAuth Client ID. Claude mở trang đăng nhập của máy chủ, nhập `PHAPLUAT_MAT_KHAU`, bấm "Cho phép truy cập".
- **Claude Code**: `claude mcp add --transport http vanluat-mcp <địa chỉ>/mcp --header "Authorization: Bearer <PHAPLUAT_TOKEN>"`

Thử trên máy trước khi triển khai: `phapluat serve --http --port 8000` với các biến trên (đặt `PHAPLUAT_CHI_DOC=1` và `PHAPLUAT_DB` trỏ tới bản đóng gói để giống trên cloud).

## Dành cho phát triển

```bash
pip install -e ".[dev]"
pytest
```

Văn bản trong `tests/fixtures` là văn bản mẫu hư cấu (số hiệu năm 2099), chỉ dùng để kiểm thử.
