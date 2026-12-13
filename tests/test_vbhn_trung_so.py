"""Văn bản hợp nhất cùng số khác năm (số VBHN được đánh lại mỗi năm) phải được lưu riêng.

Văn bản mẫu hư cấu, số hiệu và nội dung không phải văn bản thật.
"""

import sqlite3

import pytest

from phapluat import tools
from phapluat.db import connect
from phapluat.parser import parse_text
from phapluat.store import TrungSoKhongRoNam, add_relation, find_documents, tach_lai, upsert_document
from phapluat.textnorm import nam_khoa, so_co_nam, tach_nam_khoi_so

SO = "113/VBHN-VPQH"


def _vbhn(trich_yeu: str, ngay: str | None, noi_dung: str) -> dict:
    meta = {
        "so_ky_hieu": SO,
        "co_quan_ban_hanh": "Văn phòng Quốc hội",
        "loai_van_ban": "Văn bản hợp nhất",
        "trich_yeu": trich_yeu,
        "tinh_trang_nguon": "Còn hiệu lực",
    }
    if ngay:
        meta["ngay_ban_hanh"] = ngay
    return meta


@pytest.fixture()
def conn(tmp_path):
    c = connect(tmp_path / "t.db")
    upsert_document(c, _vbhn("Luật Mẫu thuế", "2099-03-10", ""), parse_text("Điều 1. Thuế mẫu\nNội dung thuế."))
    upsert_document(c, _vbhn("Luật Mẫu thương mại", "2098-08-27", ""),
                    parse_text("Điều 1. Thương mại mẫu\nNội dung thương mại."))
    yield c
    c.close()


def test_nam_trong_so():
    assert so_co_nam("59/2020/QH14") and so_co_nam("142/2026/VBHN-LQ-VPQH")
    assert not so_co_nam(SO) and not so_co_nam("2025/QĐ-UBND")
    assert nam_khoa(SO, "2025-08-27") == "2025"
    assert nam_khoa("59/2020/QH14", "2020-06-17") == ""
    for q in (f"{SO} năm 2025", f"{SO} (2025)", f"{SO}, 2025", f"Số {SO} ngày 27/8/2025",
              f"{SO} ngày 27 tháng 8 năm 2025"):
        assert tach_nam_khoi_so(q) == (SO, "2025"), q
    assert tach_nam_khoi_so(SO) == (SO, None)
    assert tach_nam_khoi_so("luật doanh nghiệp 2020") == ("luật doanh nghiệp 2020", None)


def test_cung_so_khac_nam_luu_rieng(conn):
    rows = find_documents(conn, SO)
    assert [r["trich_yeu"] for r in rows] == ["Luật Mẫu thuế", "Luật Mẫu thương mại"]  # mới nhất trước
    assert {r["nam_khoa"] for r in rows} == {"2099", "2098"}
    # Nạp lại bản 2098 thì cập nhật đúng bản đó, không đụng bản 2099.
    upsert_document(conn, _vbhn("Luật Mẫu thương mại", "2098-08-27", ""),
                    parse_text("Điều 1. Thương mại mẫu\nNội dung mới."))
    assert conn.execute("SELECT count(*) FROM documents").fetchone()[0] == 2
    assert "Nội dung thuế" in tools.lay_toan_van(conn, f"{SO} năm 2099")
    assert "Nội dung mới" in tools.lay_toan_van(conn, f"{SO} năm 2098")


def test_tra_cuu_theo_nam(conn):
    assert [r["trich_yeu"] for r in find_documents(conn, f"{SO} (2098)")] == ["Luật Mẫu thương mại"]
    assert find_documents(conn, f"{SO} năm 2097") == []
    # Không ghi năm: công cụ cần chọn một văn bản thì liệt kê kèm ngày ban hành và gợi ý ghi năm.
    kq = tools.xem_muc_luc(conn, SO)
    assert "Có 2 văn bản" in kq and "10/03/2099" in kq and f"'{SO} năm 2099'" in kq
    # Tìm và kiểm tra hiệu lực theo số trả về cả hai, kèm gợi ý.
    kq = tools.tim_van_ban(conn, SO)
    assert "Luật Mẫu thuế" in kq and "Luật Mẫu thương mại" in kq and "ghi kèm năm" in kq.lower()
    kq = tools.kiem_tra_hieu_luc(conn, [SO, f"{SO} năm 2098"])
    assert kq.count("Luật Mẫu thương mại") == 2 and kq.count("Luật Mẫu thuế") == 1


def test_thieu_ngay_ban_hanh_khong_ghi_de(conn):
    with pytest.raises(TrungSoKhongRoNam):
        upsert_document(conn, _vbhn("Luật Mẫu khác", None, ""), parse_text("Điều 1. X\nY."))
    # Thiếu ngày ban hành, trích yếu không khớp bản nào: báo lỗi, kho không đổi.
    assert conn.execute("SELECT count(*) FROM documents").fetchone()[0] == 2


def test_ban_ghi_thieu_nam_duoc_bo_sung_khi_trung_trich_yeu(tmp_path):
    c = connect(tmp_path / "t.db")
    upsert_document(c, _vbhn("Luật Mẫu", None, ""), parse_text("Điều 1. A\nB."))
    upsert_document(c, _vbhn("Luật Mẫu", "2099-01-02", ""), parse_text("Điều 1. A\nC."))
    rows = c.execute("SELECT nam_khoa, ngay_ban_hanh FROM documents").fetchall()
    assert [tuple(r) for r in rows] == [("2099", "2099-01-02")]
    # Trích yếu khác: là văn bản khác, thêm mới.
    upsert_document(c, _vbhn("Luật Mẫu khác", "2098-01-02", ""), parse_text("Điều 1. A\nD."))
    assert c.execute("SELECT count(*) FROM documents").fetchone()[0] == 2


def test_tach_lai_giu_dung_ban(conn):
    doc_id = find_documents(conn, f"{SO} năm 2098")[0]["id"]
    tach_lai(conn, doc_id)
    assert conn.execute("SELECT count(*) FROM documents").fetchone()[0] == 2
    assert find_documents(conn, f"{SO} năm 2098")[0]["id"] == doc_id


def test_quan_he_toi_so_vbhn(conn):
    src = upsert_document(conn, {"so_ky_hieu": "1/2099/NĐ-CP", "co_quan_ban_hanh": "Chính phủ"},
                          parse_text("Điều 1. X."))
    add_relation(conn, src, "can_cu", SO)  # không rõ năm: không nối
    add_relation(conn, src, "can_cu", f"{SO} năm 2098")
    add_relation(conn, src, "huong_dan", SO, ghi_chu=f"theo Văn bản hợp nhất số {SO} ngày 10 tháng 3 năm 2099")
    nam = {
        r["loai_quan_he"] + (r["dst_so_ky_hieu"][-4:] if "năm" in r["dst_so_ky_hieu"] else ""):
        (r["ngay_ban_hanh"] or "")[:4] or None
        for r in conn.execute(
            "SELECT r.loai_quan_he, r.dst_so_ky_hieu, d.ngay_ban_hanh FROM relations r "
            "LEFT JOIN documents d ON d.id = r.dst_doc_id WHERE r.src_doc_id = ?", (src,)
        )
    }
    assert nam == {"can_cu": None, "can_cu2098": "2098", "huong_dan": "2099"}


def test_them_ban_cung_so_noi_lai_quan_he(tmp_path):
    c = connect(tmp_path / "t.db")
    upsert_document(c, _vbhn("Luật Mẫu thuế", "2099-03-10", ""), parse_text("Điều 1. A\nB."))
    src = upsert_document(c, {"so_ky_hieu": "1/2099/NĐ-CP", "co_quan_ban_hanh": "Chính phủ"},
                          parse_text("Điều 1. X."))
    add_relation(c, src, "can_cu", SO)
    assert c.execute("SELECT dst_doc_id FROM relations").fetchone()[0] is not None  # chỉ có một bản: nối
    upsert_document(c, _vbhn("Luật Mẫu thương mại", "2098-08-27", ""), parse_text("Điều 1. A\nC."))
    assert c.execute("SELECT dst_doc_id FROM relations").fetchone()[0] is None  # nay có hai bản: bỏ nối


KHO_CU = """
CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE documents (
    id INTEGER PRIMARY KEY, so_ky_hieu TEXT NOT NULL, so_ky_hieu_norm TEXT NOT NULL, loai_van_ban TEXT,
    co_quan_ban_hanh TEXT NOT NULL DEFAULT '', co_quan_norm TEXT NOT NULL DEFAULT '', tinh_ban_hanh_goc TEXT,
    tinh_hien_nay TEXT, pham_vi_ap_dung TEXT, trich_yeu TEXT, trich_yeu_norm TEXT, ngay_ban_hanh TEXT,
    ngay_hieu_luc TEXT, ngay_het_hieu_luc TEXT, tinh_trang_nguon TEXT, ngay_kiem_tra TEXT, linh_vuc TEXT,
    la_hop_nhat INTEGER NOT NULL DEFAULT 0, nguon TEXT, url_goc TEXT, ngay_thu_thap TEXT, canh_bao TEXT,
    thieu_phu_luc INTEGER NOT NULL DEFAULT 0, UNIQUE (so_ky_hieu_norm, co_quan_norm)
);
CREATE TABLE units (id INTEGER PRIMARY KEY, doc_id INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    parent_id INTEGER REFERENCES units(id) ON DELETE CASCADE, loai TEXT NOT NULL, so TEXT, tieu_de TEXT,
    noi_dung TEXT NOT NULL, thu_tu INTEGER NOT NULL, duong_dan TEXT NOT NULL);
CREATE TABLE relations (id INTEGER PRIMARY KEY, src_doc_id INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    loai_quan_he TEXT NOT NULL, dst_so_ky_hieu TEXT NOT NULL, dst_co_quan TEXT,
    dst_doc_id INTEGER REFERENCES documents(id) ON DELETE SET NULL, src_vi_tri TEXT, dst_vi_tri TEXT, ghi_chu TEXT);
INSERT INTO meta VALUES ('schema_version', '1');
INSERT INTO documents (id, so_ky_hieu, so_ky_hieu_norm, co_quan_ban_hanh, co_quan_norm, trich_yeu, trich_yeu_norm,
    ngay_ban_hanh, la_hop_nhat) VALUES
    (7, '113/VBHN-VPQH', '113/VBHN-VPQH', 'Văn phòng Quốc hội', 'van phong quoc hoi', 'Luật Mẫu thuế',
     'van ban hop nhat luat mau thue', '2099-03-10', 1),
    (9, '5/2099/QH99', '5/2099/QH99', 'Quốc hội', 'quoc hoi', 'Luật Mẫu', 'luat mau', '2099-01-01', 0);
INSERT INTO units VALUES (1, 7, NULL, 'dieu', '1', 'A', 'Điều 1. A', 0, 'Điều 1');
INSERT INTO relations VALUES (1, 9, 'hop_nhat', '113/VBHN-VPQH', NULL, 7, NULL, NULL, NULL);
"""


def test_nang_cap_kho_cu(tmp_path):
    tep = tmp_path / "phapluat.db"
    cu = sqlite3.connect(tep)
    cu.executescript(KHO_CU)
    cu.close()

    c = connect(tep)
    assert (tmp_path / "phapluat.db.bak-truoc-nam-khoa").exists()
    assert c.execute("SELECT value FROM meta WHERE key = 'schema_version'").fetchone()[0] == "2"
    rows = {r["id"]: r["nam_khoa"] for r in c.execute("SELECT id, nam_khoa FROM documents")}
    assert rows == {7: "2099", 9: ""}  # id giữ nguyên, số có năm để trống
    assert c.execute("SELECT doc_id FROM units").fetchone()[0] == 7
    assert c.execute("SELECT dst_doc_id FROM relations").fetchone()[0] == 7
    assert c.execute("PRAGMA foreign_key_check").fetchall() == []
    assert c.execute("SELECT count(*) FROM changelog WHERE su_kien = 'nang_cap_kho'").fetchone()[0] == 1
    # Sau nâng cấp nạp được bản cùng số khác năm mà không ghi đè.
    upsert_document(c, _vbhn("Luật Mẫu thương mại", "2098-08-27", ""), parse_text("Điều 1. B\nC."))
    assert len(find_documents(c, SO)) == 2
    assert c.execute("SELECT count(*) FROM units WHERE doc_id = 7").fetchone()[0] == 1
    c.close()
    # Mở lại không nâng cấp lần nữa.
    c = connect(tep)
    assert c.execute("SELECT count(*) FROM changelog WHERE su_kien = 'nang_cap_kho'").fetchone()[0] == 1
    c.close()
