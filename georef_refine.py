# georef_refine.py — 用 master 表里确认过的外门点做精配准
# 外门一定在建筑轮廓上,用这 16 个点 ICP 找旋转+平移,再转换全部门
import math, sqlite3
import numpy as np
import pandas as pd
from scipy.spatial import KDTree
from shapely import wkb
from shapely.geometry import Point, LineString

DATA = r'D:\港科硕\5103 digital twin\project\data'
GPKG = DATA + r'\DTM_2020_TIFF\DTM_2020_TIFF\分区统计（水量排名）.gpkg'
MASTER = DATA + r'\UG_doors_master.xlsx'

def parse_gpkg_geom(blob):
    flags = blob[3]
    env_size = {0: 0, 1: 32, 2: 48, 3: 48, 4: 64}[(flags >> 1) & 7]
    return wkb.loads(blob[8 + env_size:])

# 1. 轮廓
con = sqlite3.connect(GPKG)
rows = con.execute('select "name:en", geom from f where "name:en" = ?', ('Undergraduate Hall IV',)).fetchall()
con.close()
foot = parse_gpkg_geom(rows[0][1])
P = []
for poly in foot.geoms:
    for ring in [poly.exterior] + list(poly.interiors):
        coords = list(ring.coords)
        for a, b in zip(coords[:-1], coords[1:]):
            seg = LineString([a, b])
            n = max(1, int(seg.length / 0.5))
            for i in range(n):
                p = seg.interpolate(i * seg.length / n)
                P.append((p.x, p.y))
P = np.array(P)
kd = KDTree(P)

# 2. 外门点(模型坐标)
m = pd.read_excel(MASTER, sheet_name='Doors')
ug4 = m[m['building'] == 'UG4'].copy()
ug4['mark'] = ug4['door_id'].str.extract(r'(\d+)$', expand=False).astype(int)
ext_marks = sorted(ug4[ug4['exterior'].astype(str).str.strip().str.lower() == 'yes']['mark'].tolist())
print('外门标记:', ext_marks)

doors = pd.read_csv(DATA + r'\doors_ug4.csv')
doors['mark'] = pd.to_numeric(doors['mark'], errors='coerce')
ext = doors[doors['mark'].isin(ext_marks)].copy()
print('CSV 中匹配到的外门:', len(ext), '| 缺失标记:', [x for x in ext_marks if x not in set(ext['mark'])])
if len(ext) < 6:
    raise SystemExit('外门点太少,停止')
Q = ext[['x_m', 'y_m']].values

def cost(θ_deg, robust=False, iters=20):
    c, s = math.cos(math.radians(θ_deg)), math.sin(math.radians(θ_deg))
    R = np.array([[c, -s], [s, c]])
    Qr = Q @ R.T
    t = np.zeros(2)
    for _ in range(iters):
        d, idx = kd.query(Qr + t)
        t = t + (P[idx].mean(axis=0) - (Qr + t).mean(axis=0))
    d, idx = kd.query(Qr + t)
    val = float(np.median(d)) if robust else float(d.mean())
    return θ_deg, t, val

# 3. 旋转粗搜 2° → 精修 0.1°
best = min((cost(θ) for θ in range(0, 360, 2)), key=lambda r: r[2])
θ0 = best[0]
best = min((cost(θ0 + 0.1 * k) for k in range(-10, 11)), key=lambda r: r[2])
θ, t, val = best
print('最优: 旋转 %.1f°, 平移 (%.2f, %.2f), 平均距离 %.2f m' % (θ, t[0], t[1], val))

# 4. 转换全部门
c, s = math.cos(math.radians(θ)), math.sin(math.radians(θ))
R = np.array([[c, -s], [s, c]])
xy = doors[['x_m', 'y_m']].values @ R.T + t
doors['x_2326'] = xy[:, 0].round(3)
doors['y_2326'] = xy[:, 1].round(3)
doors.to_csv(DATA + r'\doors_ug4_2326.csv', index=False, encoding='utf-8-sig')
print('已写出 doors_ug4_2326.csv')

# 5. 验证:外门到边界的距离
ext2 = doors[doors['mark'].isin(ext_marks)]
d, _ = kd.query(ext2[['x_2326', 'y_2326']].values)
for mk, dist in sorted(zip(ext2['mark'], d), key=lambda x: x[1], reverse=True)[:8]:
    print('  外门 %d 距边界 %.2f m' % (mk, dist))
print('外门到边界距离: max %.2f m, median %.2f m' % (d.max(), float(np.median(d))))
bx = doors['x_2326'].min(), doors['x_2326'].max()
by = doors['y_2326'].min(), doors['y_2326'].max()
print('全部门 bbox: x %.1f..%.1f, y %.1f..%.1f | 轮廓 bbox: %s' % (bx[0], bx[1], by[0], by[1], [round(v, 1) for v in foot.bounds]))
