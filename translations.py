# translations.py — 中英双语界面文案。数据值(CSV/Risk_Level 等)保持英文规范值,仅显示层翻译。
T = {
    "page_title": {"en": "Campus Flood Twin | HKUST", "zh": "校园洪水孪生 | 港科大"},
    "eyebrow_sidebar": {"en": "HKUST · DIGITAL TWIN", "zh": "港科大 · 数字孪生"},
    "scenario_controls": {"en": "Scenario Controls", "zh": "情景控制"},
    "scenario_caption": {"en": "Compare rainfall, drainage, and entrance protection.",
                         "zh": "对比降雨、排水与入口防护的不同组合。"},
    "presets_caption": {"en": "Presets (mm/h) · A 50 · B 70 · C 150 · D 134 (reference)",
                        "zh": "预设 (mm/h) · A 50 · B 70 · C 150 · D 134 (参考)"},
    "baseline": {"en": "Baseline", "zh": "基线"},
    "intervention": {"en": "Intervention", "zh": "干预"},
    "rainfall_mm_h": {"en": "rainfall (mm/h)", "zh": "降雨强度 (mm/h)"},
    "baseline_drainage": {"en": "Baseline drainage availability (%)", "zh": "基线排水可用率 (%)"},
    "intervention_drainage": {"en": "Intervention drainage availability (%)", "zh": "干预排水可用率 (%)"},
    "barrier_mm": {"en": "Flood barrier height (mm)", "zh": "挡水板高度 (mm)"},
    "runoff_c": {"en": "Runoff coefficient C", "zh": "径流系数 C"},
    "approach_surface": {"en": "Approach surface", "zh": "门前地面类型"},
    "model_caption": {"en": "Model", "zh": "模型"},
    "no_selection": {"en": "Select a building and floor with exterior entrances.",
                     "zh": "请选择有外部门的楼栋和楼层。"},
    "hero_kicker": {"en": "CAMPUS RESILIENCE · HKUST", "zh": "校园韧性 · 港科大"},
    "hero_title": {"en": "Flood Scenario Explorer", "zh": "洪水情景探索器"},
    "hero_sub": {"en": "Screen entrance flood risk under extreme rainfall.",
                 "zh": "极端降雨情景下，筛查各入口的洪水风险。"},
    "demo_badge": {"en": "DEMO ESTIMATES / NOT AN ENGINEERING FORECAST",
                   "zh": "演示估算 / 非工程预报"},
    "kpi_entrances": {"en": "EXTERIOR ENTRANCES", "zh": "外部门数量"},
    "kpi_classified": {"en": "{n} classified · {m} undetermined", "zh": "{n} 已评估 · {m} 待确定"},
    "kpi_base_high": {"en": "BASELINE HIGH RISK", "zh": "基线高风险"},
    "kpi_inter_high": {"en": "INTERVENTION HIGH RISK", "zh": "干预高风险"},
    "kpi_change": {"en": "CHANGE IN HIGH RISK", "zh": "高风险变化"},
    "kpi_change_note": {"en": "Intervention count minus baseline count", "zh": "干预数量减去基线数量"},
    "kpi_inlet": {"en": "{rain} mm/h · inlet {drain:.0%} open", "zh": "{rain} mm/h · 排水口开 {drain:.0%}"},
    "tab_overview": {"en": "Risk Overview", "zh": "风险总览"},
    "tab_map": {"en": "Campus Map", "zh": "校园地图"},
    "tab_bim": {"en": "BIM Model", "zh": "BIM 模型"},
    "tab_assets": {"en": "Entrance Assets", "zh": "入口资产表"},
    "tab_model": {"en": "Data & Model", "zh": "数据与模型"},
    "depth_screening": {"en": "Entrance depth screening", "zh": "入口积水深度筛查"},
    "depth_caption": {"en": "Bars show intervention water depth. Color indicates risk or missing threshold data.",
                      "zh": "条形图显示干预情景的积水深度，颜色表示风险等级。"},
    "depth_axis": {"en": "Screening depth (m)", "zh": "筛查水深 (m)"},
    "risk_axis": {"en": "Risk", "zh": "风险"},
    "catchment_axis": {"en": "Catchment (m²)", "zh": "汇水面积 (m²)"},
    "freeboard_axis": {"en": "Freeboard (m)", "zh": "富余量 (m)"},
    "base_vs_inter": {"en": "Baseline vs. intervention", "zh": "基线 vs 干预"},
    "base_vs_inter_caption": {"en": "Barrier height changes protection height; the depth plot compares the rainfall and drainage response.",
                              "zh": "挡水板改变防护高度；散点图对比基线/干预的积水深度。"},
    "baseline_depth": {"en": "Baseline depth (m)", "zh": "基线水深 (m)"},
    "intervention_depth": {"en": "Intervention depth (m)", "zh": "干预水深 (m)"},
    "lowest_freeboard": {"en": "Lowest intervention freeboard", "zh": "干预下富余量最小的门"},
    "freeboard_needed": {"en": "An entrance threshold measurement is needed to rank protection.",
                         "zh": "需要门槛实测值才能排序防护余量。"},
    "exceedance_axis": {"en": "Exceedance (m)", "zh": "越槛深度 (m)"},
    "map_subheader": {"en": "Campus map sandbox", "zh": "校园地图沙盘"},
    "basemap": {"en": "Basemap", "zh": "底图"},
    "basemap_help": {"en": "Choose OpenStreetMap if the CARTO basemap is unavailable.",
                     "zh": "CARTO 底图加载不出来时，请切换到 OpenStreetMap。"},
    "layer_buildings": {"en": "Building Flow_max", "zh": "建筑汇流最大值"},
    "layer_slope": {"en": "Terrain slope (%)", "zh": "地形坡度 (%)"},
    "layer_entrances": {"en": "Entrance points", "zh": "入口点"},
    "map_pick_caption": {"en": "Select an entrance to inspect its intervention risk and supporting data.",
                         "zh": "点击入口查看干预风险与支撑数据。"},
    "map_no_coords": {"en": "This selection has no usable door coordinates.", "zh": "当前选择没有可用的门坐标。"},
    "map_building_error": {"en": "Building outlines and rankings are unavailable: {err}",
                           "zh": "建筑轮廓与排名不可用：{err}"},
    "map_slope_error": {"en": "Terrain slope layer is unavailable: {err}", "zh": "地形坡度图层不可用：{err}"},
    "map_popup_threshold": {"en": "Threshold {threshold} · Door width {width}", "zh": "门槛 {threshold} · 门宽 {width}"},
    "entrance_details": {"en": "Entrance details", "zh": "入口详情"},
    "assets_left": {"en": "Entrance section comparison", "zh": "单个入口前后对比"},
    "assets_entrance": {"en": "Entrance", "zh": "入口"},
    "assets_register": {"en": "Entrance asset register", "zh": "入口资产台账"},
    "assets_caption": {"en": "Main columns show the intervention. Scroll for baseline results and changes.",
                       "zh": "主列显示干预情景，向右滚动可见基线结果与变化量。"},
    "assets_threshold_caption": {"en": "Threshold Δz: {dz} m · {status}", "zh": "门槛 Δz：{dz} m · {status}"},
    "assets_catchment_caption": {"en": "Catchment area {a:.2f} m² · {src}", "zh": "汇水面积 {a:.2f} m² · {src}"},
    "assets_freeboard_caption": {"en": "Freeboard: {before} m → {after} m", "zh": "富余量：{before} m → {after} m"},
    "export_csv": {"en": "Export baseline and intervention CSV", "zh": "导出基线/干预 CSV"},
    "model_located": {"en": "Located entrances", "zh": "已定位入口"},
    "model_catchment_ok": {"en": "Valid catchment samples", "zh": "有效汇水采样"},
    "model_catchment_help": {"en": "{n} entrances use the 200 m² fallback.", "zh": "{n} 个入口使用 200 m² 回退值。"},
    "model_thresholds": {"en": "Thresholds available", "zh": "已测门槛数"},
    "assumed_expander": {"en": "Assumed thresholds · {n} entrances (not field-checked)",
                         "zh": "假设门槛清单 · {n} 个入口（未经现场核验）"},
    "bim_subheader": {"en": "BIM model viewer", "zh": "BIM 模型展示"},
    "bim_caption": {"en": "Geometry exported from the Revit models (local coordinates, m). Door colors show the current intervention risk.",
                    "zh": "几何来自 Revit 模型导出（模型内坐标，米）。门点颜色 = 当前干预情景的风险等级。"},
    "bim_ug4": {"en": "UG4 model", "zh": "UG4 模型"},
    "bim_ug89": {"en": "UG8-9 model", "zh": "UG8-9 模型"},
    "bim_walls": {"en": "walls", "zh": "墙体"},
    "bim_doors": {"en": "exterior doors", "zh": "外部门"},
    "bim_model_pick": {"en": "Model", "zh": "选择模型"},
    "bim_3d_title": {"en": "Local 3D view", "zh": "局部三维视图"},
    "bim_table_title": {"en": "Entrance attribute table (BIM)", "zh": "入口属性表（BIM）"},
    "bim_col_id": {"en": "Door ID", "zh": "门编号"},
    "bim_col_type": {"en": "Family type", "zh": "门类型"},
    "bim_col_width": {"en": "Width (m)", "zh": "门宽 (m)"},
    "bim_col_height": {"en": "Height (m)", "zh": "门高 (m)"},
    "bim_col_level_elev": {"en": "Level elev. (m)", "zh": "楼层标高 (m)"},
    "bim_col_sill": {"en": "Sill (m)", "zh": "底高度 (m)"},
    "bim_col_thr_elev": {"en": "Threshold elev. (m)", "zh": "门槛标高 (m)"},
    "bim_col_dz": {"en": "Δz (m)", "zh": "门槛高差 Δz (m)"},
    "bim_col_loc": {"en": "Location note", "zh": "位置备注"},
    "chip_drain": {"en": "drain", "zh": "排水"},
    "chip_barrier": {"en": "barrier", "zh": "挡板"},
    "pill_doors": {"en": "doors", "zh": "扇门"},
    "data_updated": {"en": "Data updated", "zh": "数据更新"},
    "screening_tag": {"en": "SCREENING · V1.0", "zh": "筛查模型 · V1.0"},
    "login_kicker": {"en": "HKUST · DIGITAL TWIN · ACCESS", "zh": "港科大 · 数字孪生 · 访问入口"},
    "login_title": {"en": "Sign in", "zh": "登录"},
    "login_sub": {"en": "Enter your team credentials to open the Flood Scenario Explorer.",
                  "zh": "输入团队账号密码，进入洪水情景探索器。"},
    "login_user": {"en": "Username", "zh": "账号"},
    "login_password": {"en": "Password", "zh": "密码"},
    "login_button": {"en": "Sign in", "zh": "登录"},
    "login_error": {"en": "Incorrect username or password.", "zh": "账号或密码错误。"},
    "login_unconfigured": {"en": "Login credentials are not configured for this deployment (set them in .streamlit/secrets.toml or the cloud Secrets panel).",
                           "zh": "此部署尚未配置登录凭据（请在 .streamlit/secrets.toml 或云端 Secrets 面板中设置）。"},
    "login_footer": {"en": "Course project · DISC5103 · entrance flood screening",
                     "zh": "课程项目 · DISC5103 · 入口洪水筛查"},
    "tab_ai": {"en": "AI Assistant", "zh": "AI 助手"},
    "ai_no_key": {"en": "The AI assistant is not configured on this deployment. Add an `[ai]` section "
                        "(`api_key`, `base_url`, `model`) to `.streamlit/secrets.toml` (local) or the cloud "
                        "Secrets panel, then reboot the app.",
                  "zh": "此部署尚未配置 AI 助手。请在 `.streamlit/secrets.toml`（本机）或云端 Secrets 面板中"
                        "添加 `[ai]` 配置段（`api_key`、`base_url`、`model`），然后重启应用。"},
    "ai_summary_title": {"en": "Scenario summary", "zh": "情景摘要"},
    "ai_summary_button": {"en": "Generate scenario summary", "zh": "生成情景摘要"},
    "ai_summary_hint": {"en": "One click: the assistant reads the current baseline/intervention results and "
                              "writes a short risk summary with operational recommendations.",
                        "zh": "一键生成：助手读取当前基线/干预结果，写一段风险总结与运营建议。"},
    "ai_chat_title": {"en": "Ask the dashboard", "zh": "对话查询"},
    "ai_chat_caption": {"en": "Natural-language control of the intervention scenario, e.g. "
                             "\"set the intervention rainfall to 150 and block the drains, then tell me the "
                             "five most dangerous entrances\".",
                        "zh": "用自然语言控制干预情景，例如：“把干预雨强调到 150、排水堵死，告诉我最危险的 5 个门”。"},
    "ai_chat_placeholder": {"en": "Ask or command the dashboard…", "zh": "提问或下达情景指令…"},
    "ai_spinner": {"en": "AI is analysing…", "zh": "AI 分析中…"},
    "ai_applied": {"en": "Scenario updated: {changes}.", "zh": "情景已更新：{changes}。"},
    "ai_not_configured": {"en": "AI assistant is not configured.", "zh": "AI 助手未配置。"},
    "ai_call_failed": {"en": "AI call failed: {err}", "zh": "AI 调用失败：{err}"},
    "ai_unrelated": {"en": "I can only help with the flood-risk dashboard — ask about scenarios, entrances, or give a scenario command.",
                     "zh": "我只能回答洪水看板相关的问题——请提问情景/入口相关内容，或下达情景指令。"},
    "surface_paved": {"en": "Paved walkway", "zh": "铺装步道"},
    "surface_drain": {"en": "Concrete drain", "zh": "混凝土排水沟"},
    "surface_rough": {"en": "Rough natural path", "zh": "粗糙自然路径"},
    "unavailable": {"en": "Unavailable", "zh": "不可用"},
    "campus_wide": {"en": "campus-wide", "zh": "全校排名"},
    "risk_low": {"en": "Low", "zh": "低风险"},
    "risk_medium": {"en": "Medium", "zh": "中风险"},
    "risk_high": {"en": "High", "zh": "高风险"},
    "risk_undetermined": {"en": "Undetermined", "zh": "待确定"},
    "drain_normal": {"en": "Normal", "zh": "正常"},
    "drain_maintenance": {"en": "Maintenance", "zh": "需维护"},
    "drain_blocked": {"en": "Blocked", "zh": "堵塞"},
    "thr_measured": {"en": "Field measured", "zh": "现场实测"},
    "thr_assumed": {"en": "Assumed (member master)", "zh": "假设值（组员表）"},
    "thr_pending": {"en": "Pending measurement", "zh": "待实测"},
    "detail_building": {"en": "Building", "zh": "楼栋"},
    "detail_floor": {"en": "Floor", "zh": "楼层"},
    "detail_threshold": {"en": "Threshold above exterior ground", "zh": "门槛高出室外地面"},
    "detail_width": {"en": "Door width", "zh": "门宽"},
    "detail_thr_status": {"en": "Threshold data", "zh": "门槛数据"},
    "detail_catchment": {"en": "Upstream catchment", "zh": "上游汇水面积"},
    "detail_slope": {"en": "Entrance slope", "zh": "门前坡度"},
    "detail_flow": {"en": "Building Flow_max rank", "zh": "建筑汇流排名"},
    "detail_drainage": {"en": "Drainage status", "zh": "排水状态"},
    "detail_risk": {"en": "Entrance risk", "zh": "入口风险"},
    "legend_entrance_risk": {"en": "Entrance risk", "zh": "入口风险"},
    "legend_building_flow": {"en": "Building log₁₀(Flow_max)", "zh": "建筑 log₁₀(汇流最大值)"},
    "legend_slope": {"en": "Terrain slope", "zh": "地形坡度"},
    "flow_lowest": {"en": "Lowest", "zh": "最低"},
    "flow_lower": {"en": "Lower", "zh": "较低"},
    "flow_moderate": {"en": "Moderate", "zh": "中等"},
    "flow_higher": {"en": "Higher", "zh": "较高"},
    "flow_highest": {"en": "Highest", "zh": "最高"},
    "rain_names": {
        "A": {"en": "Red rain threshold", "zh": "红雨阈值"},
        "B": {"en": "Black rain threshold", "zh": "黑雨阈值"},
        "C": {"en": "Stress test", "zh": "压力测试"},
        "D": {"en": "50-year rural drain reference", "zh": "乡郊排水 50 年一遇参考"},
    },
    "tooltip_text": {"en": "{id} · {building} · {level}\nThreshold: {threshold}\nDoor width: {width}\nRisk: {risk}\nThreshold data: {status}",
                     "zh": "{id} · {building} · {level}\n门槛：{threshold}\n门宽：{width}\n风险：{risk}\n门槛数据：{status}"},
    "profile_depth_name": {"en": "Screening water depth", "zh": "筛查积水深度"},
    "profile_protection_name": {"en": "Effective protection height", "zh": "有效防护高度"},
    "profile_y_title": {"en": "Height from exterior ground (m)", "zh": "距室外地面高度 (m)"},
    "model_sources": {
        "en": """#### Data sources and map interpretation

- **Entrances and field measurements.** `UG_doors_master_filled.xlsx` supplies exterior door IDs, hall and floor,
  HK1980 Grid coordinates (EPSG:2326), widths and threshold heights above the exterior ground.
- **Terrain and drainage.** The project DTM derivatives `07_Catchment_Area_A_m2.tif` and
  `03_Slope_Percent.tif` supply door samples. Catchment area uses the team's A_max convention
  (maximum cell) and slope uses S_mean (mean cell) within a 2 m circle around each door,
  matching the member pinning tool. Slope is divided by 100 for the model. The map uses a
  resampled slope preview in percentage bands.
- **Buildings.** The OSM-derived `分区统计（水量排名）.gpkg` supplies building footprints and flow accumulation
  maxima. Building colors use five equal intervals on `log10(Flow_max)`. The percentile is the share of
  campus-layer buildings with a valid positive value at or below the building's `Flow_max`. UG4, UG8
  and UG9 are linked by their hall names. Door risk is computed separately from local water depth and threshold height.
- **Map coordinates.** Door points and footprints are converted to WGS84 (EPSG:4326) for display.""",
        "zh": """#### 数据来源与地图说明

- **入口与实测数据。** `UG_doors_master_filled.xlsx` 提供外部门编号、楼栋与楼层、
  HK1980 格网坐标（EPSG:2326）、门宽以及门槛高出室外地面的高度。
- **地形与排水。** 项目 DTM 衍生产品 `07_Catchment_Area_A_m2.tif` 与
  `03_Slope_Percent.tif` 提供门点采样。汇水面积采用组内 A_max 口径（2 m 圆内最大值）、
  坡度采用 S_mean 口径（2 m 圆内平均值），与组员打点工具一致。坡度除以 100 后进入模型；
  地图使用重采样的百分比坡度预览。
- **建筑。** OSM 来源的 `分区统计（水量排名）.gpkg` 提供建筑轮廓与汇流累积最大值。
  建筑着色按 `log10(Flow_max)` 五等分。百分位 = 全校图层中有效正值不超过该建筑 `Flow_max` 的建筑占比。
  UG4、UG8、UG9 按楼名关联。门风险由局部水深与门槛高度单独计算。
- **地图坐标。** 门点与建筑轮廓均转为 WGS84（EPSG:4326）后显示。""",
    },
    "model_refs": {
        "en": """#### Engineering references and scenario settings

- The rational method and Manning uniform-flow equation follow sections 7.5.2 and 8.3.1 of the
  drainage manual. The team selects `C_eff = 0.90` for the paved baseline, a sensitivity range of 0.80–0.95,
  and an upper-bound comparison of 1.00. The team's surface settings for Manning `n` are paved walkway
  0.013, concrete drain 0.015 and rough natural path 0.030.
  [DSD Stormwater Drainage Manual, fifth edition](https://www.dsd.gov.hk/EN/Files/Technical_Manual/technical_manuals/Stormwater_Drainage_Manual_Eurocodes.pdf)
- A and B use 50 and 70 mm/h, the rainfall criteria associated with the red and black rainstorm signals.
  The team uses 150 mm/h for C as a stress test. A, B and C use one hour in the scenario metadata.
  [Hong Kong Observatory Rainstorm Warning System](https://www.hko.gov.hk/en/wservice/warning/rainstor.htm)
- D uses 134 mm/h as a reference for the 50-year design standard for main rural drainage channels.
  [17 July 2024 Legislative Council reply on rural flood prevention](https://www.info.gov.hk/gia/general/202407/17/P2024071700571p.htm)""",
        "zh": """#### 工程依据与情景设定

- 推理公式与曼宁均匀流公式依据排水手册第 7.5.2 与 8.3.1 节。组内设定：铺装基线 `C_eff = 0.90`，
  敏感性范围 0.80–0.95，上界对照 1.00。曼宁 `n` 的组内取值：铺装步道 0.013、混凝土排水沟 0.015、
  粗糙自然路径 0.030。
  [DSD 雨水排放手册（第五版）](https://www.dsd.gov.hk/EN/Files/Technical_Manual/technical_manuals/Stormwater_Drainage_Manual_Eurocodes.pdf)
- A、B 分别取 50 与 70 mm/h，对应红色/黑色暴雨警告信号的降雨标准；组内以 150 mm/h 作为 C 压力测试；
  A、B、C 的情景历时均为 1 小时。
  [香港天文台暴雨警告系统](https://www.hko.gov.hk/en/wservice/warning/rainstor.htm)
- D 取 134 mm/h，对应主要乡郊排水道 50 年一遇设计标准。
  [2024 年 7 月 17 日立法会乡郊防洪书面答复](https://www.info.gov.hk/gia/general/202407/17/P2024071700571p.htm)""",
    },
    "model_formulas": {
        "en": """#### Model formulas

- **Peak runoff.** `Qp = C_eff × i × A / 3,600,000` in m³/s, with rain intensity `i` in mm/h and area
  `A` in m². The model supports `C_eff = Σ(C_i × A_i) / ΣA_i` when subarea data are available.
- **Drainage.** `Qd_eff = φ_open × Qd_cap` and `Qnet = max(0, Qp − Qd_eff)`. The scenario's open ratio sets
  the drainage status (Normal at ≥0.75, Maintenance at 0.40 to <0.75, Blocked at <0.40).
- **Water depth.** `R = w × h / (w + 2h)`, `V = R^(2/3) × √S / n` and `Qnet = V × w × h`. The solver
  uses five fixed-point iterations from 0.01 m and records depths below 0.001 m as zero.
- **Risk.** `Hs = Δz + barrier height` and `Freeboard = Hs − h`. Low requires `h < 0.80 × Hs` and
  freeboard ≥0.10 m. Medium covers the other cases below `Hs`. High means `h ≥ Hs`.
  Missing depth or protection yields Undetermined. These doors are excluded from exceedance counts.""",
        "zh": """#### 模型公式

- **峰值径流。** `Qp = C_eff × i × A / 3,600,000`（m³/s），雨强 `i` 单位 mm/h、面积 `A` 单位 m²。
  有子区数据时支持 `C_eff = Σ(C_i × A_i) / ΣA_i` 面积加权。
- **排水。** `Qd_eff = φ_open × Qd_cap`，`Qnet = max(0, Qp − Qd_eff)`。排水状态按开口率划分：
  ≥0.75 正常、0.40–<0.75 需维护、<0.40 堵塞。
- **水深。** `R = w × h / (w + 2h)`，`V = R^(2/3) × √S / n`，`Qnet = V × w × h`。求解器从 0.01 m
  起做 5 次不动点迭代，低于 0.001 m 记为零。
- **风险。** `Hs = Δz + 挡板高度`，`Freeboard = Hs − h`。Low 要求 `h < 0.80 × Hs` 且富余量 ≥0.10 m；
  Medium 为低于 `Hs` 的其余情况；High 表示 `h ≥ Hs`。缺水深或缺防护高度判 Undetermined，且不参与越槛计数。""",
    },
    "model_limits": {
        "en": """#### Assumptions and known limits

- **Uncalibrated drainage capacity.** With no field-rated inlet capacity, a clean inlet is assumed to
  remove peak runoff at 50 mm/h and `C_eff = 0.90`. The assumption is
  `Qd_cap = 0.90 × 50 × A / 3,600,000` m³/s. Use `Qd_cap_field_m3_s` to supply a field-rated replacement.
- **Sample fallbacks.** A_max catchment values ≤0 (or missing) use 200 m². Missing or invalid
  slope (≤0 or >1 m/m) uses 0.05 m/m. Missing or nonpositive door width uses 0.90 m.
- **Flow and barrier idealizations.** The approach is a steady, one-dimensional rectangular section.
  CFD, local flow paths and drainage networks are outside this screening model. Barrier height is the
  vertical height above the bottom of its slot.
- **Footprint alignment.** Allow for an approximate 1–3 m OSM footprint offset as a project working
  assumption. Some registered door points lie farther from their named footprints. Hall identity
  comes from the door register and the GIS building name.
- **Threshold coverage.** Δz comes from the team's per-door field table
  (`UG外门门槛高差_逐门表`, tape spot-checked): 39 of 53 entrances are measured. The 14
  elevated-walkway doors use assumed values from the member master and are marked
  "Assumed · not field-checked".""",
        "zh": """#### 假设与已知限制

- **排水能力未标定。** 缺少现场标定的入水口能力时，假设干净入水口在 50 mm/h 与 `C_eff = 0.90` 下
  恰好排走自身汇水的峰值径流：`Qd_cap = 0.90 × 50 × A / 3,600,000` m³/s。
  可用 `Qd_cap_field_m3_s` 字段替换为现场标定值。
- **采样回退。** A_max 汇水面积 ≤0（或缺失）时用 200 m²；坡度缺失或无效（≤0 或 >1 m/m）用 0.05 m/m；
  门宽缺失或非正用 0.90 m。
- **水流与挡板理想化。** 模型为一维恒定均匀流的矩形断面筛查。CFD、局部流路与排水管网不在此筛查范围。
  挡板高度按卡槽底面以上的竖直高度计。
- **轮廓对齐。** 项目工作假设允许约 1–3 m 的 OSM 轮廓偏移；部分门点离其命名轮廓较远。
  楼栋身份以门表与 GIS 建筑名关联。
- **门槛覆盖。** Δz 来自组内逐门实测表（`UG外门门槛高差_逐门表`，卷尺抽测验证）：53 个入口中 39 个已实测。
  14 扇架空连廊门采用组员 master 的假设值，并标注"假设 · 未经现场核验"。""",
    },
    "site_select": {"en": "Study Site / Region", "zh": "研究场地 / 区域"},
    "site_meta_caption": {"en": "CRS: {crs} · Grid: {res} · Source: {mode}",
                          "zh": "坐标系：{crs} · 分辨率：{res} · 来源：{mode}"},
    "site_source_package": {"en": "Site Package", "zh": "标准场地包"},
    "site_source_legacy": {"en": "Legacy data/", "zh": "旧版 data/"},
    "layer_catchment": {"en": "Runoff channels (m²)", "zh": "坡面汇流通道 (m²)"},
    "legend_catchment": {"en": "Catchment area (m²)", "zh": "上游汇水面积 (m²)"},
    "map_catchment_error": {"en": "Runoff channel overlay is unavailable: {err}", "zh": "汇流通道叠加层不可用：{err}"},
    "tab_builder": {"en": "GIS Site Builder", "zh": "GIS 场地构建"},
    "bim_no_wireframe": {"en": "3D Revit wall wireframe is not bundled for this site; displaying entrance BIM attributes.",
                         "zh": "当前场地未附带 Revit 墙体三维线框，已自动展示入口 BIM 属性表。"},
    "builder_subtitle": {"en": "Run the site-agnostic GIS hydrology engine locally to onboard new regions, campuses, or buildings.",
                         "zh": "在本地调用零硬编码 GIS 水文预处理引擎，快速接入新城市、新校区或新建筑群。"},
    "builder_cloud_notice": {"en": "Cloud deployment runs in lightweight screening mode. Run the GIS preprocessing engine locally to generate a Site Package (`sites/<site_id>/`) and commit it to deploy a new region.",
                             "zh": "云端部署处于轻量推演模式。请在本地运行 GIS 预处理引擎生成标准场地包（`sites/<site_id>/`）后提交同步即可上线新区域。"},
    "builder_unavailable_notice": {"en": "Local GIS hydrology engine is unavailable ({reason}). Ensure `src/gis_hydrology` and `whitebox` are installed.",
                                   "zh": "本地 GIS 水文引擎不可用（{reason}），请确认 `src/gis_hydrology` 与 `whitebox` 已正确配置。"},
    "builder_mode_label": {"en": "Preprocessing workflow", "zh": "构建方式"},
    "builder_mode_config": {"en": "Run existing YAML / JSON config", "zh": "运行现有 YAML / JSON 配置"},
    "builder_mode_upload": {"en": "Onboard new region (upload files)", "zh": "接入新地区 / 新建筑（上传数据）"},
    "builder_no_configs": {"en": "No YAML/JSON site configs found in configs/.", "zh": "未在 configs/ 中找到场地配置文件。"},
    "builder_select_cfg": {"en": "Site configuration file", "zh": "选择场地配置文件"},
    "builder_exec_mode": {"en": "Execution mode", "zh": "运行模式"},
    "builder_exec_mode_help": {"en": "'full' recomputes all hydro rasters from raw DTM; 'reuse' reuses precomputed slope/catchment rasters.",
                               "zh": "'full' 从原始 DTM 全量重算水文栅格；'reuse' 复用已有坡度/汇流栅格秒级导出。"},
    "builder_site_id_override": {"en": "Optional site_id override", "zh": "可选覆盖 site_id"},
    "builder_breach_method": {"en": "Depression breaching", "zh": "破洼算法"},
    "builder_burn_height": {"en": "Building burn-in height (m)", "zh": "建筑阻水抬升高度 (m)"},
    "builder_buffer_radius": {"en": "Entrance buffer radius (m)", "zh": "门前统计缓冲半径 (m)"},
    "builder_output_root": {"en": "Site Package output root", "zh": "Site Package 输出目录"},
    "builder_run_btn": {"en": "Run GIS Hydrology Pipeline", "zh": "运行 GIS 水文预处理流水线"},
    "builder_running": {"en": "Running DTM -> Slope / Building Burn -> WhiteboxTools Flow Accumulation -> Site Package…",
                        "zh": "正在执行 DTM 拼接 → 裸地坡度 → 建筑抬升 → WhiteboxTools 汇流 → 场地包导出…"},
    "builder_done": {"en": "Site Package ready!", "zh": "场地包生成完成！"},
    "builder_failed": {"en": "GIS preprocessing failed", "zh": "GIS 预处理失败"},
    "builder_success": {"en": "Built Site Package `{site_id}` ({doors} doors, {buildings} buildings, CRS: {crs}) and switched dashboard to it.",
                        "zh": "已生成场地包 `{site_id}`（{doors} 扇外门，{buildings} 栋建筑，坐标系：{crs}）并自动切换看板数据源。"},
    "builder_metric_doors": {"en": "Exterior entrances", "zh": "提取外门数"},
    "builder_metric_buildings": {"en": "Buildings", "zh": "建筑数量"},
    "builder_metric_res": {"en": "DTM resolution", "zh": "DTM 分辨率"},
    "builder_metric_mode": {"en": "Validation / Mode", "zh": "校验 / 模式"},
    "builder_logs_title": {"en": "Pipeline execution logs", "zh": "流水线执行日志"},
    "builder_upload_meta": {"en": "1. New site metadata", "zh": "1. 新场地基本信息"},
    "builder_new_site_id": {"en": "Site ID (ASCII folder name)", "zh": "场地 ID（英文目录名）"},
    "builder_new_site_name": {"en": "Display name", "zh": "展示名称"},
    "builder_new_desc": {"en": "Description (optional)", "zh": "场地描述（可选）"},
    "builder_up_dtm": {"en": "2. Raw DTM GeoTIFF(s) *", "zh": "2. 原始 DTM 栅格 (.tif) *"},
    "builder_fallback_crs": {"en": "Fallback CRS (if TIFF lacks tag)", "zh": "缺省坐标系（仅当栅格无 CRS）"},
    "builder_target_crs": {"en": "Target metric CRS override", "zh": "目标米制投影覆盖（可选）"},
    "builder_up_bld": {"en": "3. Building footprints (.gpkg / .geojson) *", "zh": "3. 建筑轮廓矢量 (.gpkg / .geojson) *"},
    "builder_layer": {"en": "GPKG layer", "zh": "GPKG 图层"},
    "builder_bld_name_fields": {"en": "Building name attribute candidates", "zh": "建筑名称字段候选（逗号分隔）"},
    "builder_up_ent": {"en": "4. Entrance points (.csv / .gpkg / .geojson) *", "zh": "4. 外门点位 (.csv / .gpkg / .geojson) *"},
    "builder_ent_crs": {"en": "Entrance coordinates CRS", "zh": "门位坐标系（CSV 必填）"},
    "builder_mapping_title": {"en": "CSV column mapping & units", "zh": "CSV 字段映射与单位"},
    "builder_dim_unit": {"en": "Width / Δz unit", "zh": "门宽 / 门槛单位"},
    "builder_up_bim": {"en": "5. Optional BIM door schedule (.xlsx / .csv)", "zh": "5. 可选 BIM 门明细表 (.xlsx / .csv)"},
    "builder_bim_sheet": {"en": "Excel worksheet", "zh": "Excel 工作表"},
    "builder_bim_header_row": {"en": "Header row index (0-based)", "zh": "表头行号（从 0 开始）"},
    "builder_hydro_params": {"en": "Hydrological parameters (advanced)", "zh": "水文参数配置（高级）"},
    "builder_flow_alg": {"en": "Flow accumulation algorithm", "zh": "汇流累积算法"},
    "builder_min_slope": {"en": "Minimum slope floor (m/m)", "zh": "保底最小坡度 (m/m)"},
    "builder_build_btn": {"en": "Build Site Package & Load", "zh": "生成新场地包并加载推演"},
}


def tr(lang, key):
    entry = T[key]
    return entry[lang] if isinstance(entry, dict) and lang in entry else entry
