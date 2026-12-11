# fill_master.py — 把 Dynamo 导出的门坐标匹配回 master 表,填 x_m/y_m,
# 并用模型地形面(如有)插值门外地坪,输出 *_filled.xlsx 供核对
import warnings, math
warnings.filterwarnings('ignore')
import numpy as np
import pandas as pd
from scipy.interpolate import LinearNDInterpolator

DATA = r'D:\港科硕\5103 digital twin\project\data'
MASTER = DATA + r'\UG_doors_master.xlsx'
OUT = DATA + r'\UG_doors_master_filled.xlsx'

m = pd.read_excel(MASTER, sheet_name='Doors')
m['mark'] = m['door_id'].str.extract(r'(\d+)$', expand=False).astype(int)

report = []

def load_doors(prefix):
    df = pd.read_csv(DATA + r'\doors_{}.csv'.format(prefix))
    df['mark'] = pd.to_numeric(df['mark'], errors='coerce')
    return df

def apply_transform(df, npy):
    θ, tx, ty = np.load(DATA + '\\' + npy)
    c, s = math.cos(math.radians(θ)), math.sin(math.radians(θ))
    R = np.array([[c, -s], [s, c]])
    xy = df[['x_m', 'y_m']].values @ R.T + np.array([tx, ty])
    out = df.copy()
    out['x_2326'] = xy[:, 0].round(3)
    out['y_2326'] = xy[:, 1].round(3)
    return out, (θ, tx, ty)

# ---- 地形面插值(模型内部坐标,与配准无关)----
topo_interp = {}
for prefix in ('ug4', 'ug89'):
    try:
        tp = pd.read_csv(DATA + r'\topo_{}.csv'.format(prefix))
        if len(tp) >= 4:
            interp = LinearNDInterpolator(tp[['x', 'y']].values, tp['z'].values)
            topo_interp[prefix] = interp
            report.append('{}: 地形面 {} 个三角网点,已建插值'.format(prefix, len(tp)))
        else:
            report.append('{}: 无地形面文件或点太少'.format(prefix))
    except FileNotFoundError:
        report.append('{}: 无地形面文件'.format(prefix))
    except Exception as ex:
        report.append('{}: 地形面插值失败 {}'.format(prefix, repr(ex)))

# ---- 逐建筑匹配 ----
m['x_m'] = np.nan
m['y_m'] = np.nan
m['ground_topo_m'] = np.nan
m['dz_topo_m'] = np.nan

for b, prefix in [('UG4', 'ug4'), ('UG8', 'ug89'), ('UG9', 'ug89')]:
    doors, info = apply_transform(load_doors(prefix), prefix + '_transform.npy')
    report.append('{}: 变换 θ={:.2f}° t=({:.2f},{:.2f})'.format(b, info[0], info[1], info[2]))
    sub = m[m['building'] == b]
    lvl_map = {'UG4': 'GF', 'UG8': 'GF', 'UG9': 'ugf'}
    matched = 0
    for idx, row in sub.iterrows():
        cand = doors[(doors['mark'] == row['mark']) & (doors['level'] == lvl_map[b])]
        if len(cand) == 1:
            r = cand.iloc[0]
            m.at[idx, 'x_m'] = r['x_2326']
            m.at[idx, 'y_m'] = r['y_2326']
            # 地形面插值(在模型内部坐标上插值,高程与模型同一基准)
            if prefix in topo_interp:
                gz = topo_interp[prefix](r['x_m'], r['y_m'])
                if gz is not None and np.isfinite(gz):
                    m.at[idx, 'ground_topo_m'] = round(float(gz), 3)
                    thr = row['level_elev_m\n楼层标高'] + row['sill_m\n底高度']
                    m.at[idx, 'dz_topo_m'] = round(float(thr - gz), 3)
            matched += 1
        elif len(cand) > 1:
            report.append('{}: 标记 {} 匹配到多个候选,跳过'.format(b, row['mark']))
    report.append('{}: {} / {} 门匹配并填坐标'.format(b, matched, len(sub)))

# ---- 与已有 Δz 对比 ----
have_dz = m[m['Δz_m\n门槛-地坪'].notna() & m['dz_topo_m'].notna()].copy()
if len(have_dz):
    diff = have_dz['Δz_m\n门槛-地坪'] - have_dz['dz_topo_m']
    report.append('交叉验证: {} 个门有 Δz 和地形面插值,差值 中位 {:.2f} m, 范围 {:.2f}..{:.2f}'.format(
        len(have_dz), diff.median(), diff.min(), diff.max()))
    report.append('(差值接近 0 = 地形面与已有实测一致;差一个常数 = 基准偏移;差值杂乱 = 地形面不能代表门外地坪)')

m.drop(columns=['mark'], inplace=True)
m.to_excel(OUT, index=False)
report.append('已写出 ' + OUT)
print('\n'.join(report))
