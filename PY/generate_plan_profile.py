"""
Majlas Flood Protection – Plan & Profile DXF generator  (W2)
=============================================================
Additions over W1:
  • Data band below profile: Terrain / WSE 200yr / WSE 500yr / Station
    at every 100 m
  • Station grid every 100 m (major: 500 m, minor: 100 m) through
    profile box AND data band
  • All annotation sizes set proportionally to the drawing extents

Plot-scale hints
  Plan    : H 1:5 000
  Profile : H 1:5 000 — set SAME scale for V to honour VE = 10×
            (H 1:5 000 / V 1:500 gives same visual result)
"""
import os, math, struct
import numpy as np
import pandas as pd
import ezdxf
from ezdxf.enums import TextEntityAlignment

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
OUT  = os.path.join(ROOT, 'DXF')
os.makedirs(OUT, exist_ok=True)

# ══════════════════════════════════════════════════════════════════
# 1.  HELPERS
# ══════════════════════════════════════════════════════════════════
def read_polyline_shp(path):
    pts = []
    with open(path, 'rb') as f:
        sz = os.path.getsize(path)
        f.seek(100)
        while f.tell() < sz - 8:
            f.read(4)
            clen = struct.unpack('>i', f.read(4))[0] * 2
            p0   = f.tell()
            st   = struct.unpack('<i', f.read(4))[0]
            if st == 3:
                f.read(32)
                nparts = struct.unpack('<i', f.read(4))[0]
                npts   = struct.unpack('<i', f.read(4))[0]
                f.read(nparts * 4)
                pts += [struct.unpack('<2d', f.read(16)) for _ in range(npts)]
            f.seek(p0 + clen)
    return pts

def cum_dists(pts):
    d = [0.0]
    for i in range(1, len(pts)):
        d.append(d[-1] + math.hypot(pts[i][0]-pts[i-1][0], pts[i][1]-pts[i-1][1]))
    return d

def interp_on_line(pts, dists, s):
    if s <= dists[0]:
        dx, dy = pts[1][0]-pts[0][0], pts[1][1]-pts[0][1]
        ln = math.hypot(dx, dy); return pts[0][0], pts[0][1], dx/ln, dy/ln
    if s >= dists[-1]:
        dx, dy = pts[-1][0]-pts[-2][0], pts[-1][1]-pts[-2][1]
        ln = math.hypot(dx, dy); return pts[-1][0], pts[-1][1], dx/ln, dy/ln
    for i in range(1, len(dists)):
        if dists[i] >= s:
            t  = (s - dists[i-1]) / (dists[i] - dists[i-1])
            x  = pts[i-1][0] + t*(pts[i][0]-pts[i-1][0])
            y  = pts[i-1][1] + t*(pts[i][1]-pts[i-1][1])
            dx = pts[i][0]-pts[i-1][0]; dy = pts[i][1]-pts[i-1][1]
            ln = math.hypot(dx, dy); return x, y, dx/ln, dy/ln
    dx, dy = pts[-1][0]-pts[-2][0], pts[-1][1]-pts[-2][1]
    ln = math.hypot(dx, dy); return pts[-1][0], pts[-1][1], dx/ln, dy/ln

def add_layer(doc, name, color, lw=25):
    lyr = doc.layers.add(name); lyr.color = color; lyr.lineweight = lw

def place_text(msp, txt, x, y, height, layer, rotation=0,
               align=TextEntityAlignment.MIDDLE_LEFT):
    e = msp.add_text(txt, dxfattribs={'height': height, 'layer': layer,
                                      'rotation': rotation})
    e.set_placement((x, y), align=align)
    return e

# ══════════════════════════════════════════════════════════════════
# 2.  READ DATA
# ══════════════════════════════════════════════════════════════════
cl_pts   = read_polyline_shp(os.path.join(ROOT, 'Data', 'SHP', 'CL.shp'))
cl_dists = cum_dists(cl_pts)
ox, oy   = cl_pts[0]
cl_local = [(x-ox, y-oy) for x, y in cl_pts]

df = pd.read_excel(os.path.join(ROOT, 'Data', 'Profiles.xlsx'), header=0)
df.columns = ['Station', 'WSE200', 'WSE500', 'Terrain']
df = df.apply(pd.to_numeric, errors='coerce')
df = df.dropna(subset=['Station']).sort_values('Station').reset_index(drop=True)
df = df.set_index('Station')
for col in ('WSE200', 'WSE500', 'Terrain'):
    df[col] = df[col].interpolate(method='index')
df = df.bfill().ffill().reset_index()

sta  = df['Station'].to_numpy()
w200 = df['WSE200'].to_numpy()
w500 = df['WSE500'].to_numpy()
terr = df['Terrain'].to_numpy()

sta_max  = sta[-1]
el_floor = 0.0
el_ceil  = math.ceil(max(w200.max(), w500.max(), terr.max()) / 5) * 5 + 5

# Values at every 100 m for data band
sta_b  = np.arange(0, sta_max + 0.01, 100)
sta_b  = sta_b[sta_b <= sta_max + 0.01]
w200_b = np.interp(sta_b, sta, w200)
w500_b = np.interp(sta_b, sta, w500)
terr_b = np.interp(sta_b, sta, terr)

# ══════════════════════════════════════════════════════════════════
# 3.  PROFILE LAYOUT CONSTANTS
# ══════════════════════════════════════════════════════════════════
VE      = 10
H_PROF  = (el_ceil - el_floor) * VE      # = 30 * 10 = 300 DXF units tall
W_PROF  = sta_max                         # = 5169 DXF units wide

# Data band: 4 rows, top-to-bottom order
BAND_ROWS = [
    ('Terrain (m)',   terr_b, '{:.2f}'),
    ('WSE 200yr (m)', w200_b, '{:.2f}'),
    ('WSE 500yr (m)', w500_b, '{:.2f}'),
    ('Station (m)',   sta_b,  '{:.0f}'),
]
N_ROWS  = len(BAND_ROWS)
ROW_H   = 65          # height per data-band row
BAND_H  = N_ROWS * ROW_H   # = 260

# Margins
L_MAR = 500   # room for elevation labels + row labels
B_MAR = 160   # below data band
R_MAR = 200
T_MAR = 220   # above profile (title)

# Derived proportional text heights
# Rule: TH_BAND sized for 100m column at H 1:5000 → 20mm column on paper
#       keep text_width (6 chars × 0.6 × TH) < 0.75 × ROW_H
TH_BAND  = 15   # data-band cell text  →  3 mm at 1:5 000
TH_TICK  = 18   # axis tick labels     →  3.6 mm
TH_AX    = 24   # axis name labels     →  4.8 mm
TH_TITLE = 32   # drawing title        →  6.4 mm
TH_LEG   = 18   # legend text          →  3.6 mm
LEG_SAMP = 280  # legend sample-line length
LEG_DY   = 48   # legend row spacing

# Tick lengths proportional to profile height
TICK_EL_MJ  = W_PROF * 0.008   # major elevation tick (into box from left/right)
TICK_EL_MN  = W_PROF * 0.003
TICK_STA_H  = H_PROF * 0.04    # station tick height inside profile box top/bottom

# Profile-box coordinate helpers
def sx(s):  return L_MAR + s
def ey(e):  return B_MAR + BAND_H + (e - el_floor) * VE

bx0 = sx(0);      bx1 = sx(sta_max)
by0 = ey(el_floor)                    # bottom of profile box
by1 = ey(el_ceil)                     # top of profile box
band_bot = B_MAR                      # bottom of data band
band_top = by0                        # top of data band = profile bottom

def row_cy(row_idx):
    """Y-centre of data-band row (0 = top row = Terrain)."""
    return band_top - (row_idx + 0.5) * ROW_H

# ══════════════════════════════════════════════════════════════════
# 4.  PLAN DXF  (unchanged logic, new output path)
# ══════════════════════════════════════════════════════════════════
TH_P = 25; TICK_MJ = 30; TICK_MN = 15; LBL_OFF = 45

doc_p = ezdxf.new('R2010'); msp_p = doc_p.modelspace()
add_layer(doc_p, 'CL',        5, 35)
add_layer(doc_p, 'STA_MJ',    7, 25)
add_layer(doc_p, 'STA_MN',    8, 13)
add_layer(doc_p, 'STA_LABEL', 7, 13)
add_layer(doc_p, 'BORDER',    7, 50)
add_layer(doc_p, 'NORTH',     7, 35)

msp_p.add_lwpolyline(cl_local, dxfattribs={'layer': 'CL', 'lineweight': 35})

s = 0
while s <= sta_max + 0.5:
    xc, yc, tx, ty = interp_on_line(cl_pts, cl_dists, s)
    lx = xc - ox; ly = yc - oy
    px, py = -ty, tx
    is_mj  = (s % 500 == 0)
    hl     = TICK_MJ if is_mj else TICK_MN
    lw     = 25 if is_mj else 13
    layer  = 'STA_MJ' if is_mj else 'STA_MN'
    msp_p.add_line((lx-px*hl, ly-py*hl), (lx+px*hl, ly+py*hl),
                   dxfattribs={'layer': layer, 'lineweight': lw})
    if is_mj:
        rot = math.degrees(math.atan2(ty, tx)) + 90
        place_text(msp_p, f'{int(s)}', lx+px*LBL_OFF, ly+py*LBL_OFF,
                   TH_P, 'STA_LABEL', rot, TextEntityAlignment.MIDDLE_CENTER)
    s += 100

xs = [p[0] for p in cl_local]; ys = [p[1] for p in cl_local]
na_x = max(xs)+300; na_y = max(ys)-200; na_h = 200
msp_p.add_line((na_x,na_y),(na_x,na_y+na_h), dxfattribs={'layer':'NORTH','lineweight':40})
msp_p.add_line((na_x,na_y+na_h),(na_x-30,na_y+na_h-60), dxfattribs={'layer':'NORTH','lineweight':40})
msp_p.add_line((na_x,na_y+na_h),(na_x+30,na_y+na_h-60), dxfattribs={'layer':'NORTH','lineweight':40})
place_text(msp_p,'N',na_x,na_y+na_h+40,TH_P*1.5,'NORTH')
cx_p=(max(xs)+min(xs))/2; cy_p=max(ys)+200
place_text(msp_p,'MAJLAS FLOOD PROTECTION - CHANNEL CENTRELINE',cx_p,cy_p,
           TH_P*1.5,'BORDER',align=TextEntityAlignment.BOTTOM_CENTER)
place_text(msp_p,'WGS84 UTM Zone 40N  |  Scale 1:5000  |  Stations 0-5169 m',
           cx_p,cy_p+TH_P*1.5+15,TH_P,'BORDER',align=TextEntityAlignment.BOTTOM_CENTER)

doc_p.saveas(os.path.join(OUT, 'Plan.dxf'))
print(f'  Plan.dxf saved  ({len(cl_local)} CL vertices)')

# ══════════════════════════════════════════════════════════════════
# 5.  PROFILE DXF
# ══════════════════════════════════════════════════════════════════
doc_f = ezdxf.new('R2010'); mf = doc_f.modelspace()

add_layer(doc_f, 'TERRAIN',     3,  35)
add_layer(doc_f, 'WSE_200',     5,  50)
add_layer(doc_f, 'WSE_500',     1,  50)
add_layer(doc_f, 'GRID_MJ',     8,  13)   # 500 m station / 5 m elev lines
add_layer(doc_f, 'GRID_MN',   253,   5)   # 100 m station / 1 m elev lines
add_layer(doc_f, 'AXES',        7,  50)
add_layer(doc_f, 'ANNOT',       7,  13)
add_layer(doc_f, 'BAND_BDR',    7,  35)   # data-band borders
add_layer(doc_f, 'BAND_TEXT',   7,  13)
add_layer(doc_f, 'BAND_LABEL',  7,  25)
add_layer(doc_f, 'LEGEND',      7,  25)
add_layer(doc_f, 'BORDER',      7,  50)

# ── Station vertical grid lines (through profile + data band) ─────
s = 0
while s <= sta_max + 0.01:
    x      = sx(s)
    is_mj  = (s % 500 == 0)
    layer  = 'GRID_MJ' if is_mj else 'GRID_MN'
    lw     = 13 if is_mj else 5
    # extend from data band bottom to profile top
    mf.add_line((x, band_bot), (x, by1),
                dxfattribs={'layer': layer, 'lineweight': lw})
    s += 100

# ── Elevation grid lines (through profile only) ───────────────────
e = el_floor
while e <= el_ceil + 0.01:
    y     = ey(e)
    is_mj = (round(e, 6) % 5 == 0)
    layer = 'GRID_MJ' if is_mj else 'GRID_MN'
    lw    = 13 if is_mj else 5
    mf.add_line((bx0, y), (bx1, y),
                dxfattribs={'layer': layer, 'lineweight': lw})
    e = round(e + 1, 6)

# ── Profile box ───────────────────────────────────────────────────
mf.add_lwpolyline([(bx0,by0),(bx1,by0),(bx1,by1),(bx0,by1),(bx0,by0)],
                  dxfattribs={'layer':'AXES','lineweight':50})

# ── Elevation axis ticks & labels (left of profile) ──────────────
e = el_floor
while e <= el_ceil + 0.01:
    y     = ey(e)
    is_mj = (round(e, 6) % 5 == 0)
    # minor tick left side
    mf.add_line((bx0, y), (bx0 - TICK_EL_MN, y),
                dxfattribs={'layer': 'ANNOT', 'lineweight': 5})
    if is_mj:
        mf.add_line((bx0, y), (bx0 - TICK_EL_MJ, y),
                    dxfattribs={'layer': 'ANNOT', 'lineweight': 25})
        place_text(mf, f'{e:.1f}', bx0 - TICK_EL_MJ - 15, y,
                   TH_TICK, 'ANNOT', align=TextEntityAlignment.MIDDLE_RIGHT)
    e = round(e + 1, 6)

# Elevation axis title
place_text(mf, 'Elevation (m)',
           bx0 - TICK_EL_MJ - TH_TICK*7, ey((el_floor+el_ceil)/2),
           TH_AX, 'ANNOT', rotation=90, align=TextEntityAlignment.MIDDLE_CENTER)

# ── Profile lines ─────────────────────────────────────────────────
mf.add_lwpolyline([(sx(s_),ey(e_)) for s_,e_ in zip(sta,terr)],
                  dxfattribs={'layer':'TERRAIN','lineweight':35})
mf.add_lwpolyline([(sx(s_),ey(e_)) for s_,e_ in zip(sta,w200)],
                  dxfattribs={'layer':'WSE_200','lineweight':50})
mf.add_lwpolyline([(sx(s_),ey(e_)) for s_,e_ in zip(sta,w500)],
                  dxfattribs={'layer':'WSE_500','lineweight':50})

# ── DATA BAND ─────────────────────────────────────────────────────
# Outer border (left + right sides of data band area)
mf.add_line((bx0, band_bot), (bx0, band_top),
            dxfattribs={'layer':'BAND_BDR','lineweight':50})
mf.add_line((bx1, band_bot), (bx1, band_top),
            dxfattribs={'layer':'BAND_BDR','lineweight':50})
mf.add_line((bx0, band_bot), (bx1, band_bot),
            dxfattribs={'layer':'BAND_BDR','lineweight':50})

for row_idx, (label, vals, fmt) in enumerate(BAND_ROWS):
    y_top    = band_top - row_idx * ROW_H
    y_center = row_cy(row_idx)

    # Horizontal row border
    mf.add_line((bx0, y_top), (bx1, y_top),
                dxfattribs={'layer':'BAND_BDR','lineweight':35})

    # Row label (left margin)
    place_text(mf, label, bx0 - 20, y_center,
               TH_TICK, 'BAND_LABEL', align=TextEntityAlignment.MIDDLE_RIGHT)

    # Cell values at every 100 m
    for s_val, v in zip(sta_b, vals):
        x = sx(s_val)
        place_text(mf, fmt.format(v), x, y_center,
                   TH_BAND, 'BAND_TEXT', rotation=90,
                   align=TextEntityAlignment.MIDDLE_CENTER)

# ── Legend (upper-right corner inside profile box) ────────────────
leg_x = sx(sta_max) - LEG_SAMP - 200
leg_y = by1 - TH_TITLE * 3
legend_entries = [
    ('WSE_500', 'WSE 500-yr', 1,  50),
    ('WSE_200', 'WSE 200-yr', 5,  50),
    ('TERRAIN', 'Ground Surface', 3, 35),
]
for i, (lyr, lbl, col, lw) in enumerate(legend_entries):
    ly = leg_y - i * LEG_DY
    mf.add_line((leg_x, ly), (leg_x+LEG_SAMP, ly),
                dxfattribs={'layer': lyr, 'lineweight': lw})
    place_text(mf, lbl, leg_x+LEG_SAMP+25, ly,
               TH_LEG, 'LEGEND', align=TextEntityAlignment.MIDDLE_LEFT)

# Legend box
leg_pad = 25
box_h   = len(legend_entries) * LEG_DY + leg_pad
leg_lbl_max_w = TH_LEG * 0.6 * 15   # ~15 chars
mf.add_lwpolyline([
    (leg_x - leg_pad, leg_y + leg_pad),
    (leg_x + LEG_SAMP + leg_lbl_max_w + leg_pad, leg_y + leg_pad),
    (leg_x + LEG_SAMP + leg_lbl_max_w + leg_pad, leg_y - box_h + leg_pad),
    (leg_x - leg_pad, leg_y - box_h + leg_pad),
    (leg_x - leg_pad, leg_y + leg_pad),
], dxfattribs={'layer':'ANNOT','lineweight':25})

# ── Title ─────────────────────────────────────────────────────────
cx = sx(sta_max / 2)
ty_base = by1 + 50
place_text(mf, 'MAJLAS FLOOD PROTECTION - LONGITUDINAL PROFILE  (WITH DAM)',
           cx, ty_base, TH_TITLE, 'BORDER',
           align=TextEntityAlignment.BOTTOM_CENTER)
place_text(mf,
    'Q200 & Q500 Water Surface Elevations  |  VE = 10:1  |  Sta 0 - 5169 m',
    cx, ty_base + TH_TITLE + 18, TH_AX, 'BORDER',
    align=TextEntityAlignment.BOTTOM_CENTER)

doc_f.saveas(os.path.join(OUT, 'Profile.dxf'))
print(f'  Profile.dxf saved  (VE={VE}, data band {N_ROWS} rows x {len(sta_b)} cols)')
print(f'Done: {OUT}')
