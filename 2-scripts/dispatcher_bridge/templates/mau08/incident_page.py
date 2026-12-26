"""Mẫu số 08 - Sổ tiếp nhận và xử lý thông tin báo cháy, báo tình huống CNCH. A4 nằm ngang.

3 loại trang:
  build_incident_page : nội dung 1 vụ (ca trực, 8 mục, khối chữ ký)  <- mỗi dòng data = 1 trang
  build_cover_page    : bìa sổ
  build_notes_page    : trang ghi chú cuối sổ
"""

from docx.enum.table import WD_ROW_HEIGHT_RULE, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Cm, Emu

from .docx_utils import add_border_frame, add_corner_text_box, add_line, add_text, remove_cell_borders, set_paragraph_spacing

CENTER = WD_ALIGN_PARAGRAPH.CENTER
JUSTIFY = WD_ALIGN_PARAGRAPH.JUSTIFY

SIGNATURE_SPACE_CM = 2.5   # chiều cao hàng trống để ký tay

SHIFT_LINE = (
    "Ca trực từ {shift_start_hour} giờ {shift_start_minute} phút, ngày {shift_start_day} tháng {shift_start_month} "
    "năm {shift_start_year} đến {shift_end_hour} giờ {shift_end_minute} phút, ngày {shift_end_day} "
    "tháng {shift_end_month} năm {shift_end_year}."
)

ITEMS = [
    "1. Thời gian nhận thông tin báo cháy, báo tình huống cứu nạn, cứu hộ: {received_hour} giờ {received_minute} phút, "
    "ngày {received_day} tháng {received_month} năm {received_year}.",
    "2. Hình thức tiếp nhận thông tin báo cháy, báo tình huống cứu nạn, cứu hộ (Qua Hệ thống tổng đài tiếp nhận cuộc gọi "
    "từ số điện thoại 113, 114, 115/số điện thoại của đơn vị/hệ thống Cơ sở dữ liệu về phòng cháy, chữa cháy, cứu nạn, "
    "cứu hộ và truyền tin báo cháy/ứng dụng báo cháy/do người dân trực tiếp đến báo): {reception_method}.",
    "3. Họ tên, địa chỉ, số điện thoại (nếu có) của người báo cháy, báo tình huống cứu nạn, cứu hộ: {reporter_info}.",
    "4. Địa chỉ, thời gian xảy ra cháy, tai nạn, sự cố: {incident_location_time}.",
    "5. Loại hình xảy ra cháy, tai nạn, sự cố: {incident_type}.",
    "6. Thông tin cơ bản về đám cháy, tai nạn, sự cố (Quy mô đám cháy, tai nạn, sự cố; số lượng, tình trạng người bị mắc "
    "kẹt trong đám cháy, tai nạn, sự cố; nguy cơ cháy lan, nguy cơ sụp đổ…): {incident_basic_info}.",
    "7. Những thông tin khác liên quan đến đám cháy, tai nạn, sự cố: {other_info}.",
    "8. Kết quả thực hiện nhiệm vụ sau khi huy động lực lượng, phương tiện đi chữa cháy, cứu nạn, cứu hộ: {execution_result}.",
]

NOTES = [
    "(1) Tên đơn vị cấp trên trực tiếp quản lý;",
    "(2) Đơn vị trực tiếp nhận và xử lý thông tin báo cháy, báo tình huống cứu nạn, cứu hộ;",
    "(3) Trực chỉ huy chữa cháy, cứu nạn, cứu hộ (Đội trưởng, Phó Đội trưởng)./.",
]


# --- Trang nội dung 1 vụ -------------------------------------------------------
def _build_heading_and_items(doc):
    add_text(doc, "NỘI DUNG TIẾP NHẬN VÀ XỬ LÝ THÔNG TIN BÁO CHÁY, BÁO TÌNH HUỐNG CỨU NẠN, CỨU HỘ",
             size=13, bold=True, align=CENTER, after=10)
    add_text(doc, SHIFT_LINE, size=13, align=JUSTIFY, after=8)
    for item in ITEMS:
        add_text(doc, item, size=13, align=JUSTIFY, after=3)


def _build_signature_block(doc):
    """3 hàng x 2 cột: chức danh | khoảng trống để ký | họ tên."""
    table = doc.add_table(rows=3, cols=2)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.rows[1].height = Cm(SIGNATURE_SPACE_CM)
    table.rows[1].height_rule = WD_ROW_HEIGHT_RULE.AT_LEAST
    for row in table.rows:
        for cell, width in zip(row.cells, (12, 13)):
            remove_cell_borders(cell)
            cell.width = Cm(width)

    left, right = table.rows[0].cells
    add_text(left, "TRỰC CHỈ HUY", size=13, bold=True, align=CENTER, after=0, reuse_first=True)
    add_text(left, "{duty_commander_title}", size=13, bold=True, align=CENTER, after=0)
    add_text(left, "(Ký, ghi rõ họ tên)", size=12, italic=True, align=CENTER, after=0)
    add_text(right, "CÁN BỘ", size=13, bold=True, align=CENTER, after=0, reuse_first=True)
    add_text(right, "TRỰC TIẾP NHẬN VÀ XỬ LÝ THÔNG TIN", size=13, bold=True, align=CENTER, after=0)
    add_text(right, "(Ký, ghi rõ họ tên)", size=12, italic=True, align=CENTER, after=0)

    left, right = table.rows[2].cells
    add_text(left, "{duty_commander_rank} {duty_commander_name}", size=13, bold=True, align=CENTER,
             after=0, reuse_first=True)
    add_text(right, "{officer_rank} {officer_name}", size=13, bold=True, align=CENTER, after=0, reuse_first=True)


def build_incident_page(doc, values=None):
    _build_heading_and_items(doc)
    _build_signature_block(doc)


# --- Bìa sổ ----------------------------------------------------------------------
def build_cover_page(doc, values=None):
    anchor = doc.add_paragraph()          # đoạn neo cho khung viền + hộp nổi "Mẫu số 08"
    set_paragraph_spacing(anchor)
    section = doc.sections[0]
    usable_width = Emu(section.page_width - section.left_margin - section.right_margin).cm
    usable_height = Emu(section.page_height - section.top_margin - section.bottom_margin).cm
    add_border_frame(anchor, usable_width, usable_height, thickness_pt=1.25)
    add_corner_text_box(anchor, "Mẫu số 08", size=13, bold=True)

    add_text(doc, "CỘNG HOÀ XÃ HỘI CHỦ NGHĨA VIỆT NAM", size=14, bold=True, align=CENTER, after=0)
    motto = add_text(doc, "Độc lập - Tự do - Hạnh phúc", size=14, bold=True, align=CENTER, after=70)
    add_line(motto, width_cm=6, offset_cm=0.625)
    add_text(doc, "{parent_agency}", size=14, bold=True, align=CENTER, after=0)
    add_text(doc, "{unit_name}", size=14, bold=True, align=CENTER, after=70)
    add_text(doc, "SỔ TIẾP NHẬN VÀ XỬ LÝ", size=16, bold=True, align=CENTER, after=0)
    add_text(doc, "THÔNG TIN BÁO CHÁY, BÁO TÌNH HUỐNG CỨU NẠN, CỨU HỘ", size=16, bold=True, align=CENTER, after=0)
    add_text(doc, "NĂM {log_year}", size=16, bold=True, align=CENTER, after=0)


# --- Trang ghi chú cuối sổ ------------------------------------------------------
def build_notes_page(doc, values=None):
    add_text(doc, "Ghi chú:", size=13, bold=True, italic=True, after=8)
    for note in NOTES:
        add_text(doc, note, size=12, italic=True, after=4)
