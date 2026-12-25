"""Đọc lực lượng phối hợp từ 1-input/luc_luong_phoi_hop.xlsx.

Mỗi sheet một loại, cột: Tên, Địa chỉ, Vĩ độ, Kinh độ, Điện thoại.
"""
from openpyxl import load_workbook

SHEETS = {"Công an": "police", "Điện lực": "power", "Cấp nước": "water"}
COLUMNS = ["Tên", "Địa chỉ", "Vĩ độ", "Kinh độ", "Điện thoại"]


def read_support(path):
    if not path.exists():
        raise SystemExit(f"Không thấy file lực lượng phối hợp: {path}")
    book = load_workbook(path, data_only=True)
    result = {}
    for sheet_name, key in SHEETS.items():
        if sheet_name not in book.sheetnames:
            raise SystemExit(f'{path.name} thiếu sheet "{sheet_name}".')
        rows = book[sheet_name].iter_rows(values_only=True)
        header = [str(h or "").strip() for h in next(rows, [])]
        if any(c not in header for c in COLUMNS):
            raise SystemExit(f'Sheet "{sheet_name}" cần các cột: {", ".join(COLUMNS)}')
        places = []
        for number, row in enumerate(rows, start=2):
            item = dict(zip(header, row))
            if not item.get("Tên"):
                continue
            try:
                lat = float(str(item["Vĩ độ"]).replace(",", "."))
                lng = float(str(item["Kinh độ"]).replace(",", "."))
            except ValueError:
                raise SystemExit(f'Sheet "{sheet_name}", dòng {number}: toạ độ không hợp lệ.')
            if not (8 < lat < 12 and 104 < lng < 108):
                raise SystemExit(f'Sheet "{sheet_name}", dòng {number}: toạ độ ngoài khu vực.')
            places.append({"name": str(item["Tên"]).strip(), "addr": str(item["Địa chỉ"] or "").strip(),
                           "lat": lat, "lng": lng, "ph": str(item["Điện thoại"] or "").strip()})
        result[key] = places
    return result
