"""Xác định phụ lục mà văn bản nhắc tới nhưng bản đang lưu chưa có, để báo rõ tên phụ lục còn thiếu."""

from __future__ import annotations

import re

from .textnorm import bo_dau

_LA_MA = ["I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X", "XI", "XII", "XIII", "XIV", "XV",
          "XVI", "XVII", "XVIII", "XIX", "XX"]
_NHAN = r"(?:[IVXLC]+[A-Za-z]?(?![A-Za-zÀ-ỹ])|\d+[a-z]?(?![\d/]))"
# 'kèm theo <loại văn bản> này': phụ lục là một phần của chính văn bản (không phải phụ lục của văn bản khác).
_RE_KEM_THEO_NAY = re.compile(
    r"kèm theo (?:luật|bộ luật|nghị định|thông tư|quyết định|nghị quyết|pháp lệnh|chỉ thị|văn bản|quy định|quy chế)"
    r"(?: liên tịch)? này",
    re.I,
)
_RE_PL = re.compile(r"[Pp]hụ lục")
_RE_TRICH = re.compile(r"“[^”]*”", re.S)
_RE_DINH_KEM = re.compile(r"[Pp]hụ lục (?:đính kèm|kèm theo)\s*(?:[.;:,)]|$)")
_RE_DANH_SACH = re.compile(
    rf"[Pp]hụ lục\s+({_NHAN}(?:\s*(?:,|và|đến|tới|-|–)\s*(?:[Pp]hụ lục\s+)?{_NHAN})*)"
)
_RE_THIEU_CU = re.compile(r"\s*Văn bản nhắc tới phụ lục kèm theo nhưng toàn văn trên trang không có phụ lục\.")
_RE_THIEU_MOI = re.compile(r"\s*Chưa có trong bản đang lưu: [^.]*\(cần tải tệp đính kèm của văn bản [^)]*\)\.")
NHAN_KHONG_SO = "Phụ lục (không đánh số)"


def _mo_rong(dau: str, cuoi: str) -> list[str]:
    if dau in _LA_MA and cuoi in _LA_MA and _LA_MA.index(dau) < _LA_MA.index(cuoi):
        return _LA_MA[_LA_MA.index(dau) : _LA_MA.index(cuoi) + 1]
    if dau.isdigit() and cuoi.isdigit() and int(dau) < int(cuoi) <= int(dau) + 30:
        w = len(dau)
        return [str(i).zfill(w) for i in range(int(dau), int(cuoi) + 1)]
    return [dau, cuoi]


def _chuan(nhan: str) -> str:
    """'01' và '1' coi là một; giữ chữ hoa/thường của hậu tố ('Ia' khác 'IA' cũng coi là một)."""
    n = nhan.strip().upper()
    return str(int(n)) if n.isdigit() else n


def phu_luc_duoc_nhac(cac_doan: list[str]) -> list[str]:
    """Nhãn phụ lục ('I', '2', ... hoặc '' nếu không đánh số) mà các đoạn (Điều, phần mở đầu...) nhắc tới
    là phụ lục kèm theo chính văn bản này. Giữ thứ tự xuất hiện, không trùng."""
    out: list[str] = []
    for doan in cac_doan:
        # Phần trong ngoặc kép “...” là lời trích văn bản khác (sửa đổi, đính chính, chú thích VBHN):
        # 'Phụ lục I ban hành kèm theo Thông tư này' trong đó là phụ lục của văn bản được trích, không phải của văn bản này.
        doan = _RE_TRICH.sub(" ", doan)
        for cau in re.split(r"(?<=[.;:])\s+|\n", doan):
            if not _RE_PL.search(cau):
                continue
            if not _RE_KEM_THEO_NAY.search(cau):
                if _RE_DINH_KEM.search(cau) and "" not in out:
                    out.append("")  # 'Chi tiết theo phụ lục đính kèm': phụ lục không đánh số của văn bản này
                continue
            co_so = False
            for m in _RE_DANH_SACH.finditer(cau):
                phan = re.split(r"\s*(,|và|đến|tới|-|–)\s*(?:[Pp]hụ lục\s+)?", m.group(1))
                nhan = [p for p in phan[0::2] if p]
                noi = phan[1::2]
                ds: list[str] = [nhan[0]]
                for i, n in enumerate(nhan[1:]):
                    if noi[i] in ("đến", "tới", "-", "–"):
                        ds = ds[:-1] + _mo_rong(ds[-1], n)
                    else:
                        ds.append(n)
                for n in ds:
                    co_so = True
                    if n not in out:
                        out.append(n)
            if not co_so and "" not in out:
                out.append("")
    return out


def phu_luc_thieu(duoc_nhac: list[str], hien_co: list[str | None]) -> list[str]:
    """Nhãn được nhắc mà chưa có. Phụ lục không số chỉ thiếu khi văn bản chưa có phụ lục nào.
    Nếu văn bản có phụ lục không số (ví dụ nhập từ tệp không có tiêu đề) thì không suy được nhãn nào thiếu."""
    co = {_chuan(x) for x in hien_co if x}
    if any(not x for x in hien_co):
        return []
    thieu = []
    for n in duoc_nhac:
        if n == "":
            if not hien_co:
                thieu.append(NHAN_KHONG_SO)
        elif _chuan(n) not in co:
            thieu.append(f"Phụ lục {n}")
    return thieu


def cau_canh_bao(so_ky_hieu: str, thieu: list[str]) -> str:
    return (
        f"Chưa có trong bản đang lưu: {', '.join(thieu)} "
        f"(cần tải tệp đính kèm của văn bản {so_ky_hieu})."
    )


def cap_nhat_meta(meta: dict, duoc_nhac: list[str], hien_co: list[str | None]) -> dict:
    """Ghi tên phụ lục còn thiếu vào cảnh báo và cờ thieu_phu_luc. Chỉ đổi khi văn bản có nhắc tới phụ lục
    của chính nó; nếu không thấy câu nhắc nào thì giữ nguyên cờ và cảnh báo cũ."""
    if not duoc_nhac:
        # Không có câu nào trong Điều nhắc tới phụ lục của chính văn bản: bỏ cờ và cảnh báo đoán từ toàn văn
        # lúc thu thập (thường do câu trích văn bản khác, chú thích văn bản hợp nhất). Cảnh báo về tệp đính kèm giữ nguyên.
        cb = meta.get("canh_bao") or ""
        if _RE_THIEU_CU.search(cb) or _RE_THIEU_MOI.search(cb):
            meta = dict(meta)
            meta["canh_bao"] = _RE_THIEU_MOI.sub("", _RE_THIEU_CU.sub("", cb)).strip() or None
            meta["thieu_phu_luc"] = 0
        return meta
    meta = dict(meta)
    thieu = phu_luc_thieu(duoc_nhac, hien_co)
    cb = _RE_THIEU_MOI.sub("", _RE_THIEU_CU.sub("", meta.get("canh_bao") or "")).strip()
    if thieu:
        cb = " ".join(filter(None, [cau_canh_bao(meta.get("so_ky_hieu") or "", thieu), cb]))
    meta["canh_bao"] = cb or None
    meta["thieu_phu_luc"] = int(bool(thieu))
    return meta


def nhan_thieu_tu_canh_bao(canh_bao: str | None) -> list[str]:
    m = re.search(r"Chưa có trong bản đang lưu: ([^(]*)\(", canh_bao or "")
    return [x.strip() for x in m.group(1).split(",")] if m else []


def khop_nhan(a: str, b: str) -> bool:
    return _chuan(re.sub(r"^phu luc\s*", "", bo_dau(a), flags=re.I)) == _chuan(
        re.sub(r"^phu luc\s*", "", bo_dau(b), flags=re.I)
    )
