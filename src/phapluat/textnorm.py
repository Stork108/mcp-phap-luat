"""Chuẩn hóa chữ tiếng Việt để tìm kiếm có dấu và không dấu.

Chỉ dùng cho chỉ mục tìm kiếm. Nguyên văn văn bản không bao giờ bị sửa.
"""

from __future__ import annotations

import re
import unicodedata

_SPACE_RE = re.compile(r"\s+")


# Chữ trông giống chữ tiếng Việt nhưng khác mã. Một số bản Word (ví dụ bản tải từ timluat.vn
# của BLHS, BLTTHS) dùng chữ Eth "Ð" (U+00D0) thay cho "Đ" (U+0110), làm bộ tách bỏ sót
# "Ðiều 317" và tìm kiếm "dieu" không khớp. Tiếng Việt không có chữ Eth nên đổi về đúng mã;
# chữ hiển thị không đổi.
_CHU_NHAM = str.maketrans({"\u00d0": "\u0110", "\u00f0": "\u0111"})


def nfc(text: str) -> str:
    """Đưa chuỗi về dạng Unicode NFC (dạng dựng sẵn) và sửa chữ Ð/ð nhầm mã thành Đ/đ."""
    return unicodedata.normalize("NFC", text).translate(_CHU_NHAM)


def bo_dau(text: str) -> str:
    """Bỏ dấu tiếng Việt và chuyển về chữ thường: 'Điều 5' -> 'dieu 5'."""
    text = unicodedata.normalize("NFD", text.translate(_CHU_NHAM))
    text = "".join(ch for ch in text if unicodedata.category(ch) != "Mn")
    text = text.replace("đ", "d").replace("Đ", "D")
    return _SPACE_RE.sub(" ", text).strip().lower()


def chuan_hoa_so_ky_hieu(so: str) -> str:
    """Chuẩn hóa số ký hiệu để so khớp: bỏ khoảng trắng, chữ hoa, bỏ dấu.

    '59/2020/qh14 ' -> '59/2020/QH14'; 'Số: 45/2019/QH14' -> '45/2019/QH14'.
    """
    so = nfc(so).strip()
    so = re.sub(r"^(s[oố]\s*[:.]?\s*)", "", so, flags=re.IGNORECASE)
    so = so.replace("Đ", "D").replace("đ", "d")
    so = re.sub(r"\s+", "", so)
    return bo_dau(so).upper()


def chuan_hoa_ten_co_quan(ten: str) -> str:
    return bo_dau(ten or "")


_RE_NAM = re.compile(r"(?:19|20)\d{2}")


def so_co_nam(so: str) -> bool:
    """Số ký hiệu có chứa năm ban hành ('59/2020/QH14' có; '113/VBHN-VPQH', '1234/QĐ-TTg' không).

    Chỉ xét các phần sau số thứ tự, để số thứ tự như '2025/QĐ-UBND' không bị coi là năm.
    """
    phan = chuan_hoa_so_ky_hieu(so).split("/")
    return any(_RE_NAM.fullmatch(p) for p in phan[1:])


def nam_khoa(so: str, ngay_ban_hanh: str | None) -> str:
    """Năm dùng để phân biệt văn bản cùng số ký hiệu, cùng cơ quan.

    Số không có năm (văn bản hợp nhất 'xx/VBHN-...', quyết định cá biệt 'xx/QĐ-TTg') được đánh
    lại từ đầu mỗi năm, nên lấy năm của ngày ban hành. Số đã có năm thì để trống.
    """
    if so_co_nam(so):
        return ""
    m = re.match(r"\s*((?:19|20)\d{2})", ngay_ban_hanh or "")
    return m.group(1) if m else ""


# '113/VBHN-VPQH năm 2025', '113/VBHN-VPQH (2025)', '113/VBHN-VPQH, 2025',
# '113/VBHN-VPQH ngày 27/8/2025', '113/VBHN-VPQH ngày 27 tháng 8 năm 2025'
_RE_SO_KEM_NAM = re.compile(
    r"^(?P<so>[^\s,(]*/[^\s,(]*)\s*[,(]?\s*"
    r"(?:(?:ngày|ngay)\s+\d{1,2}\s*(?:[/.-]|tháng|thang)\s*\d{1,2}\s*(?:[/.-]|năm|nam)\s*|(?:năm|nam)\s+)?"
    r"(?P<nam>(?:19|20)\d{2})\s*\)?\s*$",
    re.IGNORECASE,
)


def tach_nam_khoi_so(text: str) -> tuple[str, str | None]:
    """Tách năm ban hành ghi kèm sau số ký hiệu: '113/VBHN-VPQH năm 2025' -> ('113/VBHN-VPQH', '2025').

    Không có năm ghi kèm thì trả về (text, None). Năm nằm trong chính số ký hiệu không bị tách.
    """
    t = nfc(text).strip()
    t = re.sub(r"^(s[oố]\s*[:.]?\s*)", "", t, flags=re.IGNORECASE)
    m = _RE_SO_KEM_NAM.match(t)
    if not m:
        return text, None
    return m.group("so"), m.group("nam")
