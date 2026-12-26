#!/usr/bin/env python3
"""Reverse flow: pc07_daily_report -> FireRescueDispatcher.

Reads duty data produced/used by project_v4.py and writes a duty schedule in the
exact format FireRescueDispatcher imports in the browser
("Nhập / Cập nhật lịch trực (CSV / JSON)"):

    JSON: [{"date","scope","unit","name","rank","position","phone","role"}, ...]
    CSV : same columns, UTF-8 with BOM

Supported inputs (auto-detected, several may be combined; later files win per date):
  * 3-output/actual_duty.xlsx          scraped duty, one block of unit rows per day (column "date")
  * schedule_YYYYMMDD.xlsx             older per-day scraped files (same columns, no "date")
  * 1-input/processed_data/daily_entry_data.xlsx (sheet "people" + "phone_numbers")
  * 1-input/weekly_schedule_YYYY.MM.DD.xlsx      weekly plan (Vietnamese headers, date inside "Đơn vị")

Only reads its inputs; never touches project_v4.py or its outputs.
"""
from __future__ import annotations

import argparse
import os
import csv
import json
import re
import sys
import unicodedata
from datetime import date, datetime, timedelta
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parent.parent  # pc07_daily_report/

OUT_COLUMNS = ["date", "scope", "unit", "name", "rank", "position", "phone", "role"]

# Scraped table (actual_duty.xlsx) unit_id -> (scope, dispatcher unit, role)
SCRAPED_UNITS = {
    "department_leader": ("phong", "", "Lãnh đạo Phòng"),
    "team_commander_duty": ("phong", "", "Trực chỉ huy cấp Đội"),
    "duty_officer": ("phong", "", "Trực ban"),
    "staff_team": ("phong", "", "Đội Tham mưu"),
    "fire_prevention_team": ("phong", "", "Đội Công tác phòng cháy"),
    "logistics_team": ("phong", "", "Đội Hậu cần"),
    "river_police_team": ("doi", "tren song", ""),
    "river_soc_trang_team": ("doi", "tren song - soc trang", ""),
}
for _n in (1, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12):
    SCRAPED_UNITS[f"fire_rescue_zone_{_n}"] = ("doi", str(_n), "")
for _k in ("cai_tac", "cay_duong", "vi_thanh", "soc_trang", "vinh_chau", "tran_de", "nga_nam", "phu_tam"):
    SCRAPED_UNITS[f"fire_rescue_{_k}"] = ("doi", _k.replace("_", " "), "")

# Scraped unit names -> unit_id (same mapping as clean_data() in project_v4.py)
SCRAPED_UNIT_NAMES = {
    "LÃNH ĐẠO PHÒNG PC07": "department_leader",
    "ĐỘI CÔNG TÁC CHỮA CHÁY VÀ CNCH": "team_commander_duty",
    "TRỰC BAN PC07": "duty_officer",
    "ĐỘI THAM MƯU": "staff_team",
    "ĐỘI CÔNG TÁC PHÒNG CHÁY": "fire_prevention_team",
    "ĐỘI HẬU CẦN": "logistics_team",
    "ĐỘI CHỮA CHÁY VÀ CNCH TRÊN SÔNG": "river_police_team",
    "ĐỘI CS PCCC VÀ CNCH TRÊN SÔNG - KHU VỰC SÓC TRĂNG": "river_soc_trang_team",
    "ĐỘI CHỮA CHÁY VÀ CNCH KHU VỰC CÁI TẮC": "fire_rescue_cai_tac",
    "ĐỘI CC VÀ CNCH KHU VỰC CÂY DƯƠNG": "fire_rescue_cay_duong",
    "ĐỘI CC VÀ CNCH KHU VỰC VỊ THANH": "fire_rescue_vi_thanh",
    "ĐỘI CC VÀ CNCH KHU VỰC SÓC TRĂNG": "fire_rescue_soc_trang",
    "ĐỘI CC và CNCH KV VĨNH CHÂU": "fire_rescue_vinh_chau",
    "ĐỘI CC VÀ CNCH KHU VỰC TRẦN ĐỀ": "fire_rescue_tran_de",
    "ĐỘI CC VÀ CNCH KHU VỰC NGÃ NĂM": "fire_rescue_nga_nam",
    "ĐỘI CHỮA CHÁY VÀ CNCH KHU VỰC PHÚ TÂM": "fire_rescue_phu_tam",
}
for _n in (1, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12):
    SCRAPED_UNIT_NAMES[f"ĐỘI CHỮA CHÁY VÀ CNCH KHU VỰC SỐ {_n}"] = f"fire_rescue_zone_{_n}"

# Weekly plan columns (Vietnamese header -> english, same as COLUMN_RENAME_MAP in project_v4.py)
WEEKLY_COLUMNS = {
    "Lãnh đạo Phòng": "department_leader",
    "Trực chỉ huy cấp Đội (Đội CTCC &CNCH)": "team_commander_duty",
    "Trực ban": "duty_officer",
    "Đội Tham mưu": "staff_team",
    "Đội Công tác phòng cháy": "fire_prevention_team",
    "Đội Hậu cần QLPTPCCC và CNCH": "logistics_team",
    "TRUNG TÂM THÔNG TIN CHỈ HUY 114": "command_center_114",
    "Đội Cảnh sát PCCC và CNCH trên sông": "river_police_team",
    "Đội Trên sông KV Sóc Trăng": "river_soc_trang_team",
    "Đội chữa cháy và CNCH KV số 1": "fire_rescue_zone_1",
    "Đội chữa cháy và CNCH khu vực Cái Tắc": "fire_rescue_cai_tac",
}
for _n in (3, 4, 5, 6, 7, 8, 9, 10, 11, 12):
    WEEKLY_COLUMNS[f"Đội chữa cháy và CNCH KV số {_n}"] = f"fire_rescue_zone_{_n}"
for _vn, _k in (("Cây Dương", "cay_duong"), ("Vị Thanh", "vi_thanh"), ("Sóc Trăng", "soc_trang"),
                ("Vĩnh Châu", "vinh_chau"), ("Trần Đề", "tran_de"), ("Ngã Năm", "nga_nam"), ("Phú Tâm", "phu_tam")):
    WEEKLY_COLUMNS[f"Đội chữa cháy và CNCH KV {_vn}"] = f"fire_rescue_{_k}"

PLAN_UNITS = dict(SCRAPED_UNITS)
PLAN_UNITS["command_center_114"] = ("phong", "", "Trực 114")

PHONE_RE = re.compile(r"(?<!\d)(0\d(?:[.\s]?\d){8,9})(?!\d)")
RANKS = ["Đại tá", "Thượng tá", "Trung tá", "Thiếu tá", "Đại úy", "Thượng úy", "Trung úy", "Thiếu úy",
         "Thượng sĩ", "Trung sĩ", "Hạ sĩ", "Binh nhất", "Binh nhì"]
EMPTY = {"", "-", "?", "nan", "none", "null", "<na>", "???", "??", "n/a", "0",
         "chua tao", "chua nhap", "khong", "khong co"}  # ô trống / giữ chỗ = đơn vị chưa nhập


def text(v) -> str:
    if v is None:
        return ""
    if isinstance(v, float) and pd.isna(v):
        return ""
    return unicodedata.normalize("NFC", str(v)).strip()


def norm(v) -> str:
    s = unicodedata.normalize("NFD", text(v).replace("đ", "d").replace("Đ", "D"))
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return " ".join(s.split()).casefold()


def iso_date(v) -> str | None:
    if isinstance(v, (datetime, date)):
        return v.strftime("%Y-%m-%d")
    s = text(v)
    if not s:
        return None
    m = re.search(r"(\d{4})-(\d{1,2})-(\d{1,2})", s)
    if m:
        return f"{int(m[1]):04d}-{int(m[2]):02d}-{int(m[3]):02d}"
    m = re.search(r"(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})", s)
    if m:
        return f"{int(m[3]):04d}-{int(m[2]):02d}-{int(m[1]):02d}"
    return None


def split_people(cell, phone_cell="") -> list[dict]:
    """Split a duty cell into people: name, rank, phone. Handles 'A, B', 'A - B', 'A + B', phones."""
    raw = text(cell)
    if raw.casefold() in EMPTY:
        return []
    if norm(raw) in EMPTY:
        return []
    phones_extra = [re.sub(r"\D", "", p) for p in PHONE_RE.findall(text(phone_cell))]
    people = []
    for part in re.split(r"[,;+\n]+|\s+[-–]\s+", raw):
        part = part.strip()
        if not part:
            continue
        m = PHONE_RE.search(part)
        phone = re.sub(r"\D", "", m[1]) if m else ""
        name = PHONE_RE.sub(" ", part)
        paren = re.findall(r"\(([^)]*)\)", name)
        name = re.sub(r"\([^)]*\)", " ", name)
        name = " ".join(name.split()).strip(" -–:.")
        rank = ""
        for r in RANKS:
            if norm(name).startswith(norm(r) + " "):
                rank, name = r, name[len(r):].strip()
                break
        position = "; ".join(p.strip() for p in paren if p.strip() and not PHONE_RE.search(p))
        if not name:
            if phone and people and not people[-1]["phone"]:
                people[-1]["phone"] = phone  # phone written on its own line under the name
            continue
        if norm(name) in {"pho doi truong", "doi truong"}:
            continue
        people.append({"name": name, "rank": rank, "position": position, "phone": phone})
    # commanderPhoneNumber column: fill phones that were not written next to the name
    missing = [p for p in people if not p["phone"]]
    for p, ph in zip(missing, phones_extra):
        p["phone"] = ph
    return people


def detect_kind(path: Path, sheets: dict[str, pd.DataFrame]) -> str:
    if path.name.startswith("weekly_schedule_"):
        return "weekly"
    if "people" in sheets:
        return "people"
    df = next(iter(sheets.values()))
    cols = {norm(c) for c in df.columns}
    if "unit" in cols or "don vi" in cols or "unit_id" in cols:
        return "scraped"
    if "department_leader" in cols or norm("Lãnh đạo Phòng") in cols:
        return "weekly"
    raise SystemExit(f"Không nhận ra định dạng lịch trực: {path}")


def rows_from_scraped(path: Path, df: pd.DataFrame) -> dict[str, list[dict]]:
    df = df.copy()
    df.columns = [text(c) for c in df.columns]
    lower = {norm(c): c for c in df.columns}
    unit_col = lower.get("unit") or lower.get("don vi")
    uid_col = lower.get("unit_id")
    name_col = lower.get("commandername") or lower.get(norm("Họ tên chỉ huy trực"))
    phone_col = lower.get("commanderphonenumber") or lower.get(norm("Số điện thoại chỉ huy trực"))
    date_col = lower.get("date")
    status_col = lower.get("status") or lower.get(norm("Trạng thái"))
    if not name_col or not (unit_col or uid_col):
        raise SystemExit(f"{path.name}: thiếu cột đơn vị / commanderName")
    file_day = None
    m = re.search(r"schedule_(\d{8})", path.name)
    if m:
        file_day = datetime.strptime(m[1], "%Y%m%d").strftime("%Y-%m-%d")
    out: dict[str, list[dict]] = {}
    for _, row in df.iterrows():
        day = iso_date(row[date_col]) if date_col else file_day
        if not day:
            continue
        uid = text(row[uid_col]) if uid_col else ""
        if not uid and unit_col:
            uname = " ".join(text(row[unit_col]).split())
            uid = SCRAPED_UNIT_NAMES.get(uname) or SCRAPED_UNIT_NAMES.get(uname.upper(), "")
            if not uid:
                for k, v in SCRAPED_UNIT_NAMES.items():
                    if norm(k) == norm(uname):
                        uid = v
                        break
        if uid not in SCRAPED_UNITS:
            continue  # department_hq totals row etc.
        # Giống blank_incomplete_units(): trạng thái không bắt đầu bằng "Tạo" = đơn vị chưa nhập lịch.
        if status_col and uid != "department_hq":
            if not norm(row[status_col]).startswith("tao"):
                continue
        scope, unit, role = SCRAPED_UNITS[uid]
        for p in split_people(row[name_col], row[phone_col] if phone_col else ""):
            out.setdefault(day, []).append({"date": day, "scope": scope, "unit": unit, **p, "role": role})
    return out


def weekly_frame(path: Path, sheet) -> pd.DataFrame:
    df = pd.read_excel(path, sheet_name=sheet, dtype=str)
    df.columns = [text(c) for c in df.columns]
    return df


def rows_from_weekly(path: Path) -> dict[str, list[dict]]:
    book = pd.read_excel(path, sheet_name=None, dtype=str)
    df = book["schedule"] if "schedule" in book else next(iter(book.values()))
    df.columns = [text(c) for c in df.columns]
    phones = {}
    if "phone_numbers" in book:
        pb = book["phone_numbers"]
        if pb.shape[1] >= 2:
            for _, r in pb.iterrows():
                if text(r.iloc[0]) and text(r.iloc[1]):
                    phones[norm(r.iloc[0])] = re.sub(r"\D", "", text(r.iloc[1]))
    colmap = {}
    for c in df.columns:
        base = re.sub(r"\s*\(\d+\)$", "", c)
        if base in WEEKLY_COLUMNS:
            colmap[c] = WEEKLY_COLUMNS[base]
        elif base in PLAN_UNITS:
            colmap[c] = base
    unit_col = "Đơn vị" if "Đơn vị" in df.columns else ("unit" if "unit" in df.columns else None)
    out: dict[str, list[dict]] = {}
    start = None
    m = re.search(r"weekly_schedule_(\d{4}\.\d{2}\.\d{2})", path.name)
    if m:
        start = datetime.strptime(m[1], "%Y.%m.%d").date()
    for i, row in df.iterrows():
        day = iso_date(row[unit_col]) if unit_col else None
        if not day and "date" in df.columns:
            day = iso_date(row["date"])
        if not day and start:
            day = (start + timedelta(days=int(i))).isoformat()
        if not day:
            continue
        for c, code in colmap.items():
            scope, unit, role = PLAN_UNITS[code]
            for p in split_people(row[c]):
                if not p["phone"]:
                    p["phone"] = phones.get(norm(p["name"]), "")
                out.setdefault(day, []).append({"date": day, "scope": scope, "unit": unit, **p, "role": role})
    return out


def rows_from_people(path: Path) -> dict[str, list[dict]]:
    book = pd.read_excel(path, sheet_name=None, dtype=str)
    df = book["people"]
    df.columns = [text(c) for c in df.columns]
    phones = {}
    pb = book.get("phone_numbers")
    if pb is not None and pb.shape[1] >= 2:
        for _, r in pb.iterrows():
            if text(r.iloc[0]) and text(r.iloc[1]):
                phones[norm(text(r.iloc[0]).split("(")[0])] = re.sub(r"\D", "", text(r.iloc[1]))
    out: dict[str, list[dict]] = {}
    for _, row in df.iterrows():
        day = iso_date(row.get("date"))
        if not day:
            continue
        for c in df.columns:
            base = re.sub(r"_\d+$", "", c)
            if base not in PLAN_UNITS:
                continue
            scope, unit, role = PLAN_UNITS[base]
            for p in split_people(row[c]):
                if not p["phone"]:
                    p["phone"] = phones.get(norm(p["name"]), "")
                out.setdefault(day, []).append({"date": day, "scope": scope, "unit": unit, **p, "role": role})
    return out


def read_any(path: Path) -> tuple[str, dict[str, list[dict]]]:
    sheets = pd.read_excel(path, sheet_name=None, dtype=str)
    kind = detect_kind(path, sheets)
    if kind == "weekly":
        return kind, rows_from_weekly(path)
    if kind == "people":
        return kind, rows_from_people(path)
    return kind, rows_from_scraped(path, next(iter(sheets.values())))


def default_inputs() -> list[Path]:
    found = []
    actual = PROJECT / "3-output" / "actual_duty.xlsx"
    if actual.exists():
        found.append(actual)
    found += sorted((PROJECT / "3-output" / "schedule").glob("schedule_*.xlsx")) if (PROJECT / "3-output" / "schedule").exists() else []
    people = PROJECT / "1-input" / "processed_data" / "daily_entry_data.xlsx"
    if not found and people.exists():
        found.append(people)
    if not found:
        found += sorted((PROJECT / "1-input").glob("weekly_schedule_*.xlsx"))
    return found


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("inputs", nargs="*", type=Path, help="schedule files (default: actual_duty.xlsx, else processed/weekly plan)")
    ap.add_argument("--out-dir", type=Path, default=PROJECT / "3-output" / "dispatcher_schedule")
    ap.add_argument("--date", help="only this day (YYYY-MM-DD or DD/MM/YYYY)")
    ap.add_argument("--out-sidecar", type=Path,
                    help="also write ALL days as one JSON array to this exact file (e.g. dispatcher/duty_schedule.json), atomically")
    args = ap.parse_args(argv)

    inputs = args.inputs or default_inputs()
    if not inputs:
        raise SystemExit("Không thấy file lịch trực nào của pc07_daily_report.")
    merged: dict[str, list[dict]] = {}
    # planned schedules first, scraped actual duty last so actual duty wins for the same day
    order = {"weekly": 0, "people": 1, "scraped": 2}
    loaded = []
    for p in inputs:
        if not p.exists():
            raise SystemExit(f"Không thấy file: {p}")
        kind, days = read_any(p)
        loaded.append((order[kind], p, kind, days))
    for _, p, kind, days in sorted(loaded, key=lambda x: x[0]):
        for d, rows in days.items():
            merged[d] = rows
        print(f"[i] {p.name}: {kind}, {len(days)} ngày")
    if args.date:
        d = iso_date(args.date)
        merged = {k: v for k, v in merged.items() if k == d}
    if not merged:
        raise SystemExit("Không có ngày trực nào để xuất.")

    args.out_dir.mkdir(parents=True, exist_ok=True)
    written = []
    all_rows = []
    for d in sorted(merged):
        rows = merged[d]
        all_rows += rows
        tag = d.replace("-", "")
        jp = args.out_dir / f"dispatcher_schedule_{tag}.json"
        cp = args.out_dir / f"dispatcher_schedule_{tag}.csv"
        jp.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
        with cp.open("w", encoding="utf-8-sig", newline="") as f:
            w = csv.DictWriter(f, fieldnames=OUT_COLUMNS)
            w.writeheader()
            w.writerows(rows)
        written += [jp, cp]
        print(f"[✓] {d}: {len(rows)} dòng -> {jp.name}, {cp.name}")
    if len(merged) > 1:
        jp = args.out_dir / "dispatcher_schedule_all.json"
        jp.write_text(json.dumps(all_rows, ensure_ascii=False, indent=2), encoding="utf-8")
        written.append(jp)
        print(f"[✓] gộp {len(merged)} ngày -> {jp.name}")
    if args.out_sidecar:
        side = args.out_sidecar
        side.parent.mkdir(parents=True, exist_ok=True)
        tmp = side.with_name(side.name + ".tmp")
        tmp.write_text(json.dumps(all_rows, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, side)
        written.append(side)
        print(f"[✓] sidecar cho Dispatcher: {side} ({len(all_rows)} dòng, {len(merged)} ngày)")
    return written


if __name__ == "__main__":
    main(); sys.exit(0)
