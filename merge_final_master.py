# merge_final_master.py — 用组员最终版 UG_doors_master_final 更新面板主表属性,保留我们的坐标
# 用法: .venv\Scripts\python.exe merge_final_master.py [最终版xlsx路径]
# 更新列: Δz、dz_source、width_m(其他列不动,坐标 x_m/y_m 保留)
import sys
from pathlib import Path

import openpyxl

DATA = Path(__file__).resolve().parent / "data"
MASTER = DATA / "UG_doors_master_filled.xlsx"
FINAL = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(
    r"C:\Users\13414\Documents\xwechat_files\wxid_20cmniwg2otq22_59e7\msg\file\2026-12\UG_doors_master_final(1).xlsx"
)

final = openpyxl.load_workbook(FINAL, data_only=False)
fws = final["Doors"]
final_rows = {r[0]: r for r in fws.iter_rows(min_row=2, values_only=True) if r[0]}

master = openpyxl.load_workbook(MASTER)
mws = master["Sheet1"]
rows = list(mws.iter_rows(values_only=True))

changed = []
for worksheet_row, r in enumerate(rows[1:], start=2):
    door_id = r[0]
    if door_id not in final_rows:
        continue
    new = final_rows[door_id]
    new_dz, new_src, new_width = new[6], new[7], new[8]
    old_dz, old_src, old_width = r[7], r[8], r[9]
    # 公式行(室内门 =IF(#REF!...))不导入,保持原样(面板只用外门)
    if isinstance(new_dz, str) and new_dz.startswith("="):
        new_dz = None
    if new_dz != old_dz:
        mws.cell(row=worksheet_row, column=8, value=new_dz)
    if new_src != old_src:
        mws.cell(row=worksheet_row, column=9, value=new_src)
    if new_width != old_width:
        mws.cell(row=worksheet_row, column=10, value=new_width)
    if new_dz != old_dz or new_src != old_src or new_width != old_width:
        changed.append((door_id, old_dz, new_dz, old_src, new_src, old_width, new_width))

master.save(MASTER)
print(f"updated rows: {len(changed)}")
for door_id, odz, ndz, osrc, nsrc, ow, nw in changed:
    print(f"  {door_id:9} Δz: {odz} -> {ndz} | src: {osrc} -> {nsrc} | width: {ow} -> {nw}")
