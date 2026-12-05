from pathlib import Path

from phapluat.parser import parse_text

FIX = Path(__file__).parent / "fixtures" / "mau_nghi_dinh.txt"


def _units():
    return parse_text(FIX.read_text(encoding="utf-8"))


def test_header():
    h = _units().header
    assert h["so_ky_hieu"] == "999/2099/NĐ-CP"
    assert h["ngay_ban_hanh"] == "2099-03-15"
    assert h["ngay_hieu_luc"] == "2099-05-01"
    assert h["co_quan_ban_hanh"] == "CHÍNH PHỦ"
    assert h["loai_van_ban"] == "Nghị định"
    assert h["trich_yeu"] == "Quy định mẫu dùng để kiểm thử bộ tách cấu trúc"


def test_structure():
    p = _units()
    dieu = [u for u in p.walk() if u.loai == "dieu"]
    assert [d.so for d in dieu] == ["1", "2", "3", "4"]  # Điều 1 trong phụ lục không bị tính
    d2 = dieu[1]
    assert [k.so for k in d2.children] == ["1", "2", "2a", "3"]
    k3 = d2.children[3]
    assert [d.so for d in k3.children] == ["a", "b", "c"]
    # dòng 'đ)' sai thứ tự vẫn nằm nguyên văn trong điểm b
    assert "đ) Dòng này không đúng thứ tự" in k3.children[1].noi_dung
    d3 = dieu[2]
    assert [k.so for k in d3.children] == ["1", "2"]
    assert "Năm 2099." in d3.children[1].noi_dung
    assert d3.duong_dan() == "Chương II > Mục 1 > Điều 3"


def test_titles_and_toplevel():
    p = _units()
    loai = [u.loai for u in p.units]
    assert loai == ["mo_dau", "chuong", "chuong", "ket", "phu_luc"]
    assert p.units[1].tieu_de == "QUY ĐỊNH CHUNG"
    assert p.units[2].children[0].tieu_de == "TRỢ CẤP THÔI VIỆC"


def test_verbatim_roundtrip():
    """Ghép các đơn vị cấp cao nhất phải ra đúng nguyên văn (bỏ dòng trống đầu/cuối)."""
    p = _units()
    original = FIX.read_text(encoding="utf-8").strip("\n")
    rebuilt = "\n".join(u.noi_dung for u in p.units)
    norm = lambda s: [l for l in s.split("\n") if l.strip()]  # noqa: E731
    assert norm(rebuilt) == norm(original)


def test_chu_thich_cuoi_van_ban_hop_nhat_khong_tach_thanh_dieu():
    from phapluat.parser import parse_text

    text = """VĂN PHÒNG QUỐC HỘI
Số: 99/VBHN-VPQH

BỘ LUẬT
MẪU

Điều 1. Phạm vi
Bộ luật này quy định mẫu.[1]
Điều 2. Hiệu lực
Bộ luật này có hiệu lực mẫu.

XÁC THỰC VĂN BẢN HỢP NHẤT
CHỦ NHIỆM

[1] Luật số 1/2099/QH99 sửa đổi một số luật có căn cứ ban hành như sau:
"Điều 218. Hiệu lực thi hành
1. Luật này có hiệu lực mẫu."
[2] Điều 80 Luật mẫu khác quy định như sau:
Điều 80. Điều khoản chuyển tiếp
Văn bản mẫu tiếp tục áp dụng.
PHỤ LỤC I
DANH MỤC MẪU
"""
    p = parse_text(text)
    dieu = [u.so for u in p.walk() if u.loai == "dieu"]
    assert dieu == ["1", "2"]
    loai = [u.loai for u in p.units]
    assert loai == ["mo_dau", "dieu", "dieu", "ket", "chu_thich", "chu_thich", "phu_luc"]
    assert "Điều 80. Điều khoản chuyển tiếp" in p.units[5].noi_dung


def test_quy_che_kem_theo_sau_noi_nhan_van_tach_dieu():
    from phapluat.parser import parse_text

    text = """ỦY BAN NHÂN DÂN TỈNH MẪU
Số: 1/2099/QĐ-UBND

QUYẾT ĐỊNH
Ban hành Quy chế mẫu

Điều 1. Ban hành kèm theo Quyết định này Quy chế mẫu.
Điều 2. Quyết định này có hiệu lực mẫu.

Nơi nhận:
- Như Điều 2;
CHỦ TỊCH

QUY CHẾ
Mẫu
Chương I
QUY ĐỊNH CHUNG
Điều 1. Phạm vi
Quy chế này quy định mẫu.
Điều 2. Đối tượng
Áp dụng mẫu.
"""
    dieu = [u for u in parse_text(text).walk() if u.loai == "dieu"]
    assert len(dieu) == 4


def test_vbhn_khoi_ky_dang_bang_va_chu_thich_trich_dieu_luat_khac():
    """Mô phỏng cấu trúc thật của 21/VBHN-VPQH: khối ký là bảng ' | XÁC THỰC...', không có Nơi nhận."""
    from phapluat.parser import parse_text

    text = """VĂN PHÒNG QUỐC HỘI
Số: 99/VBHN-VPQH | Hà Nội, ngày 12 tháng 02 năm 2099

BỘ LUẬT
MẪU

Chương I
QUY ĐỊNH CHUNG
Điều 80. Quyền mẫu[1]
1.[2] Khoản đầu mẫu.
2. Khoản hai mẫu.
a)[3] Điểm a mẫu;
b) Điểm b mẫu.
Chương II
ĐIỀU KHOẢN THI HÀNH[4]
Điều 88. Hiệu lực thi hành
Bộ luật này có hiệu lực mẫu.

 | XÁC THỰC VĂN BẢN HỢP NHẤT
CHỦ NHIỆM

[1] Điều này được sửa đổi mẫu.

[4] Điều 79 và Điều 80 của Luật mẫu khác quy định như sau:
“Điều 79. Hiệu lực thi hành
1. Luật này có hiệu lực mẫu.
Điều 80. Điều khoản chuyển tiếp
1. Chuyển tiếp mẫu.”.
Điều 87 và Điều 88 của Luật mẫu thứ ba quy định như sau:
“Điều 88. Điều khoản chuyển tiếp
1. Mẫu.”.
"""
    p = parse_text(text)
    dieu = [u for u in p.walk() if u.loai == "dieu"]
    assert [u.so for u in dieu] == ["80", "88"]
    assert [c.so for c in dieu[0].children if c.loai == "khoan"] == ["1", "2"]
    k2 = [c for c in dieu[0].children if c.loai == "khoan"][1]
    assert [c.so for c in k2.children] == ["a", "b"]
    assert "XÁC THỰC" not in dieu[1].noi_dung
    loai = [u.loai for u in p.units]
    assert loai[-3:] == ["ket", "chu_thich", "chu_thich"]


def test_chu_eth_nham_ma_van_tach_dieu_va_tim_duoc():
    """Bản Word dùng 'Ð' (U+00D0) thay 'Đ' (U+0110): vẫn tách được Điều và tìm 'dieu' khớp."""
    from phapluat.textnorm import bo_dau

    text = "BỘ LUẬT\nĐiều 316. Tội A\nNội dung A.\nÐiều 317. Tội B\nNội dung B.\nĐiều 318. Tội C\nNội dung C."
    p = parse_text(text)
    so = [u.so for u in p.walk() if u.loai == "dieu"]
    assert so == ["316", "317", "318"]
    dieu_317 = next(u for u in p.walk() if u.loai == "dieu" and u.so == "317")
    assert dieu_317.noi_dung.startswith("Điều 317.")
    assert bo_dau("Ðiều 5 ðất") == "dieu 5 dat"


def test_dong_chi_co_dieu_khong_dau_cham():
    """Hiến pháp, nghị quyết sửa đổi Hiến pháp ghi 'Điều 1' riêng một dòng, không có dấu chấm;
    'Điều 9' trong ngoặc kép (nội dung sửa đổi) không bị tách thành Điều riêng."""
    text = (
        "NGHỊ QUYẾT\nQUYẾT NGHỊ:\nĐiều 1\nSửa đổi, bổ sung như sau:\n1. Sửa đổi Điều 9 như sau:\n"
        "“Điều 9\n1. Nội dung mới.”;\nĐiều 2\n1. Nghị quyết này có hiệu lực từ ngày thông qua."
    )
    p = parse_text(text)
    dieu = [u for u in p.walk() if u.loai == "dieu"]
    assert [u.so for u in dieu] == ["1", "2"]
    assert all(u.tieu_de is None for u in dieu)
    assert "“Điều 9" in dieu[0].noi_dung
