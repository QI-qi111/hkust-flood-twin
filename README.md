# HKUST 暴雨 What-if 看板

## 本地运行

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m streamlit run app.py
```

看板读取 `data/UG_doors_master.xlsx` 的 `Doors` 工作表，按 `door_id` 识别门，并纳入标记为外门的记录。门槛高差读取 `Δz_m`。有数值但缺少来源或门外地坪标高的记录标为暂定。缺少高差的门仍出现在资产清单中，越槛量留空。

汇水面积和水深仍由 `app.py` 中的演示模型计算。GIS 联调需要门点坐标及其坐标系，以及按门点提取的汇水面积和坡度。
