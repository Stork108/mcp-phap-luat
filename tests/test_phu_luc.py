"""Phụ lục: tiêu đề 'Phụ lục I' viết thường sau phần ký, và nhập phụ lục từ tệp đính kèm."""

from pathlib import Path

import pytest

from phapluat import tools
from phapluat.cli import main
from phapluat.db import connect
from phapluat.parser import parse_text
from phapluat.store import GiamDieu, chuan_bi_phu_luc, nhap_phu_luc, upsert_document

LUAT = """QUỐC HỘI
Luật số: 99/2099/QH99

LUẬT
MẪU

Điều 1. Phạm vi
Danh mục ngành, nghề quy định tại Phụ lục IV ban hành kèm theo Luật này.
Phụ lục kèm theo Luật này gồm bốn phụ lục.
Điều 2. Hiệu lực thi hành
Luật này có hiệu lực mẫu.
Luật này được Quốc hội nước Cộng hòa xã hội chủ nghĩa Việt Nam khóa XV, Kỳ họp thứ 10 thông qua ngày 11 tháng 12 năm 2099.
CHỦ TỊCH QUỐC HỘI
Phụ lục I
CÁC CHẤT CẤM MẪU
(Ban hành kèm theo Luật số 99/2099/QH99)
STT | Tên chất
1 | Chất mẫu
Phụ lục IV
DANH MỤC NGÀNH, NGHỀ ĐẦU TƯ KINH DOANH CÓ ĐIỀU KIỆN
STT | Ngành, nghề
1 | Kinh doanh mẫu
"""


def test_phu_luc_viet_thuong_sau_phan_ky():
    p = parse_text(LUAT)
    pl = [u for u in p.units if u.loai == "phu_luc"]
    assert [u.so for u in pl] == ["I", "IV"]
    assert pl[1].tieu_de == "DANH MỤC NGÀNH, NGHỀ ĐẦU TƯ KINH DOANH CÓ ĐIỀU KIỆN"
    assert "Kinh doanh mẫu" in pl[1].noi_dung
    # Câu trong Điều nhắc tới phụ lục không bị tách thành phụ lục.
    assert [u.so for u in p.walk() if u.loai == "dieu"] == ["1", "2"]
    assert "Phụ lục kèm theo Luật này gồm" in p.units[1].noi_dung


def test_cau_phu_luc_trong_quy_che_sau_noi_nhan_khong_phai_tieu_de():
    text = """ỦY BAN NHÂN DÂN TỈNH MẪU
Số: 1/2099/QĐ-UBND

QUYẾT ĐỊNH
Ban hành Quy chế mẫu

Điều 1. Ban hành kèm theo Quyết định này Quy chế mẫu.
Nơi nhận:
- Như Điều 1;
CHỦ TỊCH
QUY CHẾ
Mẫu
Điều 1. Phạm vi
Phụ lục kèm theo Quy chế này gồm mẫu đơn.
Điều 2. Đối tượng
Áp dụng mẫu.
"""
    p = parse_text(text)
    assert len([u for u in p.walk() if u.loai == "dieu"]) == 3
    assert not [u for u in p.walk() if u.loai == "phu_luc"]


ND = """CHÍNH PHỦ
Số: 98/2099/NĐ-CP

NGHỊ ĐỊNH
Quy định mức lương mẫu

Điều 1. Mức lương
Mức lương theo địa bàn quy định tại Phụ lục ban hành kèm theo Nghị định này.
Điều 2. Hiệu lực
Nghị định này có hiệu lực mẫu.
TM. CHÍNH PHỦ
THỦ TƯỚNG
"""


@pytest.fixture()
def kho(tmp_path):
    c = connect(tmp_path / "t.db")
    doc_id = upsert_document(
        c,
        {
            "so_ky_hieu": "98/2099/NĐ-CP",
            "co_quan_ban_hanh": "Chính phủ",
            "loai_van_ban": "Nghị định",
            "trich_yeu": "Quy định mức lương mẫu",
            "tinh_trang_nguon": "Còn hiệu lực",
            "thieu_phu_luc": 1,
            "canh_bao": "Văn bản nhắc tới phụ lục kèm theo nhưng toàn văn trên trang không có phụ lục. "
            "Trang có tệp đính kèm chưa nhập (bản gốc hoặc phụ lục, cần xem trên trang): 98_phu_luc.docx.",
        },
        parse_text(ND),
    )
    return c, doc_id


def _docx(path: Path, dong: list[str], bang: list[list[str]] | None = None) -> str:
    from docx import Document

    d = Document()
    for x in dong:
        d.add_paragraph(x)
    if bang:
        t = d.add_table(rows=len(bang), cols=len(bang[0]))
        for i, row in enumerate(bang):
            for j, v in enumerate(row):
                t.cell(i, j).text = v
    d.save(str(path))
    return str(path)


def test_nhap_phu_luc_docx(kho, tmp_path):
    c, doc_id = kho
    tep = _docx(
        tmp_path / "pl.docx",
        ["Phụ lục", "DANH MỤC ĐỊA BÀN ÁP DỤNG MỨC LƯƠNG MẪU", "(Kèm theo Nghị định số 98/2099/NĐ-CP)"],
        [["STT", "Địa bàn"], ["1", "Vùng I mẫu"]],
    )
    ds = chuan_bi_phu_luc(c, doc_id, [tep])
    assert not ds[0].da_co and not ds[0].them_tieu_de
    # Văn bản kết thúc bằng Điều (phần ký trong Điều cuối): tiêu đề được viết hoa để tách, có ghi lại.
    assert ds[0].chu.startswith("PHỤ LỤC")
    assert any("viết hoa" in x for x in ds[0].canh_bao)
    nhap_phu_luc(c, doc_id, ds)

    doc = c.execute("SELECT * FROM documents WHERE id = ?", (doc_id,)).fetchone()
    assert doc["thieu_phu_luc"] == 0
    assert "chưa nhập" not in doc["canh_bao"] and "không có phụ lục" not in doc["canh_bao"]
    assert "Phụ lục nhập ngày" in doc["canh_bao"]
    assert c.execute("SELECT count(*) FROM units WHERE doc_id = ? AND loai = 'dieu'", (doc_id,)).fetchone()[0] == 2
    pl = c.execute("SELECT * FROM units WHERE doc_id = ? AND loai = 'phu_luc'", (doc_id,)).fetchall()
    assert len(pl) == 1 and "Vùng I mẫu" in pl[0]["noi_dung"]
    # Tìm được nội dung phụ lục và trích được theo 'Phụ lục'.
    assert "98/2099/NĐ-CP" in tools.tim_van_ban(c, "vùng I mẫu")
    assert "Vùng I mẫu" in tools.trich_dieu_khoan(c, "98/2099/NĐ-CP", muc="Phụ lục")

    # Nhập lại cùng tệp: nhận ra đã có, không ghi trùng.
    ds2 = chuan_bi_phu_luc(c, doc_id, [tep])
    assert ds2[0].da_co
    with pytest.raises(ValueError):
        nhap_phu_luc(c, doc_id, ds2)


def test_nhap_phu_luc_xlsx_khong_tieu_de(kho, tmp_path):
    from openpyxl import Workbook

    c, doc_id = kho
    wb = Workbook()
    ws = wb.active
    ws.append(["STT", "Tuyến đường", "Giá (đồng/m2)"])
    for i in range(1, 30):
        ws.append([i, f"Đường mẫu số {i}", 1500000.0 * i])
    tep = tmp_path / "Bang gia.xlsx"
    wb.save(tep)
    ds = chuan_bi_phu_luc(c, doc_id, [str(tep)])
    assert ds[0].them_tieu_de
    assert ds[0].chu.startswith("PHỤ LỤC (tệp đính kèm: Bang gia.xlsx)")
    assert "1 | Đường mẫu số 1 | 1500000" in ds[0].chu
    nhap_phu_luc(c, doc_id, ds)
    pl = c.execute("SELECT * FROM units WHERE doc_id = ? AND loai = 'phu_luc'", (doc_id,)).fetchall()
    assert len(pl) == 1 and "Đường mẫu số 29" in pl[0]["noi_dung"]


def test_nhap_phu_luc_khong_giam_dieu(kho, tmp_path):
    """Tệp mở đầu bằng 'PHỤ LỤC' nhưng phần sau lại chứa Điều không làm mất Điều của văn bản."""
    c, doc_id = kho
    tep = tmp_path / "pl.txt"
    tep.write_text("PHỤ LỤC I\nNỘI DUNG MẪU\nĐiều 5. Không phải Điều của Nghị định\n", encoding="utf-8")
    ds = chuan_bi_phu_luc(c, doc_id, [str(tep)])
    nhap_phu_luc(c, doc_id, ds)
    assert [r[0] for r in c.execute(
        "SELECT so FROM units WHERE doc_id = ? AND loai = 'dieu' ORDER BY thu_tu", (doc_id,)
    )] == ["1", "2"]
    assert GiamDieu  # lớp báo lỗi vẫn dùng chung với tach-lai


def test_lenh_nhap_phu_luc_mac_dinh_chi_xem(kho, tmp_path, capsys):
    c, doc_id = kho
    db = c.execute("PRAGMA database_list").fetchone()[2]
    c.close()
    tep = tmp_path / "pl.txt"
    tep.write_text("PHỤ LỤC\nDANH MỤC MẪU\n1 | Mẫu\n", encoding="utf-8")
    assert main(["--db", db, "nhap-phu-luc", "98/2099/NĐ-CP", str(tep)]) == 0
    assert "Chưa ghi gì" in capsys.readouterr().out
    c2 = connect(db)
    assert c2.execute("SELECT count(*) FROM units WHERE loai = 'phu_luc'").fetchone()[0] == 0
    c2.close()
    assert main(["--db", db, "nhap-phu-luc", "98/2099/NĐ-CP", str(tep), "--xac-nhan"]) == 0
    assert "ĐÃ NHẬP PHỤ LỤC" in capsys.readouterr().out
    c3 = connect(db)
    assert c3.execute("SELECT count(*) FROM units WHERE loai = 'phu_luc'").fetchone()[0] == 1


def test_phu_luc_duoc_nhac_va_thieu():
    from phapluat.phuluc import phu_luc_duoc_nhac, phu_luc_thieu

    doan = [
        "Điều 3. Mẫu tờ khai quy định tại Phụ lục I, II và Phụ lục III ban hành kèm theo Thông tư này.",
        "Điều 4. Danh mục tại Phụ lục V đến VII kèm theo Thông tư này.",
        "Điều 5. Thực hiện theo Phụ lục II ban hành kèm theo Nghị định số 123/2020/NĐ-CP.",  # văn bản khác
        "Điều 6. Biểu mức thu tại Phụ lục kèm theo Nghị quyết này.",
    ]
    nhac = phu_luc_duoc_nhac(doan)
    assert nhac == ["I", "II", "III", "V", "VI", "VII", ""]
    assert phu_luc_thieu(nhac, ["I", "III"]) == ["Phụ lục II", "Phụ lục V", "Phụ lục VI", "Phụ lục VII"]
    assert phu_luc_thieu(["01", "02"], ["1"]) == ["Phụ lục 02"]
    assert phu_luc_thieu([""], []) == ["Phụ lục (không đánh số)"]
    # Có phụ lục không số (nhập từ tệp không tiêu đề): không suy được nhãn nào thiếu.
    assert phu_luc_thieu(["I", "II"], [None]) == []


def test_mcp_bao_ten_phu_luc_thieu(tmp_path):
    c = connect(tmp_path / "t.db")
    upsert_document(
        c,
        {"so_ky_hieu": "98/2099/NĐ-CP", "co_quan_ban_hanh": "Chính phủ", "loai_van_ban": "Nghị định",
         "trich_yeu": "Quy định mức lương mẫu", "url_goc": "https://vbpl.vn/van-ban/chi-tiet/mau--1",
         "canh_bao": "Văn bản nhắc tới phụ lục kèm theo nhưng toàn văn trên trang không có phụ lục."},
        parse_text(ND.replace("tại Phụ lục ban hành", "tại Phụ lục I và Phụ lục II ban hành")),
    )
    doc = c.execute("SELECT * FROM documents").fetchone()
    assert doc["thieu_phu_luc"] == 1
    assert "không có phụ lục" not in doc["canh_bao"]
    the = tools.trich_dieu_khoan(c, "98/2099/NĐ-CP", dieu="1")
    assert "Phụ lục chưa có trong bản đang lưu: Phụ lục I, Phụ lục II của văn bản 98/2099/NĐ-CP" in the
    kq = tools.trich_dieu_khoan(c, "98/2099/NĐ-CP", muc="Phụ lục II")
    assert "Phụ lục II của văn bản 98/2099/NĐ-CP chưa có trong bản đang lưu" in kq
    assert "https://vbpl.vn/van-ban/chi-tiet/mau--1" in kq


def test_phu_luc_vbhn_truoc_khoi_xac_thuc_va_dong_ky_trong_dieu():
    vbhn = """VĂN BẢN HỢP NHẤT
Số: 9/2099/VBHN-VPQH

LUẬT
MẪU

Điều 1. Phạm vi
Danh mục tại Phụ lục I và Phụ lục IV ban hành kèm theo Luật này.
Điều 2. Hiệu lực
Chính phủ quy định chi tiết Điều này.
Phụ lục I
CÁC CHẤT CẤM MẪU
(Ban hành kèm theo Luật số 99/2099/QH99)
1 | Chất mẫu
Phụ lục IV[5]
DANH MỤC NGÀNH, NGHỀ MẪU
1 | Ngành mẫu
XÁC THỰC VĂN BẢN HỢP NHẤT
CHỦ NHIỆM
[5] Phụ lục này được thay thế mẫu.
"""
    p = parse_text(vbhn)
    pl = [u for u in p.units if u.loai == "phu_luc"]
    assert [(u.so, u.tieu_de) for u in pl] == [("I", "CÁC CHẤT CẤM MẪU"), ("IV", "DANH MỤC NGÀNH, NGHỀ MẪU")]
    assert "XÁC THỰC" not in pl[1].noi_dung
    assert [u.loai for u in p.units][-2:] == ["ket", "chu_thich"]

    tt = """BỘ TÀI CHÍNH
Số: 9/2099/TT-BTC

THÔNG TƯ
Mẫu

Điều 1. Phạm vi
Nhóm hàng hóa tại Phụ lục I kèm theo Thông tư này.
Điều 2. Hiệu lực
Thông tư này có hiệu lực mẫu./.
KT. BỘ TRƯỞNG
THỨ TRƯỞNG
(Đã ký)
Nguyễn Văn A
Phụ lục I
NHÓM HÀNG HÓA MẪU
1 | Hàng mẫu
"""
    p = parse_text(tt)
    assert [u.so for u in p.units if u.loai == "phu_luc"] == ["I"]
    assert [u.so for u in p.walk() if u.loai == "dieu"] == ["1", "2"]


def test_phu_luc_trong_ngoac_kep_va_dinh_kem():
    from phapluat.phuluc import cap_nhat_meta, phu_luc_duoc_nhac

    # Đính chính, sửa đổi: lời trích trong ngoặc kép nói về phụ lục của văn bản khác.
    dinh_chinh = ["Điều 1. Đính chính khoản 2 Điều 5 như sau: “2. Thay mẫu số 01 bằng mẫu số 01 Phụ lục I "
                  "ban hành kèm theo Thông tư này.”"]
    assert phu_luc_duoc_nhac(dinh_chinh) == []
    # Quyết định công bố thủ tục hành chính: 'chi tiết theo phụ lục đính kèm'.
    assert phu_luc_duoc_nhac(["Điều 1. Công bố 01 thủ tục. Chi tiết theo phụ lục đính kèm."]) == [""]
    # Không có câu nhắc phụ lục của chính văn bản: bỏ cờ đoán lúc thu thập, giữ cảnh báo khác.
    meta = {"so_ky_hieu": "1/VBHN-X", "thieu_phu_luc": 1, "canh_bao": "Khác. Văn bản nhắc tới phụ lục kèm theo "
            "nhưng toàn văn trên trang không có phụ lục."}
    m = cap_nhat_meta(meta, [], [])
    assert m["thieu_phu_luc"] == 0 and m["canh_bao"] == "Khác."
