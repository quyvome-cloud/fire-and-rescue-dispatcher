"""One mobilization decision (letterhead -> signature block), A4 portrait."""

from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Cm, Pt

from .docx_utils import add_corner_text_box, add_line, add_run, add_text, remove_cell_borders

CENTER = WD_ALIGN_PARAGRAPH.CENTER
JUSTIFY = WD_ALIGN_PARAGRAPH.JUSTIFY

FIRST_LINE_INDENT = Cm(1)   # độ thụt đầu dòng; văn bản hành chính thường 1 - 1.27 cm


def add_indented(container, text, **kwargs):
    """add_text + thụt đầu dòng + canh đều hai bên (có thể ghi đè bằng align=...)."""
    kwargs.setdefault("align", JUSTIFY)
    paragraph = add_text(container, text, **kwargs)
    paragraph.paragraph_format.first_line_indent = FIRST_LINE_INDENT
    return paragraph

def _set_col_widths(table, widths_cm):
    table.autofit = False
    for col, w in zip(table.columns, widths_cm):
        col.width = Cm(w)
    for row in table.rows:
        for cell, w in zip(row.cells, widths_cm):
            cell.width = Cm(w)

def _build_form_label(doc):
    """Hộp nổi "Mẫu PC10" ở góc trên bên phải trang, nằm trong lề trên."""
    anchor = doc.add_paragraph()          # đoạn neo cho hộp nổi
    anchor.paragraph_format.space_before = Pt(0)
    anchor.paragraph_format.space_after = Pt(0)
    anchor.paragraph_format.line_spacing = Pt(1)   # cao đúng 1pt, gần như không chiếm chỗ
    add_corner_text_box(anchor, "Mẫu PC10", width_cm=3.0, height_cm=1.0, size=13, bold=True)

def _build_letterhead(doc):
    table = doc.add_table(rows=2, cols=2)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    _set_col_widths(table, (7, 10))   # trái, phải (cm)
    cells = [[table.cell(r, c) for c in range(2)] for r in range(2)]
    for row in cells:
        for cell in row:
            remove_cell_borders(cell)

    top_left, top_right = cells[0]
    add_text(top_left, "{parent_agency}", size=12, align=CENTER, after=0, reuse_first=True)
    unit_label = add_text(top_left, "{unit_name_head}", size=13, bold=True, align=CENTER, after=6)
    add_line(unit_label, width_cm=1.3, offset_cm=0.6)   # floating line; offset_cm = distance below the paragraph's top

    add_text(top_right, "CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM", size=13, bold=True, align=CENTER, after=0, reuse_first=True)
    motto = add_text(top_right, "Độc lập - Tự do - Hạnh phúc", size=13, bold=True, align=CENTER, after=6)
    add_line(motto, width_cm=5.6, offset_cm=0.6)

    add_text(cells[1][0], "Số:            /QĐ-{agency_abbreviation}", size=13, before=5, align=CENTER, reuse_first=True)
    add_text(cells[1][1], "{place_name}, ngày {issue_day} tháng {issue_month} năm {issue_year}",
             size=13, italic=True, before=5, align=CENTER, reuse_first=True)


def _build_title_and_legal_basis(doc):
    add_text(doc, "QUYẾT ĐỊNH", size=14, bold=True, before=5, align=CENTER, after=0)
    decision = add_text(doc, "Về việc {decision_subject}", size=13, bold=True, align=CENTER, after=0)
    add_line(decision, width_cm=5.3, offset_cm=0.6)
    add_text(doc, "{authority_title}", size=13, bold=True, before=10, align=CENTER, after=10)

    add_indented(doc, "Căn cứ Luật Phòng cháy, chữa cháy và cứu nạn, cứu hộ ngày 29 tháng 11 năm 2024;",
                 size=13, italic=True, after=4)
    add_indented(doc, "Căn cứ Nghị định số 105/2025/NĐ-CP ngày 15 tháng 5 năm 2025 của Chính phủ quy định chi tiết "
                      "một số điều và biện pháp thi hành Luật Phòng cháy, chữa cháy và cứu nạn, cứu hộ.",
                 size=13, italic=True, after=10)


def _show_mobilized_until(values):
    """Dòng "Thời gian huy động (nếu có)" chỉ có khi quyết định có số liệu Rút về.
    Bộ đọc dữ liệu đặt _hide_mobilized_until = "1" khi cột Rút về trống; mẫu trống (không có dữ liệu) vẫn giữ dòng."""
    return (values or {}).get("_hide_mobilized_until") != "1"


def _build_articles(doc, values=None):
    add_text(doc, "QUYẾT ĐỊNH:", size=13, bold=True, align=CENTER, after=8)   # không thụt

    add_indented(doc, "Điều 1.", size=13, bold=True, after=4)
    add_indented(doc, "Đề nghị đồng chí: {requested_person};", size=13, after=4)
    add_indented(doc, "Đại diện cho đơn vị: {represented_entity};", size=13, after=4)
    add_indented(doc, "Huy động ngay:", size=13, after=2)
    add_indented(doc, "- Lực lượng: {personnel_count} cán bộ, chiến sĩ;", size=13, after=2)
    add_indented(doc, "- Phương tiện: {vehicles}.", size=13, after=10)

    article_2 = add_indented(doc, "Điều 2. ", size=13, bold=True, after=4)
    add_run(article_2, "Quyết định này có hiệu lực kể từ {effective_hour} giờ {effective_minute} phút, "
                       "ngày {effective_day} tháng {effective_month} năm {effective_year}.", size=13)
    show_until = True
    add_indented(doc, "Lực lượng, phương tiện được huy động phải có mặt, tập kết tại: "
                      "{assembly_location} trước {report_by_hour} giờ {report_by_minute} phút, "
                      "ngày {report_by_day} tháng {report_by_month} năm {report_by_year}.", size=13,
                 after=4 if show_until else 12)
    if _show_mobilized_until(values):
        add_indented(doc, "Thời gian huy động (nếu có): đến {mobilized_until_hour} giờ {mobilized_until_minute} phút, "
                          "ngày {mobilized_until_day} tháng {mobilized_until_month} năm {mobilized_until_year}.",
                     size=13, after=12)
    else:            # không có số liệu "Rút về"
        add_indented(doc, "Thời gian huy động (nếu có): Không.", size=13, after=12)


def _has_other_recipients(values):
    """Dòng {other_recipients} chỉ có khi ký thay (KT. TRƯỞNG PHÒNG).
    Chưa biết chức danh (mẫu trống) thì vẫn giữ dòng để điền tay."""
    title = (values or {}).get("signer_title", "")
    return not title or "KT." in title.upper()


def _build_recipients_and_signature(doc, show_other_recipients=True):
    table = doc.add_table(rows=1, cols=2)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER

    left = table.cell(0, 0)
    remove_cell_borders(left)
    left.width = Cm(7.5)
    add_text(left, "Nơi nhận:", size=12, bold=True, italic=True, after=0, reuse_first=True)
    add_text(left, "- Như Điều {article_reference};", size=11, after=0)
    if show_other_recipients:
        add_text(left, "- {other_recipients};", size=11, after=0)
    add_text(left, "- Lưu: VT, {archive_drafting_unit}.", size=11, after=0)

    right = table.cell(0, 1)
    remove_cell_borders(right)
    right.width = Cm(9)
    add_text(right, "{signer_title}", size=13, bold=True, align=CENTER, reuse_first=True)
    add_text(right, "{signer_rank} {signer_name}", size=13, bold=True, align=CENTER, before=80, after=0)


def build_decision_page(doc, values=None):
    _build_form_label(doc)
    _build_letterhead(doc)
    _build_title_and_legal_basis(doc)
    _build_articles(doc, values)
    _build_recipients_and_signature(doc, show_other_recipients=_has_other_recipients(values))
