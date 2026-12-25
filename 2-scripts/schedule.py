"""Đọc lịch trực từ 1-input/lich_truc.xlsx.

Sheet "Lịch trực": mỗi dòng là một ca, mỗi cột là một vị trí hoặc một đội.
Sheet "Danh bạ" (không bắt buộc): cột "Họ tên" và "Số điện thoại".
"""
import re
import unicodedata
from datetime import date, datetime

from openpyxl import load_workbook

DATE_COL = "Ngày bắt đầu ca"
# tên cột -> vai trò hiển thị (lực lượng chung của Phòng)
DEPT_COLS = {
    "Lãnh đạo Phòng": "Lãnh đạo Phòng",
    "Đội CTCC và CNCH": "Trực chỉ huy cấp Đội",
    "Trực ban": "Trực ban",
    "Trực 114": "Trực 114",
    "Đội Tham mưu": "Đội Tham mưu",
    "Đội Công tác phòng cháy": "Đội Công tác phòng cháy",
    "Đội Hậu cần QLPTPCCC và CNCH": "Đội Hậu cần",
}
# tên cột -> khoá đội trên bản đồ
TEAM_COLS = {
    "Đội CS PCCC và CNCH trên sông": "tren song",
    "Đội CS PCCC và CNCH trên sông - KV Sóc Trăng": "tren song - soc trang",
}
for n in (1, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12):
    TEAM_COLS[f"Đội CC và CNCH KV số {n}"] = str(n)
for name, key in (("Cái Tắc", "cai tac"), ("Cây Dương", "cay duong"), ("Vị Thanh", "vi thanh"),
                  ("Sóc Trăng", "soc trang"), ("Vĩnh Châu", "vinh chau"), ("Trần Đề", "tran de"),
                  ("Ngã Năm", "nga nam"), ("Phú Tâm", "phu tam")):
    TEAM_COLS[f"Đội CC và CNCH KV {name}"] = key

PHONE_RE = re.compile(r"(0\d(?:[.\s]?\d){8,9})")
TITLE_RE = re.compile(r"^(phó|đội trưởng|trưởng|quyền|q\.)", re.IGNORECASE)


def text(value):
    if value is None:
        return ""
    return unicodedata.normalize("NFC", str(value)).strip()


def norm(value):
    return " ".join(text(value).split()).casefold()


def digits(value):
    return re.sub(r"\D", "", value)


def split_people(cell, phones):
    """Tách một ô: "A, B", "A; B", "A - B" là hai người; "A - Phó Đội trưởng" là chức vụ."""
    people = []
    for part in re.split(r"[,;\n]+|\s+[-–]\s+", text(cell)):
        match = PHONE_RE.search(part)
        phone = digits(match.group(1)) if match else ""
        name = " ".join(PHONE_RE.sub("", part).split()).strip(" -–:")
        if not name:
            if phone and people:
                people[-1]["ph"] = phone
        elif TITLE_RE.match(name) and people:
            people[-1]["r"] = name
        else:
            people.append({"n": name, "r": "", "p": "", "ph": phone or phones.get(norm(name), "")})
    return people


def parse_date(value):
    if isinstance(value, (datetime, date)):
        return value.strftime("%Y-%m-%d")
    for fmt in ("%d-%m-%Y", "%d/%m/%Y"):
        try:
            return datetime.strptime(text(value), fmt).strftime("%Y-%m-%d")
        except ValueError:
            pass
    return None


def read_phones(book):
    phones = {}
    if "Danh bạ" not in book.sheetnames:
        return phones
    for row in book["Danh bạ"].iter_rows(min_row=2, values_only=True):
        if len(row) < 2 or not text(row[0]) or not text(row[1]):
            continue
        number = digits(text(row[1]))
        if isinstance(row[1], (int, float)):  # Excel làm mất số 0 đầu
            number = "0" + str(int(row[1]))
        phones[norm(row[0])] = number
    return phones


def read_schedule(path):
    if not path.exists():
        raise SystemExit(f"Không thấy file lịch trực: {path}")
    book = load_workbook(path, data_only=True)
    sheet = book["Lịch trực"] if "Lịch trực" in book.sheetnames else book.worksheets[0]
    phones = read_phones(book)
    rows = sheet.iter_rows(values_only=True)
    header = [text(h) for h in next(rows, [])]

    dept = {norm(k): v for k, v in DEPT_COLS.items()}
    team = {norm(k): v for k, v in TEAM_COLS.items()}
    date_index, columns = None, []
    for i, title in enumerate(header):
        key = re.sub(r"\s*\(\d+\)$", "", norm(title))  # "Trực 114 (1)" -> "Trực 114"
        if key == norm(DATE_COL):
            date_index = i
        elif key in dept:
            columns.append((i, "phong", dept[key]))
        elif key in team:
            columns.append((i, "doi", team[key]))
        elif key:
            print(f"Chú ý: bỏ qua cột lạ trong lịch trực: {title}")
    if date_index is None or not columns:
        raise SystemExit(f'Dòng đầu của {path.name} phải có cột "{DATE_COL}" và các cột đội.')

    schedule = {}
    for number, row in enumerate(rows, start=2):
        if not any(text(v) for v in row):
            continue
        day = parse_date(row[date_index])
        if not day:
            raise SystemExit(f"{path.name}, dòng {number}: ngày không hợp lệ: {row[date_index]!r}")
        if day in schedule:
            raise SystemExit(f"{path.name}, dòng {number}: ngày {day} bị trùng.")
        entry = {"phong": [], "doi": {}, "src": path.name}
        for i, scope, value in columns:
            people = split_people(row[i], phones)
            if scope == "phong":
                entry["phong"] += [{**p, "ro": value} for p in people]
            elif people:
                entry["doi"].setdefault(value, []).extend({**p, "ro": ""} for p in people)
        schedule[day] = entry
    if not schedule:
        raise SystemExit(f"{path.name} chưa có ngày trực nào.")
    return schedule
