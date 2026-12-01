from datetime import date
from pathlib import Path

import pytest

from phapluat import tools
from phapluat.cli import nhap_tep
from phapluat.db import connect
from phapluat.parser import parse_text
from phapluat.store import add_relation, upsert_document

FIX = Path(__file__).parent / "fixtures" / "mau_nghi_dinh.txt"

LOCAL = """ỦY BAN NHÂN DÂN TỈNH {tinh}
Số: 01/2099/QĐ-UBND

QUYẾT ĐỊNH
Quy định mẫu của tỉnh {tinh}

Điều 1. Nội dung
Áp dụng trên địa bàn tỉnh {tinh}.
"""


@pytest.fixture()
def conn(tmp_path):
    c = connect(tmp_path / "t.db")
    nhap_tep(c, str(FIX), {"tinh_trang_nguon": "Còn hiệu lực", "nguon": "kiem-thu", "linh_vuc": "Lao động"})
    for tinh, goc in (("Bình Dương", "Bình Dương"), ("Đồng Nai", "Đồng Nai")):
        upsert_document(
            c,
            {
                "so_ky_hieu": "01/2099/QĐ-UBND",
                "co_quan_ban_hanh": f"Ủy ban nhân dân tỉnh {tinh}",
                "loai_van_ban": "Quyết định",
                "trich_yeu": f"Quy định mẫu của tỉnh {tinh}",
                "tinh_ban_hanh_goc": goc,
                "tinh_hien_nay": "TP. Hồ Chí Minh" if tinh == "Bình Dương" else "Đồng Nai",
                "ngay_hieu_luc": "2099-01-01",
                "tinh_trang_nguon": "Còn hiệu lực",
            },
            parse_text(LOCAL.format(tinh=tinh)),
        )
    # Văn bản sửa đổi khoản 2 Điều 3 của nghị định mẫu
    amend = upsert_document(
        c,
        {
            "so_ky_hieu": "1000/2099/NĐ-CP",
            "co_quan_ban_hanh": "Chính phủ",
            "loai_van_ban": "Nghị định",
            "trich_yeu": "Sửa đổi nghị định mẫu",
            "ngay_hieu_luc": "2099-06-01",
            "tinh_trang_nguon": "Còn hiệu lực",
        },
        parse_text("Điều 1. Sửa đổi khoản 2 Điều 3\nNội dung sửa đổi."),
    )
    add_relation(c, amend, "sua_doi", "999/2099/NĐ-CP", None, "Điều 1", "khoản 2 Điều 3")
    yield c
    c.close()


def test_status_uses_dates(conn, monkeypatch):
    # Năm 2099 chưa đến: nguồn ghi 'Còn hiệu lực' nhưng ngày hiệu lực chưa tới -> Cần kiểm tra
    out = tools.kiem_tra_hieu_luc(conn, ["999/2099/NĐ-CP"])
    assert "Tình trạng hiệu lực: Cần kiểm tra" in out
    assert "sửa đổi, bổ sung (khoản 2 Điều 3): 1000/2099/NĐ-CP" in out


def test_search_accent_insensitive(conn):
    out = tools.tim_van_ban(conn, "tro cap thoi viec", bao_gom_het_hieu_luc=True)
    assert "999/2099/NĐ-CP" in out
    assert "Điều 3" in out
    assert "Trích:" in out


def test_exact_number_only(conn):
    assert "Không tìm thấy" in tools.tim_van_ban(conn, "998/2099/NĐ-CP")
    assert "Không tìm thấy" in tools.xem_muc_luc(conn, "998/2099/NĐ-CP")


def test_duplicate_number_lists_both(conn):
    out = tools.xem_muc_luc(conn, "01/2099/QĐ-UBND")
    assert "Có 2 văn bản khớp" in out
    assert "Bình Dương" in out and "Đồng Nai" in out
    one = tools.xem_muc_luc(conn, "01/2099/QĐ-UBND", co_quan="Đồng Nai")
    assert "Có 2" not in one and "Đồng Nai" in one


def test_local_merger_note(conn):
    out = tools.xem_muc_luc(conn, "01/2099/QĐ-UBND", co_quan="Bình Dương")
    assert "Văn bản của tỉnh Bình Dương trước sắp xếp; nay thuộc TP. Hồ Chí Minh." in out


def test_quote_article_verbatim_with_warning(conn):
    out = tools.trich_dieu_khoan(conn, "999/2099/NĐ-CP", "3", khoan="2")
    assert "2. Mỗi năm làm việc được trợ cấp một nửa tháng tiền lương." in out
    assert "CẢNH BÁO" in out and "1000/2099/NĐ-CP" in out
    out = tools.trich_dieu_khoan(conn, "999/2099/NĐ-CP", "2", khoan="3", diem="b")
    assert out.rstrip().endswith("đ) Dòng này không đúng thứ tự nên không được nhận là điểm.")
    assert "không có khoản 9" in tools.trich_dieu_khoan(conn, "999/2099/NĐ-CP", "2", khoan="9")


def test_toc_and_fulltext(conn):
    toc = tools.xem_muc_luc(conn, "999/2099/NĐ-CP")
    assert "Mục lục (4 điều)" in toc and "Chương II: TRỢ CẤP" in toc
    full = tools.lay_toan_van(conn, "999/2099/NĐ-CP")
    assert "trang 1/1" in full and "PHỤ LỤC I" in full


def test_compliance_and_related(conn):
    out = tools.tra_cuu_tuan_thu(conn, "người lao động làm 12 tháng có được trợ cấp thôi việc không")
    # Văn bản 2099 chưa có hiệu lực -> vẫn trả về vì tình trạng 'Cần kiểm tra', không phải 'Chưa có hiệu lực'
    assert "Điều 3" in out
    rel = tools.van_ban_lien_quan(conn, "999/2099/NĐ-CP")
    assert "1000/2099/NĐ-CP" in rel


def test_status_logic():
    from phapluat.status import tinh_trang

    d = {"tinh_trang_nguon": "Còn hiệu lực", "ngay_hieu_luc": "2020-01-01"}
    assert tinh_trang(d, date(2026, 1, 1)) == ("Còn hiệu lực", None)
    d = {"tinh_trang_nguon": "Còn hiệu lực", "ngay_hieu_luc": "2020-01-01", "ngay_het_hieu_luc": "2025-07-01"}
    assert tinh_trang(d, date(2026, 1, 1))[0] == "Cần kiểm tra"
    d = {"tinh_trang_nguon": "Hết hiệu lực toàn bộ", "ngay_het_hieu_luc": "2025-07-01"}
    assert tinh_trang(d, date(2026, 1, 1))[0] == "Hết hiệu lực toàn bộ"
    assert tinh_trang({}, date(2026, 1, 1))[0] == "Cần kiểm tra"


def test_pham_vi_trung_uong_va_dia_phuong(conn):
    # Mặc định không nêu tỉnh: chỉ văn bản trung ương, kèm nhắc có văn bản địa phương khớp.
    out = tools.tim_van_ban(conn, "quy dinh mau", bao_gom_het_hieu_luc=True)
    assert "01/2099/QĐ-UBND" not in out
    assert "2 văn bản địa phương khớp" in out
    # Nêu tỉnh (cũ hoặc mới): thêm văn bản của đúng tỉnh đó.
    out = tools.tim_van_ban(conn, "quy dinh mau", tinh="Bình Dương", bao_gom_het_hieu_luc=True)
    assert "tỉnh Bình Dương" in out and "tỉnh Đồng Nai" not in out
    out = tools.tim_van_ban(conn, "quy dinh mau", tinh="Hồ Chí Minh", bao_gom_het_hieu_luc=True)
    assert "tỉnh Bình Dương" in out and "tỉnh Đồng Nai" not in out
    out = tools.tim_van_ban(conn, "quy dinh mau", pham_vi="dia_phuong", bao_gom_het_hieu_luc=True)
    assert "tỉnh Bình Dương" in out and "tỉnh Đồng Nai" in out
    out = tools.tim_van_ban(conn, "quy dinh mau", pham_vi="dia_phuong", tinh="Đồng Nai", bao_gom_het_hieu_luc=True)
    assert "tỉnh Đồng Nai" in out and "tỉnh Bình Dương" not in out and "999/2099/NĐ-CP" not in out
    # Tìm theo số ký hiệu: mọi phạm vi.
    assert "Đồng Nai" in tools.tim_van_ban(conn, "01/2099/QĐ-UBND")
    out = tools.tra_cuu_tuan_thu(conn, "áp dụng trên địa bàn tỉnh")
    assert "QĐ-UBND" not in out
    assert "QĐ-UBND" in tools.tra_cuu_tuan_thu(conn, "áp dụng trên địa bàn tỉnh", tinh="Đồng Nai")
    with pytest.raises(ValueError):
        tools.tim_van_ban(conn, "quy dinh mau", pham_vi="sai")


def test_noi_quan_he_so_dia_phuong_trung_theo_tinh(tmp_path):
    c = connect(tmp_path / "q.db")
    ids = {}
    for tinh in ("Đồng Nai", "Hồ Chí Minh"):
        ids[tinh] = upsert_document(
            c,
            {"so_ky_hieu": "28/2025/NQ-HĐND", "co_quan_ban_hanh": f"HĐND {tinh}", "tinh_hien_nay": tinh},
            parse_text("Điều 1. Bảng giá đất."),
        )
    src = upsert_document(
        c,
        {"so_ky_hieu": "30/2026/NQ-HĐND", "co_quan_ban_hanh": "HĐND Thành phố Đồng Nai", "tinh_hien_nay": "Đồng Nai"},
        parse_text("Điều 1. Sửa đổi."),
    )
    add_relation(c, src, "sua_doi", "28/2025/NQ-HĐND")
    assert c.execute("SELECT dst_doc_id FROM relations").fetchone()[0] == ids["Đồng Nai"]
    # Văn bản trung ương nhắc số trùng: không tự chọn.
    tw = upsert_document(c, {"so_ky_hieu": "1/2099/NĐ-CP", "co_quan_ban_hanh": "Chính phủ"}, parse_text("Điều 1. X."))
    add_relation(c, tw, "can_cu", "28/2025/NQ-HĐND")
    assert c.execute("SELECT dst_doc_id FROM relations WHERE src_doc_id = ?", (tw,)).fetchone()[0] is None


def test_xoa_van_ban(conn):
    from phapluat.store import delete_document, find_documents

    rows = find_documents(conn, "01/2099/QĐ-UBND", "Đồng Nai")
    assert len(rows) == 1
    delete_document(conn, rows[0]["id"], "bảng giá đất cũ")
    assert len(find_documents(conn, "01/2099/QĐ-UBND")) == 1
    assert "Đồng Nai" not in tools.tim_van_ban(conn, "quy dinh mau", pham_vi="tat_ca", bao_gom_het_hieu_luc=True)
    assert conn.execute("SELECT count(*) FROM changelog WHERE su_kien = 'xoa'").fetchone()[0] == 1


def test_hoi_tinh_cu_ra_van_ban_tinh_moi_sau_sap_xep(conn):
    upsert_document(
        conn,
        {
            "so_ky_hieu": "87/2099/NQ-HĐND",
            "co_quan_ban_hanh": "HĐND Thành phố Hồ Chí Minh",
            "trich_yeu": "Quy định mẫu bảng giá đất",
            "tinh_ban_hanh_goc": "Hồ Chí Minh",
            "tinh_hien_nay": "Hồ Chí Minh",
            "ngay_ban_hanh": "2025-12-01",
            "tinh_trang_nguon": "Còn hiệu lực",
        },
        parse_text("Điều 1. Quy định mẫu bảng giá đất trên địa bàn Thành phố."),
    )
    upsert_document(
        conn,
        {
            "so_ky_hieu": "01/2020/NQ-HĐND",
            "co_quan_ban_hanh": "HĐND Thành phố Hồ Chí Minh",
            "trich_yeu": "Quy định mẫu cũ của Thành phố",
            "tinh_ban_hanh_goc": "Hồ Chí Minh",
            "tinh_hien_nay": "Hồ Chí Minh",
            "ngay_ban_hanh": "2020-01-15",
            "tinh_trang_nguon": "Còn hiệu lực",
        },
        parse_text("Điều 1. Quy định mẫu cũ."),
    )
    out = tools.tim_van_ban(conn, "quy dinh mau", tinh="Bình Dương", bao_gom_het_hieu_luc=True)
    assert "87/2099/NQ-HĐND" in out  # văn bản TP.HCM sau sắp xếp áp dụng cho địa bàn Bình Dương cũ
    assert "01/2020/NQ-HĐND" not in out  # văn bản TP.HCM cũ chỉ áp dụng địa bàn TP.HCM cũ
    assert "tỉnh Bình Dương" in out and "tỉnh Đồng Nai" not in out


def test_tu_viet_tat_trong_tim_kiem(conn):
    q = tools._fts_query("NLĐ nghỉ việc", mode="or")
    assert '("nld" OR "nguoi lao dong")' in q
    # cụm đầy đủ cũng tìm cả dạng viết tắt
    assert '"hdld" OR "hop dong lao dong"' in tools._fts_query("chấm dứt hợp đồng lao động", mode="or")
    out = tools.tra_cuu_tuan_thu(conn, "NSDLĐ trả trợ cấp thôi việc cho NLĐ")
    assert out.splitlines()[2].startswith("### 999/2099/NĐ-CP")
    assert "Điều 3" in out.split("###")[1]
    assert "999/2099/NĐ-CP" in tools.tim_van_ban(conn, "HĐLĐ mẫu")


def test_van_ban_khong_chia_dieu_tach_theo_de_muc(tmp_path):
    c = connect(tmp_path / "hd.db")
    nhap_tep(c, str(Path(__file__).parent / "fixtures" / "mau_huong_dan.txt"),
             {"tinh_trang_nguon": "Còn hiệu lực", "nguon": "kiem-thu"})
    ml = tools.xem_muc_luc(c, "99/HD-VKSTC")
    assert "Mục I: NHỮNG VẤN ĐỀ CHUNG" in ml and "Mục II: NỘI DUNG CỤ THỂ" in ml and "Mục 2.1" in ml
    out = tools.trich_dieu_khoan(c, "99/HD-VKSTC", muc="II > 1")
    assert "Trong 3 ngày làm việc" in out and "Bảo đảm" not in out
    out = tools.trich_dieu_khoan(c, "99/HD-VKSTC", muc="2.2")
    assert "Thời hạn nghiên cứu là 10 ngày" in out and "b) Đối với vụ việc phức tạp" in out
    assert "Có 2 đề mục" in tools.trich_dieu_khoan(c, "99/HD-VKSTC", muc="2.1")
    assert "Kiểm tra căn cứ pháp lý" in tools.trich_dieu_khoan(c, "99/HD-VKSTC", muc="II.2.1")
    out = tools.trich_dieu_khoan(c, "99/HD-VKSTC", muc="II > 2.1")
    assert "Kiểm tra căn cứ pháp lý" in out and "Nơi nhận" not in out
    # mục II giữ nguyên văn cả các mục con; dòng "Năm 2099" không bị nhận là đề mục
    assert "Năm 2099 có 10 vụ việc mẫu." in tools.trich_dieu_khoan(c, "99/HD-VKSTC", muc="II")
    out = tools.tra_cuu_tuan_thu(c, "thời hạn nghiên cứu hồ sơ")
    assert "99/HD-VKSTC" in out and "– Mục I" in out
    # chỉ mục tìm kiếm chỉ có đề mục cấp cao nhất, không trùng lặp
    assert "Mục 2.2" not in "".join(l for l in out.splitlines() if l.startswith("###"))


def test_bieu_mau_sau_phan_ky_la_mau_khong_phai_phan_ket(tmp_path):
    c = connect(tmp_path / "nq.db")
    nhap_tep(c, str(Path(__file__).parent / "fixtures" / "mau_nghi_quyet_bieu_mau.txt"),
             {"tinh_trang_nguon": "Còn hiệu lực", "nguon": "kiem-thu"})
    loai = [r[0] for r in c.execute("SELECT loai FROM units WHERE parent_id IS NULL ORDER BY thu_tu")]
    assert loai.count("mau") == 4 and loai.count("ket") == 1
    assert c.execute("SELECT count(*) FROM units WHERE loai='dieu'").fetchone()[0] == 2
    ket = c.execute("SELECT noi_dung FROM units WHERE loai='ket'").fetchone()[0]
    assert "Mẫu số" not in ket
    ml = tools.xem_muc_luc(c, "99/2099/NQ-HĐTP")
    assert "Mẫu số 01-DS" in ml and "Mẫu số 02-DS" in ml
    out = tools.trich_dieu_khoan(c, "99/2099/NQ-HĐTP", muc="Mẫu số 02-DS")
    assert "THÔNG BÁO THỤ LÝ MẪU" in out and "ĐƠN KHỞI KIỆN" not in out
    assert "999" not in tools.trich_dieu_khoan(c, "99/2099/NQ-HĐTP", "1")
    assert "Ban hành kèm theo Nghị quyết này" in tools.trich_dieu_khoan(c, "99/2099/NQ-HĐTP", "1")
    assert "Mẫu số 01-DS" in tools.tra_cuu_tuan_thu(c, "đơn khởi kiện")


def test_tach_lai_tu_nguyen_van_da_luu(tmp_path):
    from phapluat.parser import parse_text
    from phapluat.store import can_tach_lai, tach_lai

    c = connect(tmp_path / "tl.db")
    for ten in ("mau_huong_dan.txt", "mau_nghi_quyet_bieu_mau.txt"):
        text = (Path(__file__).parent / "fixtures" / ten).read_text(encoding="utf-8")
        p = parse_text(text)
        # giả lập kho cũ: bỏ đơn vị đề mục, mẫu (gộp vào khối như bộ tách cũ)
        from phapluat.parser import Unit
        cu = Unit("mo_dau", None, None, lines=text.split("\n"))
        p.units = [cu]
        upsert_document(c, {"so_ky_hieu": p.header["so_ky_hieu"], "co_quan_ban_hanh": "X", "trich_yeu": "t"}, p)
    assert len(can_tach_lai(c)) == 2
    for d in can_tach_lai(c):
        tach_lai(c, d["id"])
    assert can_tach_lai(c) == []
    assert "Kiểm tra căn cứ pháp lý" in tools.trich_dieu_khoan(c, "99/HD-VKSTC", muc="II > 2.1")
    assert "THÔNG BÁO THỤ LÝ" in tools.trich_dieu_khoan(c, "99/2099/NQ-HĐTP", muc="Mẫu số 02-DS")


def test_tra_cuu_gop_noi_dung_trung_va_ha_diem_dieu_chung(tmp_path):
    c = connect(tmp_path / "g.db")
    goc = (
        "QUỐC HỘI\nSố: 9/2099/QH99\n\nLUẬT\nMẪU\n\nĐiều 1. Phạm vi điều chỉnh\n"
        "Luật này quy định về đóng bảo hiểm mẫu.\n"
        "Điều 2. Mức đóng bảo hiểm mẫu\nMức đóng bảo hiểm mẫu bằng 8% tiền lương.\n"
    )
    hn = goc.replace("Số: 9/2099/QH99", "Số: 9/VBHN-VPQH").replace("8% tiền lương.", "8% tiền lương.[1]")
    for so, t in (("9/2099/QH99", goc), ("9/VBHN-VPQH", hn)):
        upsert_document(c, {"so_ky_hieu": so, "co_quan_ban_hanh": "Quốc hội", "trich_yeu": "Luật mẫu",
                            "tinh_trang_nguon": "Còn hiệu lực", "ngay_hieu_luc": "2099-01-01"}, parse_text(t))
    out = tools.tra_cuu_tuan_thu(c, "mức đóng bảo hiểm mẫu")
    tieu_de = [l for l in out.splitlines() if l.startswith("### ")]
    assert "Điều 2" in tieu_de[0]
    assert sum("Điều 2" in l for l in tieu_de) == 1
    assert "Cùng nội dung tại:" in out


def test_chi_xem_khong_sua_tep_kho(tmp_path):
    import hashlib

    from phapluat.cli import main

    db = tmp_path / "k.db"
    c = connect(db)
    nhap_tep(c, str(FIX), {"tinh_trang_nguon": "Còn hiệu lực", "nguon": "kiem-thu"})
    c.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    c.execute("PRAGMA journal_mode = DELETE")
    c.close()
    truoc = hashlib.sha256(db.read_bytes()).hexdigest()
    for lenh in (["cap-nhat-hieu-luc", "--chi-xem"], ["tach-lai"], ["thong-ke"], ["xoa", "999/2099/NĐ-CP"]):
        main(["--db", str(db), *lenh])
    assert hashlib.sha256(db.read_bytes()).hexdigest() == truoc
    assert not Path(str(db) + "-wal").exists()


def test_tach_lai_khong_ghi_khi_giam_dieu(tmp_path):
    from phapluat.store import GiamDieu, tach_lai

    c = connect(tmp_path / "gd.db")
    p = parse_text("CHÍNH PHỦ\nSố: 5/2099/NĐ-CP\n\nNGHỊ ĐỊNH\nMẪU\n\nĐiều 1. Mẫu\nNội dung.\n")
    from phapluat.parser import Unit
    # giả lập kho cũ có thêm một Điều sai
    p.units.append(Unit("dieu", "2", "Sai", lines=["Điều 2 sai"]))
    doc_id = upsert_document(c, {"so_ky_hieu": "5/2099/NĐ-CP", "co_quan_ban_hanh": "X", "trich_yeu": "t"}, p)
    with pytest.raises(GiamDieu):
        tach_lai(c, doc_id)
    assert c.execute("SELECT count(*) FROM units WHERE loai='dieu'").fetchone()[0] == 2
    tach_lai(c, doc_id, cho_phep_giam=True)
    assert c.execute("SELECT count(*) FROM units WHERE loai='dieu'").fetchone()[0] == 1
