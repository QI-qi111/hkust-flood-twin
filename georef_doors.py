# georef_doors.py — 将 Revit 导出的内部坐标(米)配准到 HK1980 Grid (EPSG:2326)
# 方法:墙端点云 与 OSM 建筑轮廓 做 ICP(旋转+平移),再用最优变换转换门坐标
# 用法: python georef_doors.py UG4   (模型名与输出文件前缀一致)
import sys, math, sqlite3
import numpy as np
import pandas as pd
from scipy.spatial import KDTree
from shapely import wkb
from shapely.geometry import Point, LineString, MultiPoint

DATA = r'D:\港科硕\5103 digital twin\project\data'
GPKG = DATA + r'\DTM_2020_TIFF\DTM_2020_TIFF\分区统计（水量排名）.gpkg'
NAME_ZH = {'UG4': 'Undergraduate Hall IV',
           'UG89': 'Undergraduate Hall VIII',  # UG8-9 模型按 UG8 轮廓配准
           'UG8': 'Undergraduate Hall VIII',
           'UG9': 'Undergraduate Hall IX'}

def parse_gpkg_geom(blob):
    flags = blob[3]
    env_size = {0: 0, 1: 32, 2: 48, 3: 48, 4: 64}[(flags >> 1) & 7]
    return wkb.loads(blob[8 + env_size:])

def main():
    model = sys.argv[1] if len(sys.argv) > 1 else 'UG4'
    walls_csv = DATA + r'\walls_' + model.lower() + r'.csv'
    doors_csv = DATA + r'\doors_' + model.lower() + r'.csv'
    out_csv = DATA + r'\doors_' + model.lower() + r'_2326.csv'

    # 1. OSM 建筑轮廓
    con = sqlite3.connect(GPKG)
    rows = con.execute('select "name:en", geom from f where "name:en" = ?', (NAME_ZH[model],)).fetchall()
    con.close()
    if not rows:
        print('未找到建筑轮廓:', NAME_ZH[model]); return
    foot = parse_gpkg_geom(rows[0][1])
    print('轮廓:', foot.geom_type, '| parts:', len(foot.geoms), '| bbox:', [round(v, 1) for v in foot.bounds])

    # 边界密化到 0.5m 的点集 P(2326 坐标)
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
    print('边界点:', len(P))

    # 2. 墙端点(内部坐标,米)
    walls = pd.read_csv(walls_csv)
    Q = np.vstack([walls[['x1', 'y1']].values, walls[['x2', 'y2']].values])
    Q = np.unique(Q.round(3), axis=0)
    print('墙端点(去重):', len(Q))

    kd = KDTree(P)

    def fit(θ_deg, iters=12):
        c, s = math.cos(math.radians(θ_deg)), math.sin(math.radians(θ_deg))
        R = np.array([[c, -s], [s, c]])
        Qr = Q @ R.T
        t = np.zeros(2)
        for _ in range(iters):
            d, idx = kd.query(Qr + t)
            t = t + (P[idx].mean(axis=0) - (Qr + t).mean(axis=0))
        d, idx = kd.query(Qr + t)
        return math.radians(θ_deg), t, float(d.mean())

    # 3. 旋转粗搜 1°,再精修 0.1°
    best = min((fit(θ) for θ in range(0, 360, 1)), key=lambda r: r[2])
    θ0 = math.degrees(best[0])
    best = min((fit(θ0 + 0.1 * k) for k in range(-10, 11)), key=lambda r: r[2])
    print('粗配准: 旋转 %.1f°, 平移 (%.2f, %.2f), 平均距离 %.2f m' % (θ0, best[1][0], best[1][1], best[2]))

    # 4. 只用贴合好的点(<1.5 m)精修一次(排除内墙噪声)
    θr, t, _ = best
    c, s = math.cos(θr), math.sin(θr)
    R = np.array([[c, -s], [s, c]])
    d, idx = kd.query(Q @ R.T + t)
    keep = d < 1.5
    print('贴合点数: %d / %d' % (keep.sum(), len(Q)))
    Q2 = Q[keep]
    kd2 = KDTree(P)
    def fit2(θ_deg, iters=15):
        c, s = math.cos(math.radians(θ_deg)), math.sin(math.radians(θ_deg))
        R = np.array([[c, -s], [s, c]])
        Qr = Q2 @ R.T
        t = np.zeros(2)
        for _ in range(iters):
            d, idx = kd2.query(Qr + t)
            t = t + (P[idx].mean(axis=0) - (Qr + t).mean(axis=0))
        d, idx = kd2.query(Qr + t)
        return math.radians(θ_deg), t, float(d.mean())
    best2 = min((fit2(θ0 + 0.1 * k) for k in range(-10, 11)), key=lambda r: r[2])
    θr2, t2, cost2 = best2
    print('精配准: 旋转 %.1f°, 平移 (%.2f, %.2f), 平均距离 %.2f m' % (math.degrees(θr2), t2[0], t2[1], cost2))

    # 5. 转换门坐标
    c, s = math.cos(θr2), math.sin(θr2)
    R = np.array([[c, -s], [s, c]])
    doors = pd.read_csv(doors_csv)
    xy = doors[['x_m', 'y_m']].values @ R.T + t2
    doors['x_2326'] = xy[:, 0].round(3)
    doors['y_2326'] = xy[:, 1].round(3)
    doors.to_csv(out_csv, index=False, encoding='utf-8-sig')
    print('已写出:', out_csv, '| 门数:', len(doors))

    # 6. 验证:门点与轮廓的分布
    from shapely.geometry import MultiPoint as MP
    pts = [Point(x, y) for x, y in zip(doors['x_2326'], doors['y_2326'])]
    inside = sum(foot.contains(p) or foot.boundary.distance(p) < 1.0 for p in pts)
    print('验证: %d/%d 个门落在轮廓内或边界 1m 内' % (inside, len(pts)))
    bx = doors['x_2326'].min(), doors['x_2326'].max()
    by = doors['y_2326'].min(), doors['y_2326'].max()
    print('门点 bbox: x %.1f..%.1f, y %.1f..%.1f' % (bx[0], bx[1], by[0], by[1]))

if __name__ == '__main__':
    main()
