from pathlib import Path

from phapluat.extract import read_text


def test_docx_o_gop_doc_loi_van_doc_duoc(tmp_path: Path):
    """Ô gộp dọc trỏ tới cột mà hàng trên không có (gặp ở bản Word NĐ 96/2016/NĐ-CP)."""
    from docx import Document
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn

    d = Document()
    d.add_paragraph("Điều 1. Phạm vi")
    t = d.add_table(rows=2, cols=3)
    t.cell(0, 0).text = "A"
    t.cell(1, 0).text = "B"
    t.cell(1, 1).text = "C"
    t.cell(1, 2).text = "D"
    # Hàng trên chỉ còn 2 ô, ô thứ 3 của hàng dưới lại khai báo gộp dọc với ô bên trên.
    tr0 = t.rows[0]._tr
    tr0.remove(tr0.tc_lst[-1])
    tcPr = t.rows[1]._tr.tc_lst[2].get_or_add_tcPr()
    vm = OxmlElement("w:vMerge")
    tcPr.append(vm)
    assert vm.get(qn("w:val")) is None  # tiếp nối gộp
    p = tmp_path / "loi.docx"
    d.save(str(p))

    text, _ = read_text(p)
    assert "Điều 1. Phạm vi" in text
    assert "B | C | D" in text
