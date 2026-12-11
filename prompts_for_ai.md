# 看板升级 AI 协作 prompts(2026-12-11 更新,已融入组员 D 部分参数文档)

用法:每次开新对话(或上下文断了)时,先粘贴【背景块】,再粘贴对应 Step 的 prompt。
每步跑通验收后再进行下一步。

---

## 背景块(每次开场必贴)

你是我的开发助手。项目:香港科技大学「极端降雨入口淹没 What-if 数字孪生看板」课程项目。

**环境要求(必须遵守):**
- 工作目录 `D:\港科硕\5103 digital twin\project\`
- 所有 Python/装包都用项目虚拟环境 `D:\港科硕\5103 digital twin\project\.venv\Scripts\python.exe`;**不要用 Anaconda base**(它的 pandas/numexpr 已损坏,会刷屏报 `_ARRAY_API not found`)
- 运行看板:`cd D:\港科硕\5103 digital twin\project` 后执行 `.venv\Scripts\python.exe -m streamlit run app.py`,浏览器看 http://localhost:8501

**现有数据(直接可用,不要重新处理):**
1. `data\UG_doors_master_filled.xlsx`(工作表 Doors,90 行)—— 门表。关键列:
   - `door_id` / `building`(UG4、UG8、UG9) / `level` / `width_m` / `height_m` / `exterior`(Yes/No)
   - `threshold_elev_m\n门槛绝对标高` / `Δz_m\n门槛-地坪`(门槛高于门外地坪的高度;UG4 有 14 个实测值;**UG8/UG9 的 0.15 值是占位,不可信,按"待测"处理**;部分门缺失)
   - `x_m` / `y_m` —— **已配准的 HK1980 Grid 坐标(EPSG:2326,单位米),直接可用**
2. `data\DTM_2020_TIFF\DTM_2020_TIFF\` 下的 GeoTIFF(0.5 m 分辨率,EPSG:2326):
   - `01_HKUST_DTM_Raw.tif`(地形)/ `03_Slope_Percent.tif`(坡度%)/ `05_DTM_Building_Burned.tif` / `06_Flow_Accum_Cells.tif`(汇流累积) / `07_Catchment_Area_A_m2.tif`(汇水面积,m²)
3. `data\DTM_2020_TIFF\DTM_2020_TIFF\分区统计（水量排名）.gpkg` —— 779 栋建筑面(EPSG:2326),属性含 `Flow_max`(每栋楼汇流累积最大值,风险分级着色依据)
4. 现有 `app.py`:Streamlit 看板,已有 A/B 场景滑块、KPI 卡、基线 vs 干预对比散点、资产表、CSV 导出、深绿主题;`calculate()` 是占位 demo 模型,待替换。界面风格保持一致。

**组内统一的工程参数(来自组员 D 的规范文档,必须照此实现,不要自己另定):**
- 情景:主情景 A=50 mm/h(红雨阈值)、B=70 mm/h(黑雨阈值)、C=150 mm/h(压力测试);对照 D=134 mm/h(乡郊排水道 50 年一遇参考)。三个主情景统一 1 小时历时
- 径流系数:主情景 C_eff=0.90(铺装主导),敏感性 0.80-0.95,上界对照 C=1.00;按子区面积加权 C_eff=Σ(C_i×A_i)/ΣA_i
- 曼宁 n:铺装步道 0.013,混凝土排水沟 0.015,粗糙自然路径 0.030;V=(1/n)·R^(2/3)·S^(1/2)
- 峰值径流:Q_p = C_eff × i × A / 3,600,000(m³/s,i=mm/h,A=m²)
- 排水堵塞口径:Inlet_Open_Ratio φ_open∈[0,1],Qd_eff=φ_open×Qd_cap,Qnet=max(0,Qp−Qd_eff);φ 联调对比五档 1.00/0.75/0.50/0.25/0;Drainage_Status:≥0.75 Normal,0.40-0.75 Maintenance,<0.40 Blocked;**φ 只折减排水能力,不能直接乘水深**
- 风险分级(按有效保护高度 Hs 与水深 h):
  - Low:h < 0.80·Hs 且 Freeboard(=Hs−h)≥ 0.10 m
  - Medium:h < Hs 但不满足 Low
  - High:h ≥ Hs;若 Hs≤0 且 h>0 直接判 High
  - Undetermined:缺 h 或 Hs(Δz 待测的门)
- 挡水板:高度从卡槽底面竖直投影量取;未装挡板时 Hs=Δz,装了挡板 Hs=Δz+板高
- 输出字段(资产表/CSV 导出)尽量对齐组内字段表:Entrance_ID、Building、Level、Catchment_Area_A、Door_Width_B、Delta_z、Inlet_Open_Ratio、Rainfall_i、Runoff_C、Water_Depth_h、Freeboard、Risk_Level、Drainage_Status、x_m、y_m

**关键提醒:**
- 门坐标是 HK1980(EPSG:2326)米制投影,**上地图前必须用 pyproj 转 WGS84(EPSG:4326)**
- UG8/UG9 的 Δz 全是 0.15 占位值:一律按"待测(Undetermined)"处理,不要当 0.15 用
- 看板保留「DEMO ESTIMATES / NOT AN ENGINEERING FORECAST」声明;图表标题用 screening/scenario/stress test 措辞
- 不要改动 data 目录下的原始数据文件;代码改动只限 app.py(或新增模块文件)

---

## Step 1:地图沙盘

基于背景块,做第一步:给看板加「校园地图沙盘」。

1. 在项目 venv 安装 `pydeck` 和 `pyproj`。如果 pydeck 底图加载不出来,改用 `folium` + OpenStreetMap 底图(免 token)
2. 数据准备:读 `分区统计（水量排名）.gpkg` 的建筑面(venv 里 `pip install pyogrio` 或 geopandas),几何从 EPSG:2326 转 4326;`Flow_max` 对数(log10)分级着色:低风险绿 → 高风险红,带图例;读 `UG_doors_master_filled.xlsx` 的门点转 4326,Δz 有效的门按风险上色,待测的灰色
3. 在 `app.py` 新增 tab「Campus Map」:底图 + 建筑 choropleth + 门点图层 + 图例;点击门点弹详情(建筑/楼层/门槛/宽度/风险/待测标记)
4. 保持深绿主题、其余 tab 和 A/B 场景不坏

**验收:** 无报错;地图显示 779 栋建筑和 90 个门点;UG4/UG8/UG9 出现在约 x 845550-845730、y 821900-822030 处;点门有弹窗。

---

## Step 2:真实水文模型(替换 demo)

基于背景块,做第二步:把 `calculate()` 的占位模型换成组内统一口径的简化径流模型。

1. venv 里 `pip install rasterio`;读 `07_Catchment_Area_A_m2.tif`,在每扇门 (x_m,y_m,EPSG:2326,与栅格同坐标系)采样上游汇水面积 A;采样值 ≤0 或 >10000 时回退 200 m² 并标记;坡度 S 从 `03_Slope_Percent.tif` 采样(%)转小数
2. 严格按组内参数实现:
   - Q_p = C_eff × i × A / 3,600,000(m³/s);C_eff 主情景 0.90,侧栏提供 0.80-0.95 敏感性和 1.00 上界选项
   - Qd_eff = φ_open × Qd_cap;Qnet = max(0, Qp − Qd_eff);φ_open 接现有「Drainage availability %」滑块(100%→1.0,50%→0.5,0%→0);Qd_cap 用假设基准值(如 A×0.02 L/s)并在注释写明是假设,待现场标定
   - 水深:曼宁均匀流筛查 V=(1/n)·R^(2/3)·S^(1/2),R 取简化假设(如 R≈h,或 R≈h·w/(w+2h) 迭代求解);n 按路径表面 0.013/0.015/0.030 由侧栏选择,默认 0.013;注释写明"一维筛查假设"
   - 风险分级严格按背景块的 Low/Medium/High/Undetermined 规则;Δz 待测的门输出 Undetermined,不参与越槛计数
3. 情景预设:侧栏加 A=50/B=70/C=150 三个预设按钮(对应红雨/黑雨/压力测试),同时保留手动滑块;基线 vs 干预对比逻辑保留(干预=挡水板高度+φ_open 变化)
4. 输出字段对齐组内字段表(见背景块),CSV 导出同步

**验收:** 情景 A(50mm/h、φ=1.0、无挡板)下,有实测 Δz 的 UG4 门多数 Low、个别 Medium;情景 C(150mm/h、φ=0)下多数 High;UG8/UG9 的门全部 Undetermined(占位 Δz 未清空前);水深量级 0-0.8 m;无报错。

---

## Step 3:解释图层与收尾

基于背景块,做第三步:完善「解释性」和数据质量呈现。

1. 门详情加:上游汇水面积、坡度、所在建筑 Flow_max 全校排名(百分位)、门槛数据状态(实测/占位/待测)、Drainage_Status
2. 地图图层开关:建筑风险着色 / 坡度底图(`03_Slope_Percent.tif` 分级) / 门点
3. 资产表加「汇水面积」「坡度」「Flow_max 排名」「Drainage_Status」列,CSV 导出同步
4. 「Data & Model」tab 更新:数据来源、组内参数依据(DSD Stormwater Drainage Manual 第五版、红雨/黑雨阈值、2024 立法会答复)、模型公式、假设清单、已知限制(Δz 待测清单、OSM 轮廓误差约 1-3m、简化一维筛查模型非 CFD、Qd_cap 为假设值)
5. 保持所有已有功能不坏

**验收:** 完整流程无报错;导出 CSV 含新列且字段名对齐组内字段表;待测门全程明确标注;「Data & Model」内容与实现一致。

---

## 给 AI 的通用注意事项(出现问题时再贴)

- 报错就把完整 traceback 贴给我,不要猜
- 先保证旧功能不坏,再添加新功能
- 不要动 `data\` 里的原始数据;输出用新文件名
- Streamlit 的 `@st.cache_data` 缓存栅格采样时,key 要包含降雨/排水/挡板参数,否则场景切换不刷新
- 组员给的参数是"联调口径",实现时保持数值一致,但注释里说明哪些是假设(Qd_cap 等)
