"""Ghi văn bản đã tách cấu trúc vào kho và tra cứu văn bản."""

from __future__ import annotations

import re

import sqlite3
from dataclasses import dataclass
from datetime import datetime

from .parser import ParsedDocument
from .textnorm import bo_dau, chuan_hoa_so_ky_hieu, chuan_hoa_ten_co_quan, nam_khoa, so_co_nam, tach_nam_khoi_so

DOC_FIELDS = [
    "so_ky_hieu",
    "loai_van_ban",
    "co_quan_ban_hanh",
    "tinh_ban_hanh_goc",
    "tinh_hien_nay",
    "pham_vi_ap_dung",
    "trich_yeu",
    "ngay_ban_hanh",
    "ngay_hieu_luc",
    "ngay_het_hieu_luc",
    "tinh_trang_nguon",
    "ngay_kiem_tra",
    "linh_vuc",
    "la_hop_nhat",
    "nguon",
    "url_goc",
    "ngay_thu_thap",
    "canh_bao",
    "thieu_phu_luc",
]

# Chỉ đánh chỉ mục tìm kiếm các đơn vị này để kết quả không trùng lặp.
FTS_LOAI = {"dieu", "mo_dau", "phu_luc"}
# Mẫu và đề mục (văn bản không chia Điều) chỉ đánh chỉ mục ở cấp cao nhất, vì đơn vị cha đã chứa đơn vị con.
FTS_LOAI_GOC = {"mau", "de_muc"}


def ten_day_du_norm(meta) -> str:
    """Tên đầy đủ đã bỏ dấu, ví dụ 'luat doanh nghiep', dùng để tìm theo tên."""
    loai = bo_dau(meta.get("loai_van_ban") or "")
    ty = bo_dau(meta.get("trich_yeu") or "")
    if loai and not ty.startswith(loai):
        return f"{loai} {ty}".strip()
    return ty


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def log(conn: sqlite3.Connection, doc_id: int | None, su_kien: str, chi_tiet: str = "") -> None:
    conn.execute(
        "INSERT INTO changelog (thoi_diem, doc_id, su_kien, chi_tiet) VALUES (?, ?, ?, ?)",
        (_now(), doc_id, su_kien, chi_tiet),
    )


def _doan_nhac_phu_luc(parsed: ParsedDocument) -> list[str]:
    """Đoạn có thể nhắc tới phụ lục của chính văn bản: Điều, phần mở đầu, đề mục (không lấy phụ lục, mẫu)."""
    return [
        u.noi_dung for u in parsed.walk()
        if u.loai in ("dieu", "mo_dau") or (u.loai == "de_muc" and u.parent is None)
    ]


def _danh_dau_phu_luc_thieu(meta: dict, parsed: ParsedDocument) -> dict:
    from .phuluc import cap_nhat_meta, phu_luc_duoc_nhac

    hien_co = [u.so for u in parsed.walk() if u.loai == "phu_luc"]
    return cap_nhat_meta(meta, phu_luc_duoc_nhac(_doan_nhac_phu_luc(parsed)), hien_co)


class TrungSoKhongRoNam(ValueError):
    """Số ký hiệu không có năm, kho đã có văn bản cùng số khác năm, mà văn bản nạp vào thiếu ngày ban hành."""


def _tim_van_ban_cu(conn: sqlite3.Connection, meta: dict, so_norm: str, cq_norm: str, nam: str):
    """Văn bản trong kho mà văn bản nạp vào sẽ cập nhật (None: thêm mới).

    Khóa là (số, cơ quan, năm khóa). Với số không có năm, bản ghi thiếu năm (thiếu ngày ban hành) chỉ được
    coi là cùng văn bản khi trùng trích yếu, để văn bản hợp nhất cùng số khác năm không ghi đè lên nhau.
    """
    old = conn.execute(
        "SELECT * FROM documents WHERE so_ky_hieu_norm = ? AND co_quan_norm = ? AND nam_khoa = ?",
        (so_norm, cq_norm, nam),
    ).fetchone()
    if old is not None or so_co_nam(so_norm):
        return old
    cung_so = conn.execute(
        "SELECT * FROM documents WHERE so_ky_hieu_norm = ? AND co_quan_norm = ? ORDER BY id", (so_norm, cq_norm)
    ).fetchall()
    ty = ten_day_du_norm(meta)
    khop = [r for r in cung_so if (not nam or not r["nam_khoa"]) and ty and r["trich_yeu_norm"] == ty]
    if len(khop) == 1:
        return khop[0]
    if not nam and cung_so:
        ds = "; ".join(f"{r['so_ky_hieu']} ban hành {r['ngay_ban_hanh'] or 'chưa rõ ngày'}" for r in cung_so)
        raise TrungSoKhongRoNam(
            f"Số ký hiệu {meta['so_ky_hieu']} không có năm và kho đã có văn bản cùng số ({ds}). "
            "Cần ngày ban hành (--ngay-ban-hanh) để biết là cập nhật văn bản nào hay thêm văn bản mới."
        )
    return None


def upsert_document(
    conn: sqlite3.Connection, meta: dict, parsed: ParsedDocument, doc_id: int | None = None
) -> int:
    """Thêm hoặc thay thế một văn bản. Trả về id văn bản.

    doc_id: cập nhật đúng văn bản này (tách lại, nhập phụ lục); bỏ trống thì tìm theo khóa
    (số ký hiệu, cơ quan, năm khóa).
    """
    if not meta.get("so_ky_hieu"):
        raise ValueError("Thiếu số ký hiệu văn bản.")
    meta = dict(meta)
    meta.setdefault("co_quan_ban_hanh", "")
    meta.setdefault("ngay_thu_thap", _now()[:10])
    meta["la_hop_nhat"] = int(bool(meta.get("la_hop_nhat")) or "VBHN" in meta["so_ky_hieu"].upper())
    meta["thieu_phu_luc"] = int(bool(meta.get("thieu_phu_luc")))
    meta = _danh_dau_phu_luc_thieu(meta, parsed)
    so_norm = chuan_hoa_so_ky_hieu(meta["so_ky_hieu"])
    cq_norm = chuan_hoa_ten_co_quan(meta["co_quan_ban_hanh"])
    nam = nam_khoa(so_norm, meta.get("ngay_ban_hanh"))

    if doc_id is not None:
        old = conn.execute("SELECT * FROM documents WHERE id = ?", (doc_id,)).fetchone()
        if old is None:
            raise ValueError(f"Không có văn bản id {doc_id} trong kho.")
    else:
        old = _tim_van_ban_cu(conn, meta, so_norm, cq_norm, nam)

    cols = DOC_FIELDS + ["so_ky_hieu_norm", "co_quan_norm", "trich_yeu_norm", "nam_khoa"]
    values = [meta.get(f) for f in DOC_FIELDS] + [so_norm, cq_norm, ten_day_du_norm(meta), nam]

    if old is None:
        cur = conn.execute(
            f"INSERT INTO documents ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})",
            values,
        )
        doc_id = cur.lastrowid
        log(conn, doc_id, "them_moi", meta["so_ky_hieu"])
        if not so_co_nam(so_norm):
            # Số không có năm vừa có thêm văn bản cùng số khác năm: quan hệ đã nối theo số tới văn bản cũ
            # được nối lại, chỉ giữ khi xác định được năm của văn bản đích.
            conn.execute(
                "UPDATE relations SET dst_doc_id = NULL WHERE dst_doc_id IN "
                "(SELECT id FROM documents WHERE so_ky_hieu_norm = ? AND id <> ?)",
                (so_norm, doc_id),
            )
    else:
        doc_id = old["id"]
        conn.execute(
            f"UPDATE documents SET {', '.join(c + ' = ?' for c in cols)} WHERE id = ?",
            values + [doc_id],
        )
        if (old["tinh_trang_nguon"] or "") != (meta.get("tinh_trang_nguon") or ""):
            log(
                conn,
                doc_id,
                "doi_tinh_trang",
                f"{old['tinh_trang_nguon']} -> {meta.get('tinh_trang_nguon')}",
            )
        else:
            log(conn, doc_id, "cap_nhat", meta["so_ky_hieu"])
        conn.execute("DELETE FROM units_fts WHERE doc_id = ?", (doc_id,))
        conn.execute("DELETE FROM units WHERE doc_id = ?", (doc_id,))

    ids: dict[int, int] = {}
    for thu_tu, u in enumerate(parsed.walk()):
        parent_id = ids.get(id(u.parent)) if u.parent is not None else None
        cur = conn.execute(
            "INSERT INTO units (doc_id, parent_id, loai, so, tieu_de, noi_dung, thu_tu, duong_dan)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (doc_id, parent_id, u.loai, u.so, u.tieu_de, u.noi_dung, thu_tu, u.duong_dan()),
        )
        ids[id(u)] = cur.lastrowid
        if (u.loai in FTS_LOAI or (u.loai in FTS_LOAI_GOC and u.parent is None)) and u.noi_dung.strip():
            conn.execute(
                "INSERT INTO units_fts (noi_dung_norm, unit_id, doc_id) VALUES (?, ?, ?)",
                (bo_dau(u.noi_dung), cur.lastrowid, doc_id),
            )
    _link_relations(conn, doc_id)
    conn.commit()
    return doc_id


def delete_document(conn: sqlite3.Connection, doc_id: int, ly_do: str = "") -> None:
    """Xóa hẳn một văn bản (nội dung, chỉ mục tìm kiếm, quan hệ nguồn); quan hệ trỏ tới nó thành chưa nối."""
    d = conn.execute("SELECT so_ky_hieu, co_quan_ban_hanh FROM documents WHERE id = ?", (doc_id,)).fetchone()
    if d is None:
        return
    conn.execute("DELETE FROM units_fts WHERE doc_id = ?", (doc_id,))
    conn.execute("DELETE FROM units WHERE doc_id = ?", (doc_id,))
    conn.execute("DELETE FROM relations WHERE src_doc_id = ?", (doc_id,))
    conn.execute("UPDATE relations SET dst_doc_id = NULL WHERE dst_doc_id = ?", (doc_id,))
    conn.execute("DELETE FROM documents WHERE id = ?", (doc_id,))
    log(conn, None, "xoa", f"{d['so_ky_hieu']} ({d['co_quan_ban_hanh']}) {ly_do}".strip())
    conn.commit()


def add_relation(
    conn: sqlite3.Connection,
    src_doc_id: int,
    loai_quan_he: str,
    dst_so_ky_hieu: str,
    dst_co_quan: str | None = None,
    src_vi_tri: str | None = None,
    dst_vi_tri: str | None = None,
    ghi_chu: str | None = None,
) -> None:
    conn.execute(
        "INSERT INTO relations (src_doc_id, loai_quan_he, dst_so_ky_hieu, dst_co_quan,"
        " src_vi_tri, dst_vi_tri, ghi_chu) VALUES (?, ?, ?, ?, ?, ?, ?)",
        (src_doc_id, loai_quan_he, dst_so_ky_hieu, dst_co_quan, src_vi_tri, dst_vi_tri, ghi_chu),
    )
    _link_relations(conn, None)
    conn.commit()


_RE_SO_DIA_PHUONG = re.compile(r"(HĐND|UBND|HDND)", re.I)


def _nam_cua(conn: sqlite3.Connection, doc_id: int) -> str:
    return ((conn.execute("SELECT ngay_ban_hanh FROM documents WHERE id = ?", (doc_id,)).fetchone()[0]) or "")[:4]


def _nam_sau_so(text: str, so_norm: str) -> str | None:
    """Năm trong 'số 113/VBHN-VPQH ngày 27 tháng 8 năm 2025' (câu căn cứ ghi kèm quan hệ), nếu có."""
    from .quanhe import chuan_hoa_chu

    t = chuan_hoa_chu(text)
    for m in re.finditer(r"\d{1,4}/[^\s,;()]+", t):
        if chuan_hoa_so_ky_hieu(m.group(0)) != so_norm:
            continue
        n = re.match(
            r"\s*,?\s*(?:ngày|ngay)\s+\d{1,2}\s*(?:[/.-]|tháng|thang)\s*\d{1,2}\s*(?:[/.-]|năm|nam)\s*((?:19|20)\d{2})",
            t[m.end() : m.end() + 40], re.I,
        )
        if n:
            return n.group(1)
    return None


def _link_relations(conn: sqlite3.Connection, _doc_id: int | None) -> None:
    """Nối quan hệ với văn bản đích khi văn bản đích đã có trong kho (khớp duy nhất)."""
    rows = conn.execute(
        "SELECT r.id, r.dst_so_ky_hieu, r.dst_co_quan, r.ghi_chu, d.tinh_hien_nay AS src_tinh FROM relations r "
        "LEFT JOIN documents d ON d.id = r.src_doc_id WHERE r.dst_doc_id IS NULL"
    ).fetchall()
    for r in rows:
        so_goc, nam = tach_nam_khoi_so(r["dst_so_ky_hieu"] or "")
        so = chuan_hoa_so_ky_hieu(so_goc)
        if nam is None and not so_co_nam(so):
            nam = _nam_sau_so(r["ghi_chu"] or "", so)
        if r["dst_co_quan"]:
            cands = conn.execute(
                "SELECT id, tinh_hien_nay FROM documents WHERE so_ky_hieu_norm = ? AND co_quan_norm = ?",
                (so, chuan_hoa_ten_co_quan(r["dst_co_quan"])),
            ).fetchall()
        else:
            cands = conn.execute("SELECT id, tinh_hien_nay FROM documents WHERE so_ky_hieu_norm = ?", (so,)).fetchall()
        if len(cands) > 1 and not so_co_nam(so):
            # Số không có năm (văn bản hợp nhất...) trùng giữa các năm: chỉ nối khi biết năm ban hành của đích.
            if nam:
                cands = [c for c in cands if _nam_cua(conn, c["id"]) == nam]
        if len(cands) > 1 and r["src_tinh"] and _RE_SO_DIA_PHUONG.search(r["dst_so_ky_hieu"] or ""):
            # Số ký hiệu địa phương trùng giữa các tỉnh (ví dụ 28/2025/NQ-HĐND): văn bản địa phương
            # nhắc số không kèm tên tỉnh thì chỉ nối khi đúng một văn bản cùng tỉnh hiện nay.
            cands = [c for c in cands if c["tinh_hien_nay"] == r["src_tinh"]]
        if len(cands) == 1:
            conn.execute("UPDATE relations SET dst_doc_id = ? WHERE id = ?", (cands[0]["id"], r["id"]))


def find_documents(conn: sqlite3.Connection, query: str, co_quan: str | None = None) -> list[sqlite3.Row]:
    """Tìm văn bản theo số ký hiệu (khớp đúng) hoặc theo tên/trích yếu.

    Không bao giờ trả về văn bản 'gần giống' khi hỏi bằng số ký hiệu.
    """
    q = query.strip()
    q_so, nam = tach_nam_khoi_so(q)
    so = chuan_hoa_so_ky_hieu(q_so)
    params: list = [so]
    sql = "SELECT * FROM documents WHERE so_ky_hieu_norm = ?"
    if nam and not so_co_nam(so):
        # '113/VBHN-VPQH năm 2025': số không có năm, chọn theo năm ban hành.
        sql += " AND substr(ngay_ban_hanh, 1, 4) = ?"
        params.append(nam)
    if nam:
        q = q_so
    if co_quan:
        sql += " AND co_quan_norm LIKE ?"
        params.append(f"%{chuan_hoa_ten_co_quan(co_quan)}%")
    rows = conn.execute(sql + " ORDER BY ngay_ban_hanh DESC, id", params).fetchall()
    if rows or "/" in q:
        return rows
    # Tìm theo tên: mọi từ của câu hỏi phải có trong trích yếu (hoặc tên đầy đủ).
    words = bo_dau(q).split()
    if not words:
        return []
    cond = " AND ".join(["trich_yeu_norm LIKE ?"] * len(words))
    params = [f"%{w}%" for w in words]
    sql = f"SELECT * FROM documents WHERE {cond}"
    if co_quan:
        sql += " AND co_quan_norm LIKE ?"
        params.append(f"%{chuan_hoa_ten_co_quan(co_quan)}%")
    rows = conn.execute(sql + " ORDER BY ngay_ban_hanh DESC", params).fetchall()
    # Ưu tiên khớp nguyên cụm
    full = bo_dau(q)
    exact = [r for r in rows if (r["trich_yeu_norm"] or "") == full]
    return exact or rows


def toan_van_da_luu(conn: sqlite3.Connection, doc_id: int) -> str:
    """Ghép lại toàn văn từ các đơn vị cấp cao nhất (mỗi dòng gốc thuộc đúng một đơn vị cấp cao nhất)."""
    rows = conn.execute(
        "SELECT noi_dung FROM units WHERE doc_id = ? AND parent_id IS NULL ORDER BY thu_tu", (doc_id,)
    ).fetchall()
    return "\n".join(r[0] for r in rows)


def can_tach_lai(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    """Văn bản tách theo cách cũ có thể chưa đúng: không có Điều, Phần kết chứa biểu mẫu hoặc phụ lục, hoặc trùng số Điều
    (thường do chú thích cuối văn bản hợp nhất trích Điều của luật khác)."""
    return conn.execute(
        "SELECT d.* FROM documents d WHERE NOT EXISTS (SELECT 1 FROM units u WHERE u.doc_id = d.id AND "
        "u.loai IN ('dieu', 'de_muc', 'mau')) OR EXISTS (SELECT 1 FROM units u WHERE u.doc_id = d.id AND "
        "u.loai = 'ket' AND (u.noi_dung LIKE '%' || char(10) || 'Mẫu số%' OR u.noi_dung LIKE '%' || char(10) "
        "|| 'MẪU SỐ%' OR u.noi_dung LIKE '%' || char(10) || 'Phụ lục%')) OR EXISTS (SELECT 1 FROM units u WHERE u.doc_id = d.id AND u.loai = 'dieu' AND "
        "u.duong_dan NOT LIKE '%Điều % > %Điều %' GROUP BY u.so HAVING count(*) > 1) ORDER BY d.so_ky_hieu"
    ).fetchall()


class GiamDieu(Exception):
    """Tách lại làm giảm số Điều hoặc nội dung tìm kiếm được: không ghi, cần người dùng xem và cho phép riêng."""


def tach_lai(conn: sqlite3.Connection, doc_id: int, cho_phep_giam: bool = False) -> tuple[str, str]:
    """Tách lại cấu trúc từ nguyên văn đã lưu, giữ nguyên thông tin văn bản và quan hệ. Trả về (trước, sau).

    Nếu số Điều giảm thì không ghi gì và báo GiamDieu, trừ khi cho_phep_giam.
    """
    from .parser import parse_text

    doc = dict(conn.execute("SELECT * FROM documents WHERE id = ?", (doc_id,)).fetchone())

    def dem() -> str:
        rows = conn.execute("SELECT loai, count(*) FROM units WHERE doc_id = ? GROUP BY loai", (doc_id,))
        return ", ".join(f"{loai} {n}" for loai, n in sorted(tuple(r) for r in rows))

    truoc = dem()
    parsed = parse_text(toan_van_da_luu(conn, doc_id))
    dieu_cu = conn.execute("SELECT count(*) FROM units WHERE doc_id = ? AND loai = 'dieu'", (doc_id,)).fetchone()[0]
    dieu_moi = sum(1 for u in parsed.walk() if u.loai == "dieu")
    if dieu_moi < dieu_cu and not cho_phep_giam:
        raise GiamDieu(f"số Điều giảm từ {dieu_cu} còn {dieu_moi}")
    tim_cu = conn.execute(
        "SELECT coalesce(sum(length(noi_dung_norm)), 0) FROM units_fts WHERE doc_id = ?", (doc_id,)
    ).fetchone()[0]
    tim_moi = sum(
        len(bo_dau(u.noi_dung))
        for u in parsed.walk()
        if (u.loai in FTS_LOAI or (u.loai in FTS_LOAI_GOC and u.parent is None)) and u.noi_dung.strip()
    )
    if tim_moi < tim_cu - 500 and not cho_phep_giam:
        raise GiamDieu(f"phần nội dung tìm kiếm được giảm từ {tim_cu} còn {tim_moi} ký tự")
    meta = {f: doc[f] for f in DOC_FIELDS}
    upsert_document(conn, meta, parsed, doc_id)
    log(conn, doc_id, "tach_lai", f"{truoc} -> {dem()}")
    conn.commit()
    return truoc, dem()


# ---------------------------------------------------------------------------
# Nhập phụ lục từ tệp đính kèm (tải tay từ vbpl.vn, Công báo...) vào văn bản đã có trong kho

_RE_CB_THIEU_PL = re.compile(r"\s*Văn bản nhắc tới phụ lục kèm theo nhưng toàn văn trên trang không có phụ lục\.")
_RE_CB_TEP = re.compile(r"\s*Trang có tệp đính kèm chưa nhập \(bản gốc hoặc phụ lục, cần xem trên trang\):.*?\.(?=\s+[A-ZÀ-Ỹ]|$)")


@dataclass
class PhuLucMoi:
    tep: str
    chu: str
    canh_bao: list[str]
    them_tieu_de: bool  # tệp không có dòng tiêu đề phụ lục: thêm dòng ghi tên tệp
    da_co: bool  # nội dung đã có trong kho: bỏ qua


def _dau_noi_dung(chu: str) -> str:
    return re.sub(r"[^0-9a-z]+", "", bo_dau(chu))


def chuan_bi_phu_luc(conn: sqlite3.Connection, doc_id: int, teps: list[str]) -> list[PhuLucMoi]:
    """Đọc các tệp phụ lục, chưa ghi gì. Tệp không bắt đầu bằng tiêu đề phụ lục thì thêm dòng
    'PHỤ LỤC (tệp đính kèm: <tên tệp>)' để tách được và người đọc biết nguồn."""
    from pathlib import Path

    from .extract import read_text
    from .parser import _la_tieu_de_phu_luc

    cu = _dau_noi_dung(toan_van_da_luu(conn, doc_id))
    cuoi = conn.execute(
        "SELECT loai FROM units WHERE doc_id = ? AND parent_id IS NULL ORDER BY thu_tu DESC LIMIT 1", (doc_id,)
    ).fetchone()
    sau_phan_ky = cuoi is not None and cuoi[0] in ("ket", "phu_luc", "mau", "chu_thich")
    out: list[PhuLucMoi] = []
    for tep in teps:
        chu, cb = read_text(tep)
        chu = chu.replace("\r\n", "\n").strip("\n")
        dong = chu.split("\n")
        dau = [i for i, x in enumerate(dong) if x.strip()][:6]
        tieu_de = next((i for i in dau if _la_tieu_de_phu_luc(dong[i].strip())), None)
        co_tieu_de = tieu_de is not None
        ten = Path(tep).name
        if co_tieu_de and not sau_phan_ky and not dong[tieu_de].strip().startswith("PHỤ LỤC"):
            # Văn bản trong kho kết thúc bằng Điều (phần ký nằm trong Điều cuối): bộ tách chỉ nhận
            # 'Phụ lục' viết thường sau phần ký, nên viết hoa chữ 'Phụ lục' ở dòng tiêu đề và ghi lại việc này.
            dong[tieu_de] = re.sub(r"^(\s*)Phụ [lL]ục", r"\1PHỤ LỤC", dong[tieu_de])
            chu = "\n".join(dong)
            cb = cb + [f"Tệp {ten}: dòng tiêu đề 'Phụ lục' được viết hoa để tách phụ lục."]
        if not co_tieu_de:
            chu = f"PHỤ LỤC (tệp đính kèm: {ten})\n" + chu
        mau = _dau_noi_dung(chu if co_tieu_de else chu.split("\n", 1)[1])
        da_co = len(mau) >= 60 and mau[:2000] in cu
        out.append(PhuLucMoi(ten, chu, cb, not co_tieu_de, da_co))
    return out


def nhap_phu_luc(conn: sqlite3.Connection, doc_id: int, phu_luc: list[PhuLucMoi]) -> tuple[str, str]:
    """Nối phụ lục vào cuối nguyên văn đã lưu rồi tách lại. Không ghi nếu số Điều hoặc nội dung tìm kiếm giảm.
    Trả về (trước, sau) như tach_lai."""
    from .parser import parse_text

    moi = [p for p in phu_luc if not p.da_co]
    if not moi:
        raise ValueError("Mọi tệp đều đã có trong kho, không có gì để nhập.")
    doc = dict(conn.execute("SELECT * FROM documents WHERE id = ?", (doc_id,)).fetchone())

    def dem() -> str:
        rows = conn.execute("SELECT loai, count(*) FROM units WHERE doc_id = ? GROUP BY loai", (doc_id,))
        return ", ".join(f"{loai} {n}" for loai, n in sorted(tuple(r) for r in rows))

    truoc = dem()
    toan_van = toan_van_da_luu(conn, doc_id).rstrip("\n") + "\n" + "\n".join(p.chu for p in moi)
    parsed = parse_text(toan_van)
    dieu_cu = conn.execute("SELECT count(*) FROM units WHERE doc_id = ? AND loai = 'dieu'", (doc_id,)).fetchone()[0]
    dieu_moi = sum(1 for u in parsed.walk() if u.loai == "dieu")
    if dieu_moi < dieu_cu:
        raise GiamDieu(f"số Điều giảm từ {dieu_cu} còn {dieu_moi}")
    so_pl = sum(1 for u in parsed.walk() if u.loai == "phu_luc")
    if so_pl == 0:
        raise ValueError("Không tách được phụ lục nào từ các tệp, không ghi.")
    meta = {f: doc[f] for f in DOC_FIELDS}
    cb = _RE_CB_TEP.sub("", _RE_CB_THIEU_PL.sub("", meta.get("canh_bao") or "")).strip()
    ghi = f"Phụ lục nhập ngày {_now()[:10]} từ tệp: {', '.join(p.tep for p in moi)}."
    them = [ghi] + [c for p in moi for c in p.canh_bao]
    meta["canh_bao"] = " ".join(dict.fromkeys(filter(None, [cb, *them])))
    meta["thieu_phu_luc"] = 0
    upsert_document(conn, meta, parsed, doc_id)
    log(conn, doc_id, "nhap_phu_luc", f"{', '.join(p.tep for p in moi)}: {truoc} -> {dem()}")
    conn.commit()
    return truoc, dem()


def ra_soat_phu_luc(conn: sqlite3.Connection, ghi: bool = False) -> list[tuple[sqlite3.Row, list[str]]]:
    """Đọc lại từng văn bản trong kho (không tách lại): phụ lục được nhắc tới mà chưa có thì ghi tên vào
    cảnh báo và bật cờ thieu_phu_luc; đã đủ thì xóa cảnh báo cũ. Trả về [(văn bản, tên phụ lục còn thiếu)]
    cho các văn bản có thay đổi. Chỉ ghi khi ghi=True."""
    from .phuluc import cap_nhat_meta, nhan_thieu_tu_canh_bao, phu_luc_duoc_nhac

    out = []
    for d in conn.execute("SELECT * FROM documents ORDER BY so_ky_hieu").fetchall():
        doan = [
            r[0] for r in conn.execute(
                "SELECT noi_dung FROM units WHERE doc_id = ? AND (loai IN ('dieu', 'mo_dau') OR "
                "(loai = 'de_muc' AND parent_id IS NULL))", (d["id"],)
            )
        ]
        hien_co = [r[0] for r in conn.execute("SELECT so FROM units WHERE doc_id = ? AND loai = 'phu_luc'", (d["id"],))]
        meta = cap_nhat_meta(dict(d), phu_luc_duoc_nhac(doan), hien_co)
        if (meta.get("canh_bao") or None) == (d["canh_bao"] or None) and int(meta["thieu_phu_luc"]) == d["thieu_phu_luc"]:
            continue
        out.append((d, nhan_thieu_tu_canh_bao(meta.get("canh_bao"))))
        if ghi:
            conn.execute(
                "UPDATE documents SET canh_bao = ?, thieu_phu_luc = ? WHERE id = ?",
                (meta.get("canh_bao"), meta["thieu_phu_luc"], d["id"]),
            )
    if ghi and out:
        log(conn, None, "ra_soat_phu_luc", f"{len(out)} văn bản")
        conn.commit()
    return out
