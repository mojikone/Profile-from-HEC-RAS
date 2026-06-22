# Profile-from-HEC-RAS

Generates engineering **plan** and **longitudinal profile** DXF drawings directly from HEC-RAS steady-flow output and a channel centreline shapefile.

---

## Inputs

Place the following files in a `Data/` folder at the repo root before running.

### `Data/SHP/CL.shp` — Channel centreline

| Property | Value |
|---|---|
| Geometry | Polyline (single record) |
| CRS | WGS 84 / UTM Zone 40N (EPSG 32640) |
| Required sidecar files | `.shx`, `.dbf`, `.prj` |

### `Data/Profiles.xlsx` — HEC-RAS profile export

The workbook must have **one sheet** with four columns in this order (row 1 = header):

| Column | Header | Unit | Notes |
|---|---|---|---|
| A | Station (m) | m | Chainage along centreline |
| B | WSE 200yr | m ASL | 200-year water surface elevation |
| C | WSE 500yr | m ASL | 500-year water surface elevation |
| D | Terrain | m ASL | Ground surface elevation |

Missing (`NaN`) cells are **linearly interpolated** along the station axis before plotting.

---

## Outputs

Both files are written to `DXF/` (created automatically).

### `DXF/Plan.dxf`

Plan view of the centreline in local UTM coordinates (origin = first CL point).

| Layer | Content | Color |
|---|---|---|
| `CL` | Channel centreline polyline | Blue (5) |
| `STA_MJ` | Major station ticks (every 500 m) | White/Black (7) |
| `STA_MN` | Minor station ticks (every 100 m) | Gray (8) |
| `STA_LABEL` | Station text labels at 500 m | White/Black (7) |
| `NORTH` | North arrow | White/Black (7) |
| `BORDER` | Title text | White/Black (7) |

Suggested plot scale: **H 1:5 000**

### `DXF/Profile.dxf`

Longitudinal profile with an attached data band.

| Layer | Content | Color |
|---|---|---|
| `TERRAIN` | Ground surface line | Green (3) |
| `WSE_200` | 200-yr water surface line | Blue (5) |
| `WSE_500` | 500-yr water surface line | Red (1) |
| `GRID_MJ` | Major grid — 500 m station / 5 m elevation | Gray (8) |
| `GRID_MN` | Minor grid — 100 m station / 1 m elevation | Light gray (253) |
| `AXES` | Profile box border | White/Black (7) |
| `ANNOT` | Elevation tick labels, axis titles | White/Black (7) |
| `BAND_BDR` | Data-band borders | White/Black (7) |
| `BAND_TEXT` | Data-band cell values (rotated 90°) | White/Black (7) |
| `BAND_LABEL` | Data-band row labels | White/Black (7) |
| `LEGEND` | Legend text | White/Black (7) |
| `BORDER` | Title block | White/Black (7) |

#### Data band (below profile)

Four rows, values at every **100 m** station:

```
┌─────────────┬──────┬──────┬──────┬─ ─ ─┐
│ Terrain (m) │18.23 │17.94 │17.61 │ ...  │
│ WSE 200yr(m)│19.05 │18.72 │18.41 │ ...  │
│ WSE 500yr(m)│20.11 │19.78 │19.45 │ ...  │
│ Station (m) │  0   │ 100  │ 200  │ ...  │
└─────────────┴──────┴──────┴──────┴─ ─ ─┘
```

#### Coordinate system

| Axis | DXF unit | Real-world equivalent | Note |
|---|---|---|---|
| X | 1 m | 1 m station | 1:1 horizontal |
| Y | 1 m | 0.1 m elevation | VE = 10× baked in |

**Suggested plot scale:** H 1:5 000 / V 1:500 — the 10× vertical exaggeration is already embedded in Y coordinates, so use the **same paper scale** for both axes to reproduce it correctly.

---

## Folder structure

```
repo/
├── Data/                   ← bring your own (not committed)
│   ├── SHP/
│   │   ├── CL.shp
│   │   ├── CL.shx
│   │   ├── CL.dbf
│   │   └── CL.prj
│   └── Profiles.xlsx
├── PY/
│   └── generate_plan_profile.py
├── DXF/                    ← auto-created on first run (gitignored)
│   ├── Plan.dxf
│   └── Profile.dxf
├── requirements.txt
└── README.md
```

---

## Requirements

```
pip install -r requirements.txt
```

`requirements.txt`:
```
ezdxf>=1.0
pandas>=1.5
numpy>=1.23
openpyxl>=3.0
```

---

## Usage

```bash
cd PY
python generate_plan_profile.py
```

The script reads from `../Data/` and writes to `../DXF/`.

---

## Notes

- The CL shapefile must contain exactly **one polyline record**. Multi-part or multi-record files are not supported.
- Interpolation is piecewise linear in the station dimension (`pandas.Series.interpolate(method='index')`). Edge NaN values are forward/backward filled.
- All DXF files are written in `R2010` format, compatible with AutoCAD 2010+ and any modern DXF viewer.
