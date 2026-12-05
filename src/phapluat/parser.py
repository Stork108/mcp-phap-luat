"""Tách văn bản pháp luật thành Phần/Chương/Mục/Điều/Khoản/Điểm/Phụ lục.

Nguyên tắc: không sửa một chữ nào của nguyên văn. Mỗi đơn vị giữ nguyên văn
của cả đơn vị (Điều gồm cả các Khoản bên trong), ghép từ đúng các dòng gốc.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from .textnorm import nfc

# Thứ tự điểm theo cách đánh số văn bản Việt Nam (không có f, j, w, z).
DIEM_ORDER = list("abcdđeghiklmnopqrstuvxy")

LEVEL = {
    "phan": 1,
    "chuong": 2,
    "muc": 3,
    "tieu_muc": 4,
    "dieu": 5,
    "khoan": 6,
    "diem": 7,
}

TEN_LOAI = {
    "phan": "Phần",
    "chuong": "Chương",
    "muc": "Mục",
    "tieu_muc": "Tiểu mục",
    "dieu": "Điều",
    "khoan": "Khoản",
    "diem": "Điểm",
    "phu_luc": "Phụ lục",
    "mau": "Mẫu số",
    "de_muc": "Mục",
    "mo_dau": "Phần mở đầu",
    "ket": "Phần kết",
    "chu_thich": "Chú thích",
}

RE_PHAN = re.compile(r"^(PHẦN|Phần)\s+(THỨ\s+|thứ\s+)?([A-ZÀ-Ỹa-zà-ỹ0-9IVXLCDM]+)\b\.?\s*(.*)$")
RE_CHUONG = re.compile(r"^(CHƯƠNG|Chương)\s+([IVXLCDM]+|\d+)\b\.?\s*(.*)$")
RE_MUC = re.compile(r"^(MỤC|Mục)\s+(\d+)\b\.?\s*(.*)$")
RE_TIEU_MUC = re.compile(r"^(TIỂU MỤC|Tiểu mục)\s+(\d+)\b\.?\s*(.*)$")
# "Điều 5. Tên điều" hoặc dòng chỉ có "Điều 5" (Hiến pháp, nghị quyết sửa đổi Hiến pháp không có dấu chấm).
RE_DIEU = re.compile(r"^Điều\s+(\d+[a-zđ]?)\s*(?:[.:]\s*(.*)|$)")
RE_KHOAN = re.compile(r"^(\d+[a-zđ]?)\.(?:\[\d+\]\s*|\s+)\S")  # "1.[5] ..." trong văn bản hợp nhất
RE_DIEM = re.compile(r"^([a-zđ])(\d?)\)(?:\[\d+\]\s*|\s+)\S")
RE_PHU_LUC = re.compile(r"^(PHỤ LỤC|Phụ lục|Phụ Lục)\b\s*([IVXLCDM]+|\d+)?\s*[.:]?\s*(.*)$")
RE_PHU_LUC_SO = re.compile(
    r"^(?:Phụ lục|Phụ Lục)\s*([IVXLCDM]+[A-Za-z]?(?![A-Za-zÀ-ỹ])|\d+[a-z]?(?:\.\d+)*)?\s*[.:]?\s*(.*)$"
)
RE_MAU = re.compile(r"^(MẪU SỐ|Mẫu số)\s*[:.]?\s*(\d+[0-9A-Za-zĐđ./\-]*)\s*[.:]?\s*(.*)$")
RE_CHU_THICH = re.compile(r"^\[\d+\]")
RE_KET = re.compile(r"^(Nơi nhận\s*:|XÁC THỰC VĂN BẢN HỢP NHẤT|.{0,40}(này|này đã) (được|đã được) Quốc hội .*thông qua)")


@dataclass
class Unit:
    loai: str
    so: str | None
    tieu_de: str | None
    lines: list[str] = field(default_factory=list)
    children: list["Unit"] = field(default_factory=list)
    parent: "Unit | None" = None
    cap: int = 0  # cấp đề mục (chỉ dùng khi tách văn bản không chia Điều)

    @property
    def noi_dung(self) -> str:
        return "\n".join(self.lines).strip("\n")

    def nhan(self) -> str:
        ten = TEN_LOAI.get(self.loai, self.loai)
        return f"{ten} {self.so}" if self.so else ten

    def duong_dan(self) -> str:
        parts = []
        u: Unit | None = self
        while u is not None:
            parts.append(u.nhan())
            u = u.parent
        return " > ".join(reversed(parts))


@dataclass
class ParsedDocument:
    units: list[Unit]  # đơn vị cấp cao nhất, theo thứ tự
    header: dict

    def walk(self):
        """Duyệt mọi đơn vị theo thứ tự xuất hiện (tiền thứ tự)."""
        stack = list(reversed(self.units))
        while stack:
            u = stack.pop()
            yield u
            stack.extend(reversed(u.children))


def _khoan_hop_le(so: str, last: str | None) -> bool:
    """Chỉ nhận số khoản theo đúng thứ tự (1, 2, 3... hoặc 2a sau 2) để tránh nhận nhầm."""
    m = re.match(r"(\d+)([a-zđ]?)$", so)
    if not m:
        return False
    n, suffix = int(m.group(1)), m.group(2)
    if last is None:
        return n == 1 and not suffix
    lm = re.match(r"(\d+)([a-zđ]?)$", last)
    ln = int(lm.group(1))
    if suffix:
        return n == ln  # 2a ngay sau 2
    return n == ln + 1


def _diem_hop_le(chu: str, last: str | None) -> bool:
    if chu not in DIEM_ORDER:
        return False
    if last is None:
        return chu == "a"
    last_chu = last[0]
    if chu == last_chu:
        return True  # điểm a1), a2)... sau điểm a)
    return DIEM_ORDER.index(chu) == DIEM_ORDER.index(last_chu) + 1


def _is_title_line(line: str) -> bool:
    s = line.strip()
    if not s or len(s) > 200:
        return False
    letters = [c for c in s if c.isalpha()]
    return bool(letters) and sum(c.isupper() for c in letters) / len(letters) > 0.8


def _la_tieu_de_phu_luc(s: str) -> re.Match | None:
    """Dòng tiêu đề phụ lục. 'PHỤ LỤC ...' viết hoa luôn là tiêu đề; 'Phụ lục I' viết thường (vbpl.vn
    hay hiển thị vậy) chỉ là tiêu đề khi đứng riêng: không kèm gì, kèm tên viết hoa, hoặc '(Kèm theo ...)'.
    Câu thường như 'Phụ lục kèm theo Quy chế này gồm...' không phải tiêu đề."""
    if s.startswith("PHỤ LỤC"):
        return RE_PHU_LUC.match(s)
    if len(s) > 200:
        return None
    m = RE_PHU_LUC_SO.match(s)
    if not m:
        return None
    rest = re.sub(r"^(\[\d+\]\s*)+", "", m.group(2).strip())  # 'Phụ lục IV[5]' trong văn bản hợp nhất
    if not rest or rest.startswith("(") or _is_title_line(rest):
        return m
    return None


RE_DONG_KY = re.compile(
    r"^(\(Đã ký\)|\(đã ký\)|(KT|TM|Q|TL|TUQ)\.\s+\S|(PHÓ )?THỦ TƯỚNG$|(THỨ|BỘ) TRƯỞNG$|(PHÓ )?CHỦ TỊCH( QUỐC HỘI)?$)"
)
RE_KEM_THEO_PL = re.compile(r"^\((Ban hành )?[Kk]èm theo\b")


def _co_kem_theo_phia_sau(lines: list[str], i: int) -> bool:
    """Trong 3 dòng có chữ ngay sau dòng i có '(Ban hành kèm theo ...)' / '(Kèm theo ...)': dấu hiệu
    chắc chắn của tiêu đề phụ lục, kể cả khi phụ lục đứng trước khối xác thực của văn bản hợp nhất."""
    sau = [x.strip() for x in lines[i + 1 : i + 8] if x.strip()][:3]
    return any(RE_KEM_THEO_PL.match(x) for x in sau)


def _mo_phu_luc(m: re.Match) -> "Unit":
    if m.re is RE_PHU_LUC:
        return Unit("phu_luc", m.group(2), m.group(3) or None)
    return Unit("phu_luc", m.group(1), re.sub(r"^(\[\d+\]\s*)+", "", m.group(2).strip()) or None)


def parse_text(text: str) -> ParsedDocument:
    text = nfc(text).replace("\r\n", "\n").replace("\r", "\n")
    raw_lines = text.split("\n")

    roots: list[Unit] = []
    stack: list[Unit] = []
    mo_dau = Unit("mo_dau", None, None)
    started = False
    in_phu_luc = False
    sau_xac_thuc = False  # đã qua dòng "XÁC THỰC VĂN BẢN HỢP NHẤT"
    pending_title: Unit | None = None  # Chương/Phần/Mục chờ dòng tiêu đề kế tiếp

    def open_unit(u: Unit, level: int) -> None:
        nonlocal stack
        while stack and LEVEL.get(stack[-1].loai, 0) >= level:
            stack.pop()
        if stack:
            u.parent = stack[-1]
            stack[-1].children.append(u)
        else:
            roots.append(u)
        stack.append(u)

    def open_top(u: Unit) -> None:
        nonlocal stack
        stack = []
        roots.append(u)
        stack.append(u)

    def nearest(loai: str) -> Unit | None:
        for u in reversed(stack):
            if u.loai == loai:
                return u
        return None

    da_ky = False  # đã gặp dòng ký (phần ký nằm trong Điều cuối khi văn bản không có 'Nơi nhận')
    for i_dong, line in enumerate(raw_lines):
        s = line.strip()
        # Khối ký thường là bảng chuyển thành chữ: " | XÁC THỰC VĂN BẢN HỢP NHẤT"
        s_ket = re.sub(r"^\|\s*", "", s)
        opened: Unit | None = None
        if started and s and RE_DONG_KY.match(s):
            da_ky = True

        if s:
            m_pl = _la_tieu_de_phu_luc(s)
            if m_pl and not s.startswith("PHỤ LỤC") and not (
                started
                and (
                    (stack and stack[0].loai in ("ket", "phu_luc", "mau", "chu_thich"))
                    or da_ky
                    or _co_kem_theo_phia_sau(raw_lines, i_dong)
                )
            ):
                m_pl = None  # 'Phụ lục' viết thường chỉ nhận sau phần ký, giữa các phụ lục, hoặc có '(Kèm theo...)'
            m_mau = RE_MAU.match(s)
            if in_phu_luc and s_ket.startswith("XÁC THỰC VĂN BẢN HỢP NHẤT"):
                # Văn bản hợp nhất đặt phụ lục trước khối xác thực: khối xác thực và chú thích không thuộc phụ lục.
                in_phu_luc = False
                m_pl = m_mau = None
            if m_mau and started and len(s) <= 150 and stack and stack[0].loai in ("ket", "phu_luc", "mau"):
                # Biểu mẫu kèm theo, sau phần ký: tách riêng từng mẫu (trong phụ lục thì là con của phụ lục).
                opened = Unit("mau", m_mau.group(2), m_mau.group(3) or None)
                if stack[0].loai == "phu_luc":
                    stack = [stack[0]]
                    opened.parent = stack[0]
                    stack[0].children.append(opened)
                    stack.append(opened)
                else:
                    open_top(opened)
                in_phu_luc = True
                pending_title = None if opened.tieu_de else opened
            elif m_pl and started:
                opened = _mo_phu_luc(m_pl)
                open_top(opened)
                in_phu_luc = True
                started = True
                pending_title = None if opened.tieu_de else opened
            elif not in_phu_luc and started and stack and (
                stack[0].loai == "chu_thich"
                or (stack[0].loai == "ket" and (sau_xac_thuc or RE_CHU_THICH.match(s)))
            ):
                # Chú thích cuối văn bản hợp nhất (sau "XÁC THỰC VĂN BẢN HỢP NHẤT", hoặc các dòng "[n]" sau
                # phần ký) trích "Điều ..." của luật khác: không tách thành Điều của văn bản này.
                # Văn bản thường có quy chế, quy định kèm theo sau "Nơi nhận" vẫn được tách Điều như cũ.
                if RE_CHU_THICH.match(s):
                    opened = Unit("chu_thich", s[1:s.index("]")], None)
                    open_top(opened)
                pending_title = None
            elif not in_phu_luc:
                m = None
                if started and RE_KET.match(s_ket):
                    sau_xac_thuc = sau_xac_thuc or s_ket.startswith("XÁC THỰC VĂN BẢN HỢP NHẤT")
                    opened = Unit("ket", None, None)
                    open_top(opened)
                    pending_title = None
                elif (m := RE_PHAN.match(s)) and _is_title_line(s[:12]):
                    opened = Unit("phan", m.group(3), m.group(4) or None)
                elif (m := RE_CHUONG.match(s)):
                    opened = Unit("chuong", m.group(2), m.group(3) or None)
                elif (m := RE_MUC.match(s)) and started:
                    opened = Unit("muc", m.group(2), m.group(3) or None)
                elif (m := RE_TIEU_MUC.match(s)) and started:
                    opened = Unit("tieu_muc", m.group(2), m.group(3) or None)
                elif (m := RE_DIEU.match(s)):
                    opened = Unit("dieu", m.group(1), m.group(2) or None)
                else:
                    dieu = nearest("dieu")
                    if dieu is not None and stack and stack[-1].loai != "ket":
                        mk = RE_KHOAN.match(s)
                        md = RE_DIEM.match(s)
                        khoan_children = [c for c in dieu.children if c.loai == "khoan"]
                        last_khoan = khoan_children[-1].so if khoan_children else None
                        if mk and _khoan_hop_le(mk.group(1), last_khoan):
                            opened = Unit("khoan", mk.group(1), None)
                        elif md:
                            khoan = nearest("khoan")
                            parent = khoan if khoan is not None else dieu
                            diem_children = [c for c in parent.children if c.loai == "diem"]
                            last_diem = diem_children[-1].so if diem_children else None
                            so = md.group(1) + md.group(2)
                            if _diem_hop_le(md.group(1), last_diem):
                                opened = Unit("diem", so, None)
                if opened is not None and opened.loai in LEVEL:
                    open_unit(opened, LEVEL[opened.loai])
                    started = True
                    if opened.loai in ("phan", "chuong", "muc", "tieu_muc") and not opened.tieu_de:
                        pending_title = opened
                    else:
                        pending_title = None
                elif opened is None and pending_title is not None and _is_title_line(s):
                    pending_title.tieu_de = s
                    pending_title = None
                elif opened is None:
                    pending_title = None
            elif pending_title is not None and opened is None and _is_title_line(s):
                pending_title.tieu_de = s
                pending_title = None

        # Gắn dòng vào mọi đơn vị đang mở (nguyên văn), hoặc phần mở đầu.
        if not started:
            mo_dau.lines.append(line)
        else:
            for u in stack:
                u.lines.append(line)

    units = roots
    if any(x.strip() for x in mo_dau.lines):
        units = [mo_dau] + roots
    if not any(u.loai == "dieu" for u in ParsedDocument(units, {}).walk()):
        de_muc = _tach_de_muc(raw_lines)
        if de_muc is not None:
            units = de_muc
    return ParsedDocument(units=units, header=extract_header(raw_lines))


# ---------------------------------------------------------------------------
# Văn bản không chia Điều (hướng dẫn, công văn...): tách theo đề mục I, II / 1, 2 / 1.1 / 1.1.1 / a)

_LA_MA = ["I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X", "XI", "XII", "XIII", "XIV", "XV",
          "XVI", "XVII", "XVIII", "XIX", "XX", "XXI", "XXII", "XXIII", "XXIV", "XXV"]
RE_DM_LA_MA = re.compile(r"^([IVXL]+)\.\s+\S")
RE_DM_SO = re.compile(r"^(\d+(?:\.\d+){0,2})\.?\s+\S")
RE_DM_CHU = re.compile(r"^([a-zđ])\)\s+\S")


def _de_muc_hop_le(cap: int, so: str, anh: list[Unit], cha: Unit | None) -> bool:
    """Số đề mục phải đi đúng thứ tự so với đề mục cùng cấp trước đó (để không nhận nhầm dòng thường)."""
    truoc = anh[-1].so if anh else None
    if cap == 1:
        return so == _LA_MA[_LA_MA.index(truoc) + 1] if truoc in _LA_MA[:-1] else (truoc is None and so == "I")
    if cap == 5:
        return _diem_hop_le(so, truoc)
    phan = so.split(".")
    if cap >= 3 and cha is not None and cha.cap == cap - 1 and phan[:-1] != cha.so.split("."):
        return False
    cuoi = int(phan[-1])
    return cuoi == 1 if truoc is None else cuoi == int(truoc.split(".")[-1]) + 1


def _tach_de_muc(raw_lines: list[str]) -> list[Unit] | None:
    """Trả về danh sách đơn vị, hoặc None nếu không thấy cấu trúc đề mục nào."""
    roots: list[Unit] = []
    stack: list[Unit] = []
    mo_dau = Unit("mo_dau", None, None)
    started = False
    tu_do = False  # sau 'Nơi nhận' hoặc trong phụ lục, mẫu: không tách tiếp

    for line in raw_lines:
        s = line.strip()
        opened: Unit | None = None
        m_pl = _la_tieu_de_phu_luc(s) if s and started else None
        if m_pl and not s.startswith("PHỤ LỤC") and not tu_do:
            m_pl = None  # 'Phụ lục' viết thường chỉ nhận sau phần ký hoặc giữa các phụ lục, mẫu
        if m_pl:
            opened = _mo_phu_luc(m_pl)
            stack = [opened]
            roots.append(opened)
            tu_do = True
        elif s and started and tu_do and RE_MAU.match(s) and len(s) <= 150:
            m = RE_MAU.match(s)
            opened = Unit("mau", m.group(2), m.group(3) or None)
            if stack and stack[0].loai == "phu_luc":
                opened.parent = stack[0]
                stack[0].children.append(opened)
                stack = [stack[0], opened]
            else:
                stack = [opened]
                roots.append(opened)
        elif s and started and not tu_do and (RE_KET.match(s) or s.startswith("Trên đây là")):
            opened = Unit("ket", None, None)
            stack = [opened]
            roots.append(opened)
            tu_do = True
        elif s and not tu_do:
            cap, so = 0, None
            if m := RE_DM_LA_MA.match(s):
                cap, so = 1, m.group(1)
            elif m := RE_DM_SO.match(s):
                so = m.group(1)
                cap = 2 + so.count(".")
            elif m := RE_DM_CHU.match(s):
                cap, so = 5, m.group(1)
            if cap and not (cap == 5 and not stack):
                cac_cha = [u for u in stack if u.cap and u.cap < cap]
                cha = cac_cha[-1] if cac_cha else None
                anh = [c for c in (cha.children if cha else roots) if c.loai == "de_muc" and c.cap == cap]
                if _de_muc_hop_le(cap, so, anh, cha):
                    opened = Unit("de_muc", so, None, cap=cap)
                    tieu_de = s[len(so) + 1:].strip().lstrip(".) ").strip()
                    if len(tieu_de) <= 200 and "\n" not in tieu_de:
                        opened.tieu_de = tieu_de or None
                    stack = [u for u in stack if u.cap and u.cap < cap]
                    if cha is not None:
                        opened.parent = cha
                        cha.children.append(opened)
                    else:
                        roots.append(opened)
                    stack.append(opened)
                    started = True
        if not started:
            mo_dau.lines.append(line)
        else:
            for u in stack:
                u.lines.append(line)
    if not any(u.loai == "de_muc" for u in roots):
        return None
    return ([mo_dau] if any(x.strip() for x in mo_dau.lines) else []) + roots


# ---------------------------------------------------------------------------
# Đọc thông tin văn bản từ phần đầu (chỉ là gợi ý, phải đối chiếu nguồn)

LOAI_VAN_BAN = [
    "VĂN BẢN HỢP NHẤT",
    "THÔNG TƯ LIÊN TỊCH",
    "BỘ LUẬT",
    "LUẬT",
    "PHÁP LỆNH",
    "NGHỊ ĐỊNH",
    "NGHỊ QUYẾT LIÊN TỊCH",
    "NGHỊ QUYẾT",
    "THÔNG TƯ",
    "QUYẾT ĐỊNH",
    "CHỈ THỊ",
    "LỆNH",
    "HƯỚNG DẪN",
]

CO_QUAN_PREFIX = (
    "QUỐC HỘI",
    "ỦY BAN THƯỜNG VỤ QUỐC HỘI",
    "UỶ BAN THƯỜNG VỤ QUỐC HỘI",
    "VĂN PHÒNG QUỐC HỘI",
    "CHÍNH PHỦ",
    "THỦ TƯỚNG CHÍNH PHỦ",
    "BỘ ",
    "NGÂN HÀNG NHÀ NƯỚC",
    "ỦY BAN NHÂN DÂN",
    "UỶ BAN NHÂN DÂN",
    "HỘI ĐỒNG NHÂN DÂN",
    "HỘI ĐỒNG THẨM PHÁN",
    "TÒA ÁN NHÂN DÂN TỐI CAO",
    "VIỆN KIỂM SÁT NHÂN DÂN TỐI CAO",
    "KIỂM TOÁN NHÀ NƯỚC",
)

RE_SO = re.compile(r"Số\s*[:.]?\s*(\d+[A-Za-zĐđ0-9./\-]*/[A-Za-zĐđ0-9./\-]+)")
RE_NGAY = re.compile(r"ngày\s+(\d{1,2})\s+tháng\s+(\d{1,2})\s+năm\s+(\d{4})", re.IGNORECASE)
RE_HIEU_LUC = re.compile(
    r"có hiệu lực(?: thi hành)?(?: kể)? từ ngày\s+(\d{1,2})\s+tháng\s+(\d{1,2})\s+năm\s+(\d{4})",
    re.IGNORECASE,
)


def _iso(d: str, m: str, y: str) -> str:
    return f"{int(y):04d}-{int(m):02d}-{int(d):02d}"


def extract_header(lines: list[str]) -> dict:
    head = [l.strip() for l in lines[:60] if l.strip()]
    out: dict = {}
    for l in head:
        m = RE_SO.search(l)
        if m:
            out["so_ky_hieu"] = m.group(1).rstrip(".")
            break
    for l in head:
        m = RE_NGAY.search(l)
        if m:
            out["ngay_ban_hanh"] = _iso(*m.groups())
            break
    for l in head:
        if l.upper() == l and any(l.startswith(p) for p in CO_QUAN_PREFIX):
            out["co_quan_ban_hanh"] = l
            break
    for l in head:
        for loai in LOAI_VAN_BAN:
            if l == loai or l.startswith(loai + " "):
                out["loai_van_ban"] = loai.capitalize()
                break
        if "loai_van_ban" in out:
            break
    if "loai_van_ban" in out:
        # Trích yếu: các dòng ngay sau tên loại văn bản, trước 'Căn cứ'.
        idx = next(i for i, l in enumerate(head) if l.startswith(out["loai_van_ban"].upper()))
        parts = []
        for l in head[idx + 1 : idx + 4]:
            if l.startswith(("Căn cứ", "CĂN CỨ", "Theo đề nghị", "QUYẾT", "Số")) or _is_title_line(l) is False and parts:
                break
            parts.append(l)
        if parts:
            ty = " ".join(parts)
            ty = ty[0] + ty[1:].lower() if ty.isupper() else ty
            out["trich_yeu"] = (out["loai_van_ban"] + " " + ty) if out["loai_van_ban"] in ("Luật", "Bộ luật", "Pháp lệnh") else ty
    full = "\n".join(lines)
    m = RE_HIEU_LUC.search(full)
    if m:
        out["ngay_hieu_luc"] = _iso(*m.groups())
    if "ngay_ban_hanh" not in out:
        # Luật, nghị quyết của Quốc hội ghi ngày thông qua ở cuối văn bản.
        tail = "\n".join(lines[-40:])
        m = re.search(r"thông qua ngày\s+(\d{1,2})\s+tháng\s+(\d{1,2})\s+năm\s+(\d{4})", tail)
        if m:
            out["ngay_ban_hanh"] = _iso(*m.groups())
    return out
