#!/usr/bin/env python3
"""Forward flow: FireRescueDispatcher JSON -> PC10 + Mẫu 08 + daily-report incident entry.

    python import_dispatch_and_report.py --dispatch dispatch_incident_YYYYMMDD_HHMMSS.json \
        [--vehicles station_vehicles_full.json] [--incident-type "..."] [--received-time HH:MM] \
        [--summary "..."] [--out-dir DIR]

Outputs (in --out-dir, default 3-output/dispatch_reports/<stamp>/):
  PC10_<stamp>.docx                  Quyết định huy động (Mẫu PC10), template from quyvome-cloud/pc10
  Mau08_<stamp>.docx                 Phiếu tiếp nhận tin báo (Mẫu số 08), template from quyvome-cloud/mau08
  daily_report_incident_<stamp>.json incident entry (machine readable)
  daily_report_incident_<stamp>.xlsx incident entry as one table row + vehicle detail sheet
  short_report_incident_<stamp>.txt  text snippet to paste into the daily / short report

The daily scraping pipeline (project_v4.py) is not modified or called.
Missing facts stay as red {placeholders} in the Word files so the officer can see what to fill.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime, timedelta
from pathlib import Path

from docx import Document
from docx.enum.section import WD_ORIENT
from docx.shared import Cm
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parent.parent
sys.path.insert(0, str(HERE))

from templates.pc10 import decision_page as pc10_page  # noqa: E402
from templates.pc10 import docx_utils as pc10_utils  # noqa: E402
from templates.mau08 import incident_page as m08_page  # noqa: E402
from templates.mau08 import docx_utils as m08_utils  # noqa: E402

# Defaults copied from pc10/input.xlsx sheet "settings" (no personal names there).
PC10_SETTINGS = {
    "parent_agency": "CÔNG AN THÀNH PHỐ CẦN THƠ",
    "unit_name": "ĐỘI CÔNG TÁC CHỮA CHÁY VÀ CỨU NẠN, CỨU HỘ",
    "unit_name_head": "PHÒNG PC07",
    "agency_abbreviation": "PC07",
    "place_name": "Cần Thơ",
    "decision_subject": "huy động lực lượng, phương tiện tham gia chữa cháy, cứu nạn, cứu hộ",
    "authority_title": "TRƯỞNG PHÒNG CẢNH SÁT PCCC VÀ CNCH",
    "article_reference": "1",
    "other_recipients": "Đ/c Trưởng phòng (để báo cáo)",
    "archive_drafting_unit": "PC07 (CTCC)",
    "signer_title": "Trưởng phòng",
}
MAU08_RECEPTION_114 = "Qua Hệ thống tổng đài tiếp nhận cuộc gọi từ số điện thoại 114"
SHIFT_START_HOUR = 7

GROUP_LABEL = {"fire": "xe chữa cháy", "rescue": "xe cứu nạn, cứu hộ", "water": "xe tiếp nước", "other": "phương tiện khác"}


def load_json(path: Path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def dmy(d: datetime) -> str:
    return d.strftime("%d/%m/%Y")


def split_date(values, prefix, d: datetime | None, month_pad_under_3: bool):
    if not d:
        return
    values[f"{prefix}_day"] = f"{d.day:02d}"
    values[f"{prefix}_month"] = f"{d.month:02d}" if (month_pad_under_3 and d.month < 3) or not month_pad_under_3 else str(d.month)
    values[f"{prefix}_year"] = str(d.year)


def split_time(values, prefix, t: datetime | None):
    if t:
        values[f"{prefix}_hour"] = f"{t.hour:02d}"
        values[f"{prefix}_minute"] = f"{t.minute:02d}"


def parse_time(day: datetime, hhmm: str | None) -> datetime | None:
    if not hhmm:
        return None
    m = re.match(r"^\s*(\d{1,2})[:hH.](\d{1,2})\s*$", hhmm)
    if not m:
        raise SystemExit(f"Giờ không hợp lệ: {hhmm!r} (cần HH:MM)")
    return day.replace(hour=int(m[1]), minute=int(m[2]), second=0, microsecond=0)


def pc10_signer_title(title: str) -> str:
    t = " ".join(title.replace("KT.", " ").split()).upper()
    if t.startswith("PHÓ"):
        return "KT. TRƯỞNG PHÒNG\n" + t
    return t


def station_vehicles(station: dict, fleet: dict | None) -> dict:
    """Vehicles of one station: private fleet file wins when it has rows for that station."""
    key = station.get("key")
    if fleet:
        st = (fleet.get("stations") or {}).get(key)
        if st and any(st.get(g) for g in GROUP_LABEL):
            return {g: [v for v in (st.get(g) or []) if isinstance(v, dict)] for g in GROUP_LABEL}
    v = station.get("vehicles") or {}
    return {g: [x for x in (v.get(g) or []) if isinstance(x, dict)] for g in GROUP_LABEL}


def vehicles_text(groups: dict, counts: dict | None) -> str:
    parts = []
    for g in ("fire", "rescue", "water", "other"):
        rows = groups.get(g) or []
        if not rows:
            continue
        items = []
        for v in rows:
            brand = (v.get("brand") or "").strip()
            plate = (v.get("plate") or "").strip()
            if brand and plate:
                items.append(f"{brand} - {plate}")
            elif plate or brand:
                items.append(plate or brand)
            else:
                items.append("không BKS")
        parts.append(f"{len(rows):02d} {GROUP_LABEL[g]} ({'; '.join(items)})")
    if parts:
        return "; ".join(parts)
    if counts:
        known = [(counts.get(g), GROUP_LABEL[g]) for g in ("fire", "rescue", "water") if counts.get(g) not in (None, "")]
        if known:
            return "; ".join(f"{int(n):02d} {lab}" for n, lab in known)
    return ""


def duty_person(snapshot: dict, station_key: str | None) -> dict | None:
    duty = snapshot.get("duty_officers") or {}
    people = (duty.get("all_stations") or {}).get(station_key) if station_key else None
    if not people:
        people = duty.get("selected_station") or []
    return people[0] if people else None


def person_text(p: dict | None) -> str:
    if not p:
        return ""
    bits = [p.get("rank", "").strip(), p.get("name", "").strip()]
    s = " ".join(b for b in bits if b)
    pos = (p.get("position") or p.get("role") or "").strip()
    return f"{s} - {pos}" if s and pos else s


def incident_place(snapshot: dict) -> str:
    inc = snapshot.get("incident") or {}
    bits = []
    if inc.get("label"):
        bits.append(inc["label"])
    else:
        if inc.get("commune"):
            bits.append(inc["commune"])
        if inc.get("province"):
            prov = inc["province"]
            bits.append(prov if prov.lower().startswith(("thành phố", "tỉnh")) else f"thành phố {prov}")
    place = ", ".join(bits)
    if inc.get("lat") is not None and inc.get("lng") is not None:
        place += f" (toạ độ {inc['lat']:.5f}, {inc['lng']:.5f})" if place else f"Toạ độ {inc['lat']:.5f}, {inc['lng']:.5f}"
    return place


def build_pc10(values: dict, out: Path):
    doc = Document()
    pc10_utils.set_document_default_font(doc)
    s = doc.sections[0]
    s.page_width, s.page_height = Cm(21), Cm(29.7)
    s.left_margin, s.right_margin = Cm(3), Cm(1.5)
    s.top_margin = s.bottom_margin = Cm(2)
    els = pc10_utils.append_block(doc, lambda d: pc10_page.build_decision_page(d, values))
    miss = pc10_utils.fill_placeholders(doc, els, values)
    pc10_utils.glue_last_words(doc, els)
    pc10_utils.highlight_unfilled_placeholders(doc)
    doc.save(out)
    return miss


def build_mau08(values: dict, out: Path):
    doc = Document()
    pc10_utils.set_document_default_font(doc)  # mau08 docx_utils lacks this helper; sets Times New Roman defaults
    s = doc.sections[0]
    s.orientation = WD_ORIENT.LANDSCAPE
    s.page_width, s.page_height = Cm(29.7), Cm(21)
    s.left_margin, s.right_margin = Cm(2), Cm(1)
    s.top_margin = s.bottom_margin = Cm(1)
    els = m08_utils.append_block(doc, lambda d: m08_page.build_incident_page(d, values))
    miss = m08_utils.fill_placeholders(doc, els, values)
    m08_utils.glue_last_words(doc, els)
    m08_utils.highlight_unfilled_placeholders(doc)
    doc.save(out)
    return miss


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dispatch", required=True, type=Path)
    ap.add_argument("--vehicles", type=Path, help="private station_vehicles_full.json (du-lieu-114)")
    ap.add_argument("--station", help="station key to mobilise (default: selected_station in the JSON)")
    ap.add_argument("--incident-type", default="")
    ap.add_argument("--received-date", help="DD/MM/YYYY (default: duty_date in the JSON)")
    ap.add_argument("--received-time", help="HH:MM (default: missing -> placeholder)")
    ap.add_argument("--reporter", default="", help="Mẫu 08 mục 3: người báo tin")
    ap.add_argument("--summary", default="", help="Mẫu 08 mục 6: thông tin cơ bản")
    ap.add_argument("--other-info", default="")
    ap.add_argument("--personnel-count", default="", help="PC10: số CBCS huy động")
    ap.add_argument("--requested-person", default="", help="PC10: người được đề nghị (default: trực chỉ huy của đội)")
    ap.add_argument("--signer-title", default="")
    ap.add_argument("--signer-rank", default="")
    ap.add_argument("--signer-name", default="")
    ap.add_argument("--report-by-minutes", type=int, default=None,
                    help="PC10: hạn có mặt = giờ nhận + N phút (default: giờ nhận + ETA lái xe của đội)")
    ap.add_argument("--out-dir", type=Path)
    args = ap.parse_args(argv)

    snap = load_json(args.dispatch)
    if str(snap.get("schema_version")) != "1.0":
        print(f"[!] schema_version {snap.get('schema_version')!r} khác 1.0, vẫn thử đọc.", file=sys.stderr)
    fleet = load_json(args.vehicles) if args.vehicles else None

    ranked = snap.get("ranked_stations") or []
    station = snap.get("selected_station") or (ranked[0] if ranked else None)
    if args.station:
        station = next((s for s in ranked if s.get("key") == args.station), None)
        if station is None:
            raise SystemExit(f"Không thấy đội có key {args.station!r} trong JSON.")
    if not station:
        raise SystemExit("JSON không có đội nào.")

    duty_date = snap.get("duty_date") or datetime.now().strftime("%Y-%m-%d")
    day = datetime.strptime(args.received_date, "%d/%m/%Y") if args.received_date else datetime.strptime(duty_date, "%Y-%m-%d")
    received = parse_time(day, args.received_time)
    exported = snap.get("exported_at", "")
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    out_dir = args.out_dir or (PROJECT / "3-output" / "dispatch_reports" / stamp)
    out_dir.mkdir(parents=True, exist_ok=True)

    groups = station_vehicles(station, fleet)
    veh_text = vehicles_text(groups, station.get("trucks"))
    commander = duty_person(snap, station.get("key"))
    place = incident_place(snap)
    station_name = station.get("name", "")

    # ---------------- PC10 ----------------
    v = dict(PC10_SETTINGS)
    v["received_date"] = dmy(day)
    split_date(v, "issue", day, month_pad_under_3=True)
    v["requested_person"] = args.requested_person or person_text(commander)
    v["represented_entity"] = station_name
    v["personnel_count"] = args.personnel_count
    v["vehicles"] = veh_text
    split_date(v, "effective", received or day, month_pad_under_3=True)
    split_time(v, "effective", received)
    v["assembly_location"] = place
    eta = station.get("eta_sec")
    report_by = None
    if received is not None:
        if args.report_by_minutes is not None:
            report_by = received + timedelta(minutes=args.report_by_minutes)
        elif eta is not None:
            report_by = received + timedelta(seconds=int(eta))
    split_date(v, "report_by", report_by, month_pad_under_3=True)
    split_time(v, "report_by", report_by)
    v["_hide_mobilized_until"] = "1"
    if args.signer_title:
        v["signer_title"] = args.signer_title
    v["signer_title"] = pc10_signer_title(v["signer_title"])
    v["signer_rank"] = args.signer_rank
    v["signer_name"] = args.signer_name
    pc10_path = out_dir / f"PC10_{stamp}.docx"
    miss_pc10 = build_pc10(v, pc10_path)

    # ---------------- Mẫu 08 ----------------
    m = {}
    m["received_date"] = dmy(day)
    split_date(m, "received", day, month_pad_under_3=False)
    split_time(m, "received", received)
    if received:
        start = received.replace(hour=SHIFT_START_HOUR, minute=0)
        if received < start:
            start -= timedelta(days=1)
        end = start + timedelta(days=1)
        for prefix, dt in (("shift_start", start), ("shift_end", end)):
            split_date(m, prefix, dt, month_pad_under_3=False)
            split_time(m, prefix, dt)
    m["reception_method"] = MAU08_RECEPTION_114
    m["reporter_info"] = args.reporter
    when = ""
    if received:
        when = f", lúc {received.hour:02d}h{received.minute:02d} ngày {dmy(day)}"
    elif day:
        when = f", ngày {dmy(day)}"
    m["incident_location_time"] = (place + when) if place else ""
    m["incident_type"] = args.incident_type
    m["incident_basic_info"] = args.summary.rstrip().rstrip(".")
    support = (snap.get("support_forces") or {}).get("police") or {}
    other = args.other_info
    if not other and support.get("name"):
        other = f"Công an địa phương gần nhất: {support['name']}"
        if support.get("phone"):
            other += f", ĐT {support['phone']}"
    m["other_info"] = other
    result = f"Huy động: {station_name}"
    detail = []
    if veh_text:
        detail.append(veh_text)
    if station.get("road_km") is not None:
        detail.append(f"quãng đường lái xe {station['road_km']:.1f} km")
    if station.get("eta_text"):
        detail.append(f"dự kiến {station['eta_text']}")
    if detail:
        result += " (" + "; ".join(detail) + ")"
    m["execution_result"] = result
    phong = (snap.get("duty_officers") or {}).get("phong") or []
    lead = next((p for p in phong if "chỉ huy cấp đội" in (p.get("role") or "").casefold()), None) \
        or next((p for p in phong if "lãnh đạo" in (p.get("role") or "").casefold()), None)
    cmd = commander or lead
    m["duty_commander_title"] = ((cmd or {}).get("position") or (cmd or {}).get("role") or "").upper()
    m["duty_commander_rank"] = (cmd or {}).get("rank", "")
    m["duty_commander_name"] = (cmd or {}).get("name", "")
    # Quy's rule: leave rank/name of the receiving officer blank for handwriting.
    m["officer_rank"] = ""
    m["officer_name"] = ""
    m08_path = out_dir / f"Mau08_{stamp}.docx"
    miss_m08 = build_mau08(m, m08_path)

    # ---------------- Daily report incident entry ----------------
    entry = {
        "schema_version": "1.0",
        "source_dispatch": args.dispatch.name,
        "exported_at": exported,
        "duty_date": duty_date,
        "received_date": dmy(day),
        "received_time": args.received_time or None,
        "incident_type": args.incident_type or None,
        "incident": snap.get("incident"),
        "location_text": place,
        "station": {k: station.get(k) for k in ("key", "name", "short", "road_km", "eta_sec", "eta_text")},
        "station_commander": commander,
        "vehicles_text": veh_text or None,
        "vehicles": groups,
        "nearest_police": support or None,
        "outputs": {"pc10": pc10_path.name, "mau08": m08_path.name},
    }
    js = out_dir / f"daily_report_incident_{stamp}.json"
    js.write_text(json.dumps(entry, ensure_ascii=False, indent=2), encoding="utf-8")

    wb = Workbook()
    ws = wb.active
    ws.title = "Su co"
    cols = ["Ngày trực", "Giờ nhận tin", "Loại sự cố", "Địa điểm", "Xã/phường", "Toạ độ", "Đội điều động",
            "Chỉ huy đội", "Phương tiện", "Km lái xe", "Thời gian dự kiến", "Công an gần nhất", "Ghi chú"]
    inc = snap.get("incident") or {}
    ws.append(cols)
    ws.append([
        dmy(day), args.received_time or "", args.incident_type or "", place, inc.get("commune") or "",
        f"{inc.get('lat')}, {inc.get('lng')}", station_name, person_text(commander), veh_text,
        station.get("road_km"), station.get("eta_text") or "", support.get("name") or "",
        "Dòng sự cố xuất từ FireRescueDispatcher; dán vào phần ghi chú của báo cáo ngày nếu cần.",
    ])
    for c in ws[1]:
        c.font = Font(name="Times New Roman", bold=True)
    for row in ws.iter_rows(min_row=2):
        for c in row:
            c.font = Font(name="Times New Roman")
            c.alignment = Alignment(wrap_text=True, vertical="top")
    ws2 = wb.create_sheet("Phuong tien")
    ws2.append(["Đội", "Nhóm", "Biển số", "Loại xe", "Hãng"])
    for g, rows in groups.items():
        for r in rows:
            ws2.append([station_name, GROUP_LABEL[g], r.get("plate") or "", r.get("type") or "", r.get("brand") or ""])
    xl = out_dir / f"daily_report_incident_{stamp}.xlsx"
    wb.save(xl)

    snippet = (
        f"- {args.received_time or '...'} ngày {dmy(day)}: {args.incident_type or '...'} tại {place}. "
        f"Huy động {station_name}"
        + (f", chỉ huy {person_text(commander)}" if commander else "")
        + (f"; phương tiện: {veh_text}" if veh_text else "")
        + (f"; quãng đường lái xe {station['road_km']:.1f} km, dự kiến {station.get('eta_text')}" if station.get("road_km") is not None else "")
        + "."
    )
    tx = out_dir / f"short_report_incident_{stamp}.txt"
    tx.write_text(snippet + "\n", encoding="utf-8")

    print(f"[✓] PC10   : {pc10_path}" + (f"   (còn trống: {', '.join(miss_pc10)})" if miss_pc10 else ""))
    print(f"[✓] Mẫu 08 : {m08_path}" + (f"   (còn trống: {', '.join(miss_m08)})" if miss_m08 else ""))
    print(f"[✓] Daily  : {js.name}, {xl.name}, {tx.name}")
    return 0


if __name__ == "__main__":
    main(); sys.exit(0)
