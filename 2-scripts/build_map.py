"""Tạo bản đồ điều động PC07 Cần Thơ sau sáp nhập.

Đọc tài nguyên trong 1-input, cập nhật ranh giới sau sáp nhập,
bỏ các lớp không dùng, rồi ghi app vào 3-output.
"""
import json
import re
from pathlib import Path

import geopandas as gpd
import shapely
from shapely.geometry import box

ROOT = Path(__file__).resolve().parent.parent
INPUT = ROOT / "1-input"
OUTPUT = ROOT / "3-output"
OUTPUT_FILE = OUTPUT / "pc07_map.html"

# Các lớp bỏ theo nhãn hiển thị. Giữ đường, sông kênh, mặt nước và xã/phường mới.
DROP_LAYERS = (
    "Nhà, công trình",
    "Ranh giới khu vực, ấp",
    "Khu dân cư (vùng)",
    "Tên địa danh",
    "Sử dụng đất",
    "Địa điểm tiện ích (điểm)",
    "Địa điểm tiện ích (vùng)",
    "Giao thông, cây xăng (điểm)",
    "Giao thông, bãi xe (vùng)",
    "Bến xe, bến phà (điểm)",
    "Bến bãi (vùng)",
    "Tự nhiên (điểm)",
    "Cơ sở tôn giáo (điểm)",
    "Cơ sở tôn giáo (vùng)",
    "Khu bảo tồn",
)


def escape_script(text):
    return text.replace("</", "<\\/")


def dumps(obj):
    return escape_script(json.dumps(obj, ensure_ascii=False, separators=(",", ":")))


def feat_json(gdf, props):
    g = gdf.copy()
    g["geometry"] = shapely.set_precision(g.geometry.values, 0.00001)
    g = g[~(g.geometry.isna() | g.geometry.is_empty)]
    return json.loads(g[props + ["geometry"]].to_json(drop_id=True))


def replace_json(html, marker, new_obj):
    i = html.find(marker)
    if i < 0:
        raise SystemExit(f"Không thấy {marker}")
    start = html.find("{", i)
    _, end = json.JSONDecoder().raw_decode(html, start)
    return html[:start] + dumps(new_obj) + html[end:]


def main():
    from base_map import build_html
    html = build_html()
    prov = gpd.read_file(INPUT / "provinces.gpkg").to_crs(4326)
    communes = gpd.read_file(INPUT / "cantho_communes.gpkg").to_crs(4326)
    city = prov[prov["code"].astype(str).str.zfill(2) == "92"]
    if city.empty or len(communes) != 103:
        raise SystemExit("Thiếu ranh giới Cần Thơ sau sáp nhập trong 1-input.")
    city = city.union_all()

    mask = shapely.set_precision(box(90, -5, 130, 30).difference(city), 0.00001)
    html = replace_json(
        html,
        'L.geoJSON({"type":"Polygon","coordinates":[[[90.0,-5.0]',
        json.loads(shapely.to_geojson(mask)),
    )

    basemap = prov[prov["name"].isin(["Cà Mau", "Cần Thơ", "Vĩnh Long", "An Giang", "Đồng Tháp"])].copy()
    if len(basemap) != 5:
        raise SystemExit("Thiếu ranh giới tỉnh ĐBSCL sau sáp nhập.")
    basemap["name"] = basemap["fullName"]
    i = html.rfind("lyP=L.geoJSON(")
    start = html.find("{", i)
    _, end = json.JSONDecoder().raw_decode(html, start)
    html = html[:start] + dumps(feat_json(basemap, ["name"])) + html[end:]

    communes = communes.copy()
    communes["name"] = communes["fullName"]
    communes["fclass"] = "xa_phuong_sau_sap_nhap"
    a = html.find('<script type="application/json" id="lop4">')
    b = html.find("</script>", a)
    if a < 0:
        raise SystemExit("Không thấy lớp xã/phường.")
    html = (
        html[:a]
        + '<script type="application/json" id="lop4">'
        + dumps(feat_json(communes, ["name", "fclass"]))
        + "</script>"
        + html[b + len("</script>"):]
    )

    layer_pos = html.find("var LOP=")
    if layer_pos < 0:
        raise SystemExit("Không thấy danh sách lớp.")
    layers, layers_end = json.JSONDecoder().raw_decode(html, html.find("[", layer_pos))
    kept = []
    drop_ids = []
    for d in layers:
        label = d["nhan"].rsplit(" (", 1)[0]
        if d["ma"] == "lop4":
            continue
        elif label in DROP_LAYERS:
            drop_ids.append(d["ma"])
        else:
            kept.append(d)
    html = html[: html.find("[", layer_pos)] + json.dumps(kept, ensure_ascii=False) + html[layers_end:]

    for code in drop_ids:
        marker = f'<script type="application/json" id="{code}">'
        a = html.find(marker)
        if a < 0:
            continue
        b = html.find("</script>", a)
        html = html[:a] + html[b + len("</script>"):]

    old_label = '<label class="muted"><input type="checkbox" id="lDist" checked> Ranh giới quận/huyện Cần Thơ</label>'
    if old_label not in html:
        raise SystemExit("Không thấy ô ranh giới quận/huyện.")
    html = html.replace(old_label, "", 1)
    html = html.replace(
        "var lyD=L.geoJSON(GD,{style:{color:'#b71c1c',weight:1.5,fillOpacity:.04},onEachFeature:function(f,l){l.bindTooltip(f.properties.huyen+' ('+f.properties.tinh+')',{sticky:true})}}).addTo(map);",
        "var lyD=L.geoJSON(GD,{style:{color:'#b71c1c',weight:1.5,fillOpacity:.04}});",
        1,
    )
    html = html.replace(
        "$('lDist').onchange=function(){this.checked?lyD.addTo(map):map.removeLayer(lyD)};",
        "",
        1,
    )
    province_box = '<label class="muted"><input type="checkbox" id="lProv"> Ranh giới tỉnh ĐBSCL</label>'
    commune_box = '<label class="muted"><input type="checkbox" id="lXa" checked> Ranh giới xã/phường sau sáp nhập (103)</label>'
    if province_box not in html:
        raise SystemExit("Không thấy ô ranh giới tỉnh ĐBSCL.")
    html = html.replace(province_box, province_box + commune_box, 1)

    commune_script = """
<style>
.leaflet-che-pane, .leaflet-che-pane *,
.leaflet-nen-pane, .leaflet-nen-pane *,
.leaflet-xa-pane, .leaflet-xa-pane *,
.leaflet-them-pane, .leaflet-them-pane *,
.leaflet-overlay-pane, .leaflet-overlay-pane *,
.leaflet-shadow-pane, .leaflet-shadow-pane * {pointer-events:none !important;}
</style>
<script>
(function(){
  map.createPane('xa').style.zIndex = 410;
  map.getPane('xa').style.pointerEvents = 'none';
  ['che','nen','them','overlayPane','shadowPane'].forEach(function(ten){
    var pane = map.getPane(ten);
    if (pane) pane.style.pointerEvents = 'none';
  });
  if (typeof lyP !== 'undefined') lyP.eachLayer(function(l){ if (l.options) l.options.interactive = false; });
  var lyXa = L.geoJSON(JSON.parse(document.getElementById('lop4').textContent), {
    pane: 'xa',
    interactive: false,
    style: {color: '#6d4c41', weight: 1.4, fillOpacity: 0, interactive: false}
  }).addTo(map);
  document.getElementById('lXa').onchange = function(){
    if (this.checked) lyXa.addTo(map); else map.removeLayer(lyXa);
  };
})();
</script>
"""
    if html.count("</body>") != 1:
        raise SystemExit("Không thấy chỗ gắn lớp xã/phường.")
    html = html.replace("</body>", commune_script + "</body>", 1)

    html = html.replace(
        "<title>4-map · Bản đồ điều động PC07 Cần Thơ</title>",
        "<title>4-map sau sáp nhập · Bản đồ điều động PC07 Cần Thơ</title>",
        1,
    )

    OUTPUT.mkdir(exist_ok=True)
    OUTPUT_FILE.write_text(html, encoding="utf-8")
    print("Giữ lại:", ", ".join(d["nhan"] for d in kept))
    print(f"Xong: {OUTPUT_FILE} ({OUTPUT_FILE.stat().st_size / 1e6:.1f} MB)")


if __name__ == "__main__":
    main()
