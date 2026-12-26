"""Chỉnh giao diện: tên chương trình, bỏ đường chim bay, thêm 2 tab."""
from pathlib import Path

APP_NAME = "Fire and Rescue Dispatcher"


def swap(html, old, new):
    if old not in html:
        raise SystemExit(f"Không thấy đoạn cần sửa: {old[:60]}")
    return html.replace(old, new, 1)


def between(html, start, end, new):
    a = html.find(start)
    b = html.find(end, a)
    if a < 0 or b < 0:
        raise SystemExit(f"Không thấy đoạn cần sửa: {start}")
    return html[:a] + new + html[b:]


def apply_ui(html):
    # Tên chương trình
    html = between(html, "<title>", "</title>", f"<title>{APP_NAME}")
    html = between(html, "<h1>", "</h1>", f"<h1>🚒 {APP_NAME} · 114")

    # Bỏ đường chim bay: chỉ hiện quãng đường lái xe và tuyến đường thật
    html = between(html, "  '<div>Đường chim bay:", "  (duty.length?",
                   "  '<div>'+(t.rd!=null?'Lái xe: <span class=\"km\">'+t.rd.toFixed(1)+' km</span> · "
                   "<span class=\"eta\">~'+fmtEta(t.eta)+'</span>':'<span class=\"muted\">'+"
                   "(t.tried?'chưa tính được đường đi':'đang tính đường đi…')+'</span>')+'</div>'+\n")
    html = between(html, " if(t.d!=null)h+=", "\n h+=duty.length",
                   " if(t.rd!=null)h+='<br>Lái xe: <b>'+t.rd.toFixed(1)+' km</b>, ~'+fmtEta(t.eta);")
    html = swap(html, ":L.polyline([[sel.lat,sel.lng],[inc.lat,inc.lng]],{color:'#d32f2f',weight:3,dashArray:'6 6'});route.addTo(map);",
                ":null;if(route)route.addTo(map);")
    road = Path(__file__).with_name("road.js").read_text(encoding="utf-8")
    html = between(html, " // ---- Hai cách so sánh", "})();\n</script>", road)

    script = (Path(__file__).with_name("ui.js")).read_text(encoding="utf-8")
    # Nút "Xuất JSON điều động": ảnh chụp dữ liệu điều động để chương trình khác đọc.
    script += "\n" + (Path(__file__).with_name("export.js")).read_text(encoding="utf-8")
    i = html.rindex("</body>")
    return html[:i] + script + html[i:]
