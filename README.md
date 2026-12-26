# Fire and Rescue Dispatcher

Post-merger dispatch map for the Can Tho fire and rescue teams.

## Layout

- 1-input: source layers and duty data
- 2-scripts: Python that builds the map
- 3-output: generated map

## Duty schedule

Edit 1-input/lich_truc.xlsx, then run build_map.bat again.

- Sheet "Lịch trực": one row per shift. Keep the header names; the date column is "Ngày bắt đầu ca" (dd-mm-yyyy).
- Several people in a cell: separate with a comma, semicolon or " - ". A title such as "- Phó Đội trưởng" stays with the name before it.
- Sheet "Danh bạ": name and phone number. A number can also be written after the name in the schedule cell.

## Support units

1-input/luc_luong_phoi_hop.xlsx has one sheet each for police, electricity and water.
Columns: name, address, latitude, longitude, phone. Rows marked (MẪU) are fake sample points.

## Station truck counts

Each team in `1-input/dispatch.json` can include an optional `trucks` object:

```json
"trucks": {"fire": null, "rescue": null, "water": null}
```

- `fire`: xe chữa cháy (CC)
- `rescue`: xe cứu nạn cứu hộ (CNCH)
- `water`: xe tiếp nước

Leave a value `null` until a real count is available. The map shows `CC: — · CNCH: — · Tiếp nước: —` when a count is missing. This public copy does not include fleet numbers. Station records are not read from the duty or support spreadsheets.

Each team can also include an optional `vehicles` object:

```json
"vehicles": {
  "fire": [{"plate": null, "type": "", "brand": null}],
  "rescue": [],
  "water": [],
  "other": []
}
```

`fire`, `rescue`, `water`, and `other` are lists of vehicles. Each item can have `plate`, `type`, and `brand`. A missing or empty plate is shown as `Không BKS`. When a station has no vehicle rows, the map hides the vehicle-detail toggle. This public copy keeps those lists empty.

## Run

```
build_map.bat
3-output/FireRescueDispatcher.exe
```

build_map.bat needs Python with geopandas, pandas and shapely; it installs ziglang and openpyxl if missing.
Close the map window before rebuilding. The exe serves the map on http://127.0.0.1:8765 and exits after the window is closed.

Duty names and phone numbers in this public copy are placeholders.
