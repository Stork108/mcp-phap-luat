"""Đọc chữ từ tệp văn bản (.txt, .docx, .html, .pdf, .xlsx) mà không sửa nội dung."""

from __future__ import annotations

from pathlib import Path


class UnsupportedFile(Exception):
    pass


def _o_cua_hang(row, table) -> list:
    """Các ô của một hàng bảng Word.

    Một số bản Word (ví dụ Nghị định 96/2016/NĐ-CP tải từ timluat.vn) có ô gộp dọc trỏ tới
    cột mà hàng trên không có, làm python-docx báo lỗi. Khi đó đọc thẳng từng ô của hàng.
    """
    try:
        return list(row.cells)
    except ValueError:
        from docx.table import _Cell

        return [_Cell(tc, table) for tc in row._tr.tc_lst]


def _docx_text(path: Path) -> str:
    from docx import Document  # python-docx
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    doc = Document(str(path))
    out: list[str] = []
    body = doc.element.body
    for child in body.iterchildren():
        tag = child.tag.rsplit("}", 1)[-1]
        if tag == "p":
            out.append(Paragraph(child, doc).text)
        elif tag == "tbl":
            table = Table(child, doc)
            for row in table.rows:
                cells = []
                for cell in _o_cua_hang(row, table):
                    t = cell.text.strip()
                    if not cells or cells[-1] != t:  # ô gộp lặp lại
                        cells.append(t)
                out.append(" | ".join(cells))
    return "\n".join(out)


def _html_text(path: Path) -> str:
    from bs4 import BeautifulSoup

    raw = path.read_bytes()
    soup = BeautifulSoup(raw, "html.parser")
    for tag in soup(["script", "style", "noscript"]):
        tag.decompose()
    return soup.get_text("\n")


def _pdf_text(path: Path) -> str:
    from pypdf import PdfReader

    reader = PdfReader(str(path))
    return "\n".join((page.extract_text() or "") for page in reader.pages)


def _o_xlsx(v) -> str:
    from datetime import date, datetime

    if v is None:
        return ""
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    if isinstance(v, datetime):
        return v.date().isoformat() if not (v.hour or v.minute or v.second) else v.isoformat(sep=" ")
    if isinstance(v, date):
        return v.isoformat()
    return str(v).strip()


def _xlsx_text(path: Path) -> str:
    """Mỗi dòng bảng tính thành một dòng chữ, các ô ngăn bằng ' | ' (như bảng trong .docx).
    Lấy giá trị đã tính của công thức; bỏ dòng trống. Nhiều trang tính thì ghi tên trang ở đầu mỗi trang."""
    from openpyxl import load_workbook

    wb = load_workbook(str(path), read_only=True, data_only=True)
    out: list[str] = []
    try:
        for ws in wb.worksheets:
            if len(wb.worksheets) > 1:
                out.append(f"[Trang tính: {ws.title}]")
            for row in ws.iter_rows(values_only=True):
                cells = [_o_xlsx(v) for v in row]
                while cells and not cells[-1]:
                    cells.pop()
                if any(cells):
                    out.append(" | ".join(cells))
    finally:
        wb.close()
    return "\n".join(out)


def read_text(path: str | Path) -> tuple[str, list[str]]:
    """Trả về (chữ, cảnh báo)."""
    p = Path(path)
    ext = p.suffix.lower()
    warnings: list[str] = []
    if ext in (".txt", ".md"):
        text = p.read_text(encoding="utf-8-sig")
    elif ext == ".docx":
        text = _docx_text(p)
    elif ext in (".html", ".htm"):
        text = _html_text(p)
    elif ext == ".pdf":
        text = _pdf_text(p)
        warnings.append(
            "Chữ được đọc từ PDF có thể sai dòng hoặc thiếu dấu; cần đối chiếu bản gốc trước khi trích dẫn."
        )
        if len(text.strip()) < 200:
            warnings.append("PDF gần như không có lớp chữ (có thể là bản scan), chưa đọc được nội dung.")
    elif ext == ".xlsx":
        text = _xlsx_text(p)
        warnings.append("Bảng tính được chuyển thành chữ theo dòng; cần đối chiếu bản gốc với bảng lớn hoặc ô gộp.")
    elif ext == ".doc":
        raise UnsupportedFile("Tệp .doc (Word cũ) chưa hỗ trợ: mở bằng Word và lưu lại dạng .docx.")
    elif ext == ".xls":
        raise UnsupportedFile("Tệp .xls (Excel cũ) chưa hỗ trợ: mở bằng Excel và lưu lại dạng .xlsx.")
    else:
        raise UnsupportedFile(f"Chưa hỗ trợ định dạng {ext}")
    return text, warnings
