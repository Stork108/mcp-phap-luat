"""Cập nhật tình trạng hiệu lực định kỳ từ vbpl.vn cho văn bản đã có trong kho.

Chỉ đọc lại trang chi tiết đã lưu (url_goc) của văn bản có nguồn vbpl.vn, so sánh tình trạng hiệu lực,
ngày có hiệu lực, ngày hết hiệu lực; ghi thay đổi vào kho và nhật ký. Không bao giờ tự xóa văn bản:
văn bản chuyển sang hết hiệu lực toàn bộ được liệt kê để người dùng tự xóa bằng 'phapluat xoa'.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

from .status import HET_TOAN_BO
from .store import log
from .textnorm import chuan_hoa_so_ky_hieu
from .thuthap_vbpl import BoTai, LoiThuThap, chuan_hoa_url, doc_trang

TRUONG = {
    "tinh_trang_nguon": "tình trạng",
    "ngay_hieu_luc": "ngày có hiệu lực",
    "ngay_het_hieu_luc": "ngày hết hiệu lực",
}


@dataclass
class KetQuaCapNhat:
    da_kiem_tra: int = 0
    thay_doi: list[tuple[dict, dict]] = field(default_factory=list)  # (văn bản, {trường: (cũ, mới)})
    moi_het_hieu_luc: list[dict] = field(default_factory=list)
    loi: list[tuple[dict, str]] = field(default_factory=list)


def chon_van_ban(conn, so_ky_hieu: list[str] | None = None) -> list[dict]:
    """Văn bản nguồn vbpl.vn có url gốc; văn bản kiểm tra lâu nhất xếp trước."""
    rows = [
        dict(r)
        for r in conn.execute(
            "SELECT id, so_ky_hieu, co_quan_ban_hanh, url_goc, tinh_trang_nguon, ngay_hieu_luc, ngay_het_hieu_luc, "
            "ngay_kiem_tra FROM documents WHERE nguon = 'vbpl.vn' AND url_goc LIKE 'https://vbpl.vn/%' "
            "ORDER BY coalesce(ngay_kiem_tra, ''), id"
        )
    ]
    if so_ky_hieu:
        can = {chuan_hoa_so_ky_hieu(s) for s in so_ky_hieu}
        rows = [r for r in rows if chuan_hoa_so_ky_hieu(r["so_ky_hieu"]) in can]
    return rows


def cap_nhat_hieu_luc(
    conn,
    bo_tai: BoTai,
    so_ky_hieu: list[str] | None = None,
    ap_dung: bool = True,
    gioi_han: int | None = None,
    in_ra=print,
    hom_nay: date | None = None,
) -> KetQuaCapNhat:
    hom_nay = hom_nay or date.today()
    kq = KetQuaCapNhat()
    ds = chon_van_ban(conn, so_ky_hieu)
    if gioi_han:
        ds = ds[:gioi_han]
    for d in ds:
        try:
            html = bo_tai.tai(chuan_hoa_url(d["url_goc"])).decode("utf-8", "replace")
            m = doc_trang(html, d["url_goc"], hom_nay).meta
        except LoiThuThap as e:
            if "Đã tải đủ" in str(e):
                in_ra(f"Dừng: {e}")
                break
            kq.loi.append((d, str(e)))
            in_ra(f"LỖI {d['so_ky_hieu']}: {e}")
            continue
        kq.da_kiem_tra += 1
        if chuan_hoa_so_ky_hieu(m.get("so_ky_hieu", "")) != chuan_hoa_so_ky_hieu(d["so_ky_hieu"]):
            msg = f"trang hiện là văn bản số {m.get('so_ky_hieu')}, không khớp; không cập nhật."
            kq.loi.append((d, msg))
            in_ra(f"LỖI {d['so_ky_hieu']}: {msg}")
            continue
        doi = {k: (d[k], m.get(k)) for k in TRUONG if m.get(k) and m.get(k) != d[k]}
        if doi:
            kq.thay_doi.append((d, doi))
            mo_ta = "; ".join(f"{TRUONG[k]}: {cu or '(trống)'} -> {moi}" for k, (cu, moi) in doi.items())
            in_ra(f"ĐỔI {d['so_ky_hieu']} ({d['co_quan_ban_hanh']}): {mo_ta}")
            if doi.get("tinh_trang_nguon", (None, None))[1] == HET_TOAN_BO:
                kq.moi_het_hieu_luc.append(d)
        if ap_dung:
            sets = {k: moi for k, (_, moi) in doi.items()}
            sets["ngay_kiem_tra"] = hom_nay.isoformat()
            conn.execute(
                f"UPDATE documents SET {', '.join(f'{k} = ?' for k in sets)} WHERE id = ?",
                (*sets.values(), d["id"]),
            )
            if doi:
                log(conn, d["id"], "cap_nhat_hieu_luc", mo_ta)
            conn.commit()
    return kq
