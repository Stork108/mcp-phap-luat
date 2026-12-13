"""Kho dữ liệu SQLite: văn bản, đơn vị nội dung (Điều/Khoản/Điểm), quan hệ.

Một tệp .db duy nhất, chạy được cả trên máy cá nhân và trên cloud.
"""

from __future__ import annotations

import os
import sqlite3
from datetime import datetime
from pathlib import Path

SCHEMA_VERSION = 2

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (
    key   TEXT PRIMARY KEY,
    value TEXT
);

-- Thông tin văn bản. Nhận diện bằng (số ký hiệu chuẩn hóa, cơ quan chuẩn hóa, năm khóa)
-- vì số ký hiệu có thể trùng giữa nhiều cơ quan (nhất là văn bản địa phương), và số không có năm
-- (văn bản hợp nhất 'xx/VBHN-VPQH', quyết định cá biệt) được đánh lại mỗi năm.
CREATE TABLE IF NOT EXISTS documents (
    id                 INTEGER PRIMARY KEY,
    so_ky_hieu         TEXT NOT NULL,
    so_ky_hieu_norm    TEXT NOT NULL,
    loai_van_ban       TEXT,
    co_quan_ban_hanh   TEXT NOT NULL DEFAULT '',
    co_quan_norm       TEXT NOT NULL DEFAULT '',
    tinh_ban_hanh_goc  TEXT,          -- văn bản địa phương: tỉnh ban hành ban đầu
    tinh_hien_nay      TEXT,          -- tỉnh sau sắp xếp 2025
    pham_vi_ap_dung    TEXT,          -- ví dụ: 'địa bàn tỉnh Bình Dương trước sắp xếp'
    trich_yeu          TEXT,
    trich_yeu_norm     TEXT,
    ngay_ban_hanh      TEXT,          -- YYYY-MM-DD
    ngay_hieu_luc      TEXT,
    ngay_het_hieu_luc  TEXT,
    tinh_trang_nguon   TEXT,          -- tình trạng hiệu lực ghi tại nguồn
    ngay_kiem_tra      TEXT,          -- lần gần nhất đối chiếu tình trạng với nguồn
    linh_vuc           TEXT,
    la_hop_nhat        INTEGER NOT NULL DEFAULT 0,
    nguon              TEXT,          -- vbpl.vn, congbao, thu-vien-phap-luat, thu-cong...
    url_goc            TEXT,
    ngay_thu_thap      TEXT,
    canh_bao           TEXT,          -- cảnh báo hiển thị kèm kết quả
    thieu_phu_luc      INTEGER NOT NULL DEFAULT 0,
    nam_khoa           TEXT NOT NULL DEFAULT '',  -- năm ban hành nếu số ký hiệu không có năm, xem textnorm.nam_khoa
    UNIQUE (so_ky_hieu_norm, co_quan_norm, nam_khoa)
);
CREATE INDEX IF NOT EXISTS idx_doc_so ON documents (so_ky_hieu_norm);

-- Đơn vị nội dung. 'noi_dung' là NGUYÊN VĂN của cả đơn vị (Điều gồm cả các Khoản).
CREATE TABLE IF NOT EXISTS units (
    id         INTEGER PRIMARY KEY,
    doc_id     INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    parent_id  INTEGER REFERENCES units(id) ON DELETE CASCADE,
    loai       TEXT NOT NULL,   -- mo_dau, phan, chuong, muc, tieu_muc, dieu, khoan, diem, phu_luc, ket
    so         TEXT,            -- '5', 'IV', 'a'...
    tieu_de    TEXT,
    noi_dung   TEXT NOT NULL,
    thu_tu     INTEGER NOT NULL,
    duong_dan  TEXT NOT NULL    -- ví dụ: 'Chương II > Điều 5 > Khoản 3'
);
CREATE INDEX IF NOT EXISTS idx_units_doc ON units (doc_id, thu_tu);
CREATE INDEX IF NOT EXISTS idx_units_parent ON units (parent_id);

-- Quan hệ giữa văn bản (đến cấp Điều/Khoản khi xác định được).
CREATE TABLE IF NOT EXISTS relations (
    id              INTEGER PRIMARY KEY,
    src_doc_id      INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    loai_quan_he    TEXT NOT NULL,  -- can_cu, huong_dan, sua_doi, thay_the, bai_bo, dinh_chinh, hop_nhat, tiep_tuc_ap_dung, het_hieu_luc
    dst_so_ky_hieu  TEXT NOT NULL,  -- văn bản bị tác động / được dẫn chiếu
    dst_co_quan     TEXT,
    dst_doc_id      INTEGER REFERENCES documents(id) ON DELETE SET NULL,
    src_vi_tri      TEXT,           -- 'Điều 1' của văn bản nguồn
    dst_vi_tri      TEXT,           -- 'khoản 3 Điều 5' của văn bản đích
    ghi_chu         TEXT
);
CREATE INDEX IF NOT EXISTS idx_rel_src ON relations (src_doc_id);
CREATE INDEX IF NOT EXISTS idx_rel_dst ON relations (dst_doc_id);

-- Chỉ mục tìm kiếm toàn văn trên chữ đã bỏ dấu (tìm được cả có dấu và không dấu).
-- Chỉ đánh chỉ mục cấp Điều, phần mở đầu và phụ lục để tránh trùng kết quả.
CREATE VIRTUAL TABLE IF NOT EXISTS units_fts USING fts5 (
    noi_dung_norm,
    unit_id UNINDEXED,
    doc_id UNINDEXED,
    tokenize = 'unicode61'
);

-- Nhật ký thay đổi (văn bản mới, đổi tình trạng...).
CREATE TABLE IF NOT EXISTS changelog (
    id        INTEGER PRIMARY KEY,
    thoi_diem TEXT NOT NULL,
    doc_id    INTEGER,
    su_kien   TEXT NOT NULL,
    chi_tiet  TEXT
);
"""


def default_db_path() -> Path:
    env = os.environ.get("PHAPLUAT_DB")
    if env:
        return Path(env)
    return Path.cwd() / "data" / "phapluat.db"


def chi_doc() -> bool:
    """PHAPLUAT_CHI_DOC=1: mở kho ở chế độ chỉ đọc (máy chủ cloud dùng bản kho đóng gói)."""
    return os.environ.get("PHAPLUAT_CHI_DOC", "").strip().lower() in ("1", "true", "co", "có")


def connect(
    path: str | os.PathLike | None = None, read_only: bool | None = None, immutable: bool = True
) -> sqlite3.Connection:
    db_path = Path(path) if path else default_db_path()
    if read_only is None:
        read_only = chi_doc()
    if read_only:
        if not db_path.exists():
            raise FileNotFoundError(f"Không thấy kho dữ liệu {db_path}")
        # immutable=1: tệp không bao giờ đổi khi máy chủ chạy, SQLite không cần khóa hay tệp phụ.
        # Kho đang dùng trên máy (có thể đang được ghi) thì mở mode=ro thường (immutable=False).
        tham_so = "mode=ro&immutable=1" if immutable else "mode=ro"
        conn = sqlite3.connect(f"{db_path.resolve().as_uri()}?{tham_so}", uri=True,
                               check_same_thread=False)
        conn.row_factory = sqlite3.Row
        return conn
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    init_schema(conn)
    return conn


def init_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA)
    cot = {r[1] for r in conn.execute("PRAGMA table_info(documents)")}
    if "nam_khoa" not in cot:
        nang_cap_nam_khoa(conn)
    conn.execute(
        "INSERT OR IGNORE INTO meta (key, value) VALUES ('schema_version', ?)",
        (str(SCHEMA_VERSION),),
    )
    conn.execute("UPDATE meta SET value = ? WHERE key = 'schema_version' AND CAST(value AS INTEGER) < ?",
                 (str(SCHEMA_VERSION), SCHEMA_VERSION))
    conn.commit()


def _bang_documents_moi() -> str:
    """Câu CREATE TABLE documents trong SCHEMA (bản mới nhất)."""
    dau = SCHEMA.index("CREATE TABLE IF NOT EXISTS documents (")
    return SCHEMA[dau : SCHEMA.index(");", dau) + 2]


def nang_cap_nam_khoa(conn: sqlite3.Connection) -> str | None:
    """Nâng kho cũ (khóa (số, cơ quan)) lên khóa (số, cơ quan, năm khóa) để văn bản cùng số không có năm
    nhưng khác năm ban hành (ví dụ 113/VBHN-VPQH năm 2025 và năm 2026) được lưu riêng.

    SQLite không sửa được ràng buộc UNIQUE nên dựng lại bảng documents, giữ nguyên id (bảng units,
    relations, units_fts trỏ tới id nên không đổi). Kho trên tệp được sao lưu trước thành
    '<tên kho>.bak-truoc-nam-khoa'. Trả về đường dẫn bản sao lưu (None nếu kho trong bộ nhớ).
    """
    from .textnorm import nam_khoa

    conn.commit()
    sao_luu = None
    tep = next((r[2] for r in conn.execute("PRAGMA database_list") if r[1] == "main"), "")
    if tep and conn.execute("SELECT count(*) FROM documents").fetchone()[0]:
        sao_luu = f"{tep}.bak-truoc-nam-khoa"
        if not os.path.exists(sao_luu):
            dich = sqlite3.connect(sao_luu)
            try:
                conn.backup(dich)
            finally:
                dich.close()
    cot = [r[1] for r in conn.execute("PRAGMA table_info(documents)")]
    ds_cot = ", ".join(cot)
    conn.create_function("_nam_khoa", 2, lambda so, ngay: nam_khoa(so or "", ngay), deterministic=True)
    conn.execute("PRAGMA foreign_keys = OFF")
    try:
        conn.executescript(
            "BEGIN;\n"
            + _bang_documents_moi().replace("CREATE TABLE IF NOT EXISTS documents (", "CREATE TABLE documents_moi (")
            + f"\nINSERT INTO documents_moi ({ds_cot}, nam_khoa) "
            f"SELECT {ds_cot}, _nam_khoa(so_ky_hieu, ngay_ban_hanh) FROM documents;\n"
            "DROP TABLE documents;\n"
            "ALTER TABLE documents_moi RENAME TO documents;\n"
            "CREATE INDEX IF NOT EXISTS idx_doc_so ON documents (so_ky_hieu_norm);\n"
            "COMMIT;"
        )
    except Exception:
        if conn.in_transaction:
            conn.rollback()
        raise
    finally:
        conn.execute("PRAGMA foreign_keys = ON")
    loi = conn.execute("PRAGMA foreign_key_check").fetchall()
    if loi:
        raise RuntimeError(f"Nâng cấp kho làm hỏng {len(loi)} liên kết khóa ngoại; khôi phục từ {sao_luu}.")
    chi_tiet = "Khóa văn bản thêm năm ban hành cho số ký hiệu không có năm"
    if sao_luu:
        chi_tiet += f"; sao lưu: {os.path.basename(sao_luu)}"
    conn.execute(
        "INSERT INTO changelog (thoi_diem, doc_id, su_kien, chi_tiet) VALUES (?, NULL, ?, ?)",
        (datetime.now().isoformat(timespec="seconds"), "nang_cap_kho", chi_tiet),
    )
    conn.commit()
    return sao_luu


def dong_goi(nguon: str | os.PathLike, dich: str | os.PathLike) -> dict:
    """Sao kho sang tệp mới, gọn (VACUUM), không dùng WAL, tối ưu chỉ mục tìm kiếm; kho nguồn không bị sửa."""
    dich = Path(dich)
    dich.parent.mkdir(parents=True, exist_ok=True)
    if dich.exists():
        dich.unlink()
    src = sqlite3.connect(Path(nguon).resolve().as_uri() + "?mode=ro", uri=True)
    try:
        src.execute("VACUUM INTO ?", (str(dich),))
    finally:
        src.close()
    out = sqlite3.connect(dich)
    try:
        out.execute("PRAGMA journal_mode = DELETE")
        out.execute("INSERT INTO units_fts (units_fts) VALUES ('optimize')")
        out.commit()
        out.execute("VACUUM")
        tk = {
            "van_ban": out.execute("SELECT count(*) FROM documents").fetchone()[0],
            "dieu": out.execute("SELECT count(*) FROM units WHERE loai = 'dieu'").fetchone()[0],
            "quan_he": out.execute("SELECT count(*) FROM relations").fetchone()[0],
            "toan_ven": out.execute("PRAGMA integrity_check").fetchone()[0],
        }
    finally:
        out.close()
    tk["kich_thuoc"] = dich.stat().st_size
    return tk
