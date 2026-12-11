from zipfile import BadZipFile

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
from pyogrio.errors import DataSourceError, DataLayerError
from rasterio.errors import RasterioIOError
from shapely.errors import ShapelyError
from streamlit.components.v1 import html as component_html

from bim_view import bim_attribute_table, wireframe_3d
from campus_map import (
    ENTRANCE_LAYER, MAP_HEIGHT, deck_map, entrance_detail_rows, entrance_markers, folium_map, legend_html,
)

from flood_data import (
    BUILDINGS, CATCHMENT, CATCHMENT_FALLBACK_SOURCE, DOOR_BUILDING_NAMES, MASTER, SLOPE,
    load_building_layer, load_entrances, attach_building_flow, load_slope_overlay,
)
from flood_model import (
    MODEL_VERSION, OPEN_RATIOS, RAINFALL, RISK_COLORS, ROUGHNESS,
    RUNOFF_COEFFICIENTS, Scenario, calculate,
)
from translations import T, tr

st.set_page_config(page_title="Campus Flood Twin | HKUST", page_icon="◉", layout="wide",
                   initial_sidebar_state="expanded")

if "lang" not in st.session_state:
    st.session_state["lang"] = "zh"
LANG = st.session_state["lang"]
RISK_KEY = {"Low": "risk_low", "Medium": "risk_medium", "High": "risk_high", "Undetermined": "risk_undetermined"}


def t(key):
    return tr(LANG, key)


st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=DM+Mono:wght@400;500&family=DM+Sans:opsz,wght@9..40,400;9..40,500;9..40,600;9..40,700&display=swap');
.stApp{background:#f2f4f3;color:#142522;font-family:'DM Sans',sans-serif}
[data-testid="stHeader"]{background:transparent}
.block-container{padding-top:3.6rem;max-width:1500px}

/* ---- 侧边栏 ---- */
[data-testid="stSidebar"]{background:linear-gradient(178deg,#0e201a 0%,#132a23 55%,#162e27 100%);border-right:1px solid #24413a}
[data-testid="stSidebar"] *{color:#e8f0ec}
[data-testid="stSidebar"] .stCaption, [data-testid="stSidebar"] p{color:#93ac9f}
[data-testid="stSidebar"] hr{border-color:#2a463e}
[data-testid="stSidebar"] .stButton button{background:#1b3a30;border:1px solid #2c5243;border-radius:10px;font-weight:600;font-size:.82rem;padding:.35rem .4rem;transition:all .15s ease}
[data-testid="stSidebar"] .stButton button:hover{background:#2a4c40;border-color:#8fb5a3;transform:translateY(-1px)}
[data-testid="stSidebar"] .stButton button:active{transform:translateY(0)}
[data-testid="stSlider"] [role="slider"]{background:#7fc4ab;border:2px solid #e8f0ec;box-shadow:0 1px 6px rgba(0,0,0,.45)}
[data-testid="stSlider"] [role="slider"]:hover{background:#9ad8c0}
[data-testid="stSlider"] div[data-baseweb="slider"] > div > div{background:#3a5a4e}
[data-testid="stSelectbox"] [data-baseweb="select"] > div{background:#1b3a30;border-color:#2c5243;border-radius:10px}
[data-testid="stRadio"] label p{color:#e8f0ec}
[data-testid="stRadio"] [data-baseweb="radio"] div:first-child{background:#2c5243}

/* ---- 顶部英雄区 ---- */
.hero{background:linear-gradient(135deg,#0e211b 0%,#17382d 55%,#1f4a3a 100%);color:#f4f7f4;border-radius:18px;padding:30px 34px;margin:10px 0 18px;border:1px solid #2b4a3f;position:relative;overflow:hidden}
.hero::after{content:"";position:absolute;inset:0;background-image:linear-gradient(rgba(255,255,255,.035) 1px,transparent 1px),linear-gradient(90deg,rgba(255,255,255,.035) 1px,transparent 1px);background-size:30px 30px;pointer-events:none;mask-image:radial-gradient(ellipse at 75% 40%,black,transparent 70%)}
.hero .eyebrow{color:#8fb5a3}
.hero h1{font-size:34px;font-weight:600;letter-spacing:-.035em;margin:6px 0 8px;color:#f4f7f4}
.hero p{color:#a9c0b5;margin:0;font-size:14px;max-width:640px;line-height:1.55}

/* ---- 徽章与胶囊 ---- */
.badge{display:inline-flex;align-items:center;gap:7px;background:#e9f0ec;border:1px solid #d4e0da;color:#42604f;padding:6px 12px;border-radius:999px;font:500 10px 'DM Mono';letter-spacing:.06em}
.badge::before{content:"";width:7px;height:7px;border-radius:50%;background:#d59638;display:inline-block}
.pill-row{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin:10px 0 16px}
.pill{display:inline-flex;align-items:center;gap:7px;background:#fff;border:1px solid #e1e8e3;border-radius:999px;padding:6px 13px;font-size:12px;color:#4c635a;box-shadow:0 1px 2px rgba(16,35,30,.04)}
.pill b{color:#172d27;font-weight:600}
.pill .dot{width:7px;height:7px;border-radius:50%;display:inline-block}
.pill .sep{color:#b6c5bd;padding:0 2px}
.pill .muted{color:#93a89e;font-size:11px}

/* ---- KPI 卡 ---- */
.metric{background:#fff;border:1px solid #e1e8e3;border-radius:15px;padding:18px 20px 16px 24px;min-height:112px;position:relative;overflow:hidden;box-shadow:0 1px 2px rgba(16,35,30,.04),0 10px 28px -18px rgba(16,35,30,.25)}
.metric::before{content:"";position:absolute;left:0;top:0;bottom:0;width:4px;background:linear-gradient(180deg,#367b65,#1d4133)}
.metric-label{font:500 10.5px 'DM Mono';letter-spacing:.1em;text-transform:uppercase;color:#6b8178}
.metric-value{font-size:28px;font-weight:600;letter-spacing:-.03em;color:#142a25;margin-top:8px;font-variant-numeric:tabular-nums}
.metric-note{font-size:11.5px;color:#74887f;margin-top:2px}
div[data-testid="stMetric"]{background:white;border:1px solid #e1e8e3;padding:15px 18px;border-radius:14px;box-shadow:0 1px 2px rgba(16,35,30,.04)}

/* ---- 页签 ---- */
.stTabs [data-baseweb="tab-list"]{gap:6px;background:#e7ece9;padding:5px;border-radius:12px;width:fit-content}
.stTabs [data-baseweb="tab"]{background:#eef2f0;border-radius:9px;padding:8px 18px;font-weight:600;font-size:.88rem;color:#3c554b;border:1px solid #d9e3dd}
.stTabs [aria-selected="true"]{background:#142a25 !important;color:#f4f7f4 !important;border-color:#142a25}
.stTabs [data-baseweb="tab-highlight"]{display:none}

/* ---- 图表与表格 ---- */
[data-testid="stDataFrame"]{border:1px solid #e1e8e3;border-radius:13px;overflow:hidden}
[data-testid="stDataFrame"] [role="row"]:hover{background:#f4f7f5}
[data-testid="stExpander"] details{border:1px solid #e1e8e3;border-radius:13px;background:#fff}
[data-testid="stPlotlyChart"]{border:1px solid #e9eeeb;border-radius:13px;padding:6px;background:#fff}

/* ---- 地图 ---- */
.map-legend{display:flex;flex-wrap:wrap;gap:12px 26px;background:#fff;border:1px solid #e1e8e3;border-radius:12px;padding:12px 15px;color:#263b33;font-size:12px;box-shadow:0 1px 2px rgba(16,35,30,.04)}
.map-key{display:inline-flex;align-items:center;gap:6px;margin:3px 10px 0 0}
.map-swatch{width:11px;height:11px;border-radius:3px;display:inline-block}

/* ---- 通用 ---- */
.section-title{font-size:17px;font-weight:600;letter-spacing:-.02em;color:#172d27;margin:4px 0 2px}
.section-note{font-size:12px;color:#74887f;margin-bottom:12px}
.eyebrow{font:500 11px 'DM Mono';letter-spacing:.14em;color:#658177;text-transform:uppercase}
.stAlert{border-radius:12px}
.stDownloadButton button{background:#142a25;color:#f4f7f4;border:none;border-radius:10px;font-weight:600}
.stDownloadButton button:hover{background:#24503f;color:#fff}
[data-testid="stForm"] input{border-radius:10px !important;border:1px solid #d4e0da !important;background:#fbfcfb !important}
[data-testid="stFormSubmitButton"] button{background:#142a25;color:#f4f7f4;border:none;border-radius:10px;font-weight:600;transition:all .15s ease}
[data-testid="stFormSubmitButton"] button:hover{background:#24503f;color:#fff}
::selection{background:#bfe0d4}
</style>
""", unsafe_allow_html=True)

# 右上角语言切换
lang_row = st.columns([8, 1])
with lang_row[1]:
    target = "en" if LANG == "zh" else "zh"
    if st.button("English" if target == "en" else "中文", key="lang_toggle",
                 on_click=lambda: st.session_state.update(lang=target), width="stretch"):
        st.rerun()


def _login_credentials():
    # 账号密码只从 secrets 读取:本机 = .streamlit/secrets.toml(已 gitignore),
    # 云端 = 应用设置里的 Secrets。代码里不存任何真实凭据。
    secrets = st.secrets.get("login")
    if not secrets:
        return None, None
    return secrets.get("username", ""), secrets.get("password", "")


def render_login():
    st.markdown(
        f'<div class="hero" style="margin:14px 0 26px">'
        f'<div class="eyebrow" style="color:#8fb5a3">{t("login_kicker")}</div>'
        f'<h1 style="font-size:28px">{t("hero_title")}</h1>'
        f'<p>{t("login_sub")}</p></div>',
        unsafe_allow_html=True,
    )
    _, center, _ = st.columns([1, 1.05, 1])
    with center:
        with st.container(border=True):
            st.markdown(f'<div class="section-title" style="margin-bottom:10px">{t("login_title")}</div>',
                        unsafe_allow_html=True)
            with st.form("login_form", border=False):
                username = st.text_input(t("login_user"), key="login_username")
                password = st.text_input(t("login_password"), type="password", key="login_password")
                submitted = st.form_submit_button(t("login_button"), width="stretch")
                if submitted:
                    valid_user, valid_password = _login_credentials()
                    if valid_user is None:
                        st.session_state["login_error"] = "unconfigured"
                    elif username == valid_user and password == valid_password:
                        st.session_state["authed"] = True
                        st.session_state.pop("login_password", None)
                        st.session_state.pop("login_error", None)
                        st.rerun()
                    else:
                        st.session_state["login_error"] = "bad"
            if st.session_state.get("login_error") == "unconfigured":
                st.error(t("login_unconfigured"))
            elif st.session_state.get("login_error") == "bad":
                st.error(t("login_error"))
            if st.session_state.get("login_error"):
                st.error(t("login_error"))
    st.markdown(
        f'<div style="text-align:center;margin-top:22px;color:#93a89e;font-size:11.5px">{t("login_footer")}</div>',
        unsafe_allow_html=True,
    )


if not st.session_state.get("authed", False):
    render_login()
    st.stop()

EXPORT_FIELDS = [
    "Entrance_ID", "Building", "Level", "Catchment_Area_A", "Door_Width_B",
    "Delta_z", "Inlet_Open_Ratio", "Rainfall_i", "Runoff_C", "Water_Depth_h",
    "Freeboard", "Risk_Level", "Drainage_Status", "x_m", "y_m",
    "Building_Flow_Percentile", "Building_Flow_max", "Catchment_Source", "Catchment_Area_A_sampled",
    "Rainfall_Scenario", "Rainfall_Duration_h", "Manning_n", "Barrier_Height_m",
    "Protection_Height_Hs", "Exceedance_m", "Qp_m3_s", "Qd_cap_m3_s", "Qd_eff_m3_s",
    "Qnet_m3_s", "Slope_S", "Slope_Source", "Flow_Width_m", "Width_Source",
    "Threshold_Status", "Threshold_Source", "Model_Version",
]
PLOT_FONT = dict(family="DM Sans", color="#40574e", size=12)
PRESET_BY_RAINFALL = {rain: code for code, (_, rain, _) in RAINFALL.items()}
SURFACE_KEYS = {"Paved walkway": "surface_paved", "Concrete drain": "surface_drain",
                "Rough natural path": "surface_rough"}


def risk_display_map():
    return {key: tr(LANG, label) for key, label in RISK_KEY.items()}


def risk_color_by_display():
    return {tr(LANG, label): color for key, label in RISK_KEY.items() for color in [RISK_COLORS[key]]}


@st.cache_data
def cached_entrance_inventory(revisions):
    return load_entrances()


@st.cache_data
def cached_campus_footprints(revision):
    return load_building_layer()


@st.cache_data
def slope_overlay(revision):
    return load_slope_overlay()


def rainfall_control(key, label, default_code):
    st.session_state.setdefault(key, RAINFALL[default_code][1])
    for column, (code, (name, rain, duration)) in zip(st.columns(len(RAINFALL)), RAINFALL.items()):
        duration_label = f" · {duration} h" if duration is not None else ""
        with column:
            st.button(
                code, key=f"{key}_{code}",
                help=f"{tr(LANG, 'rain_names')[code][LANG]} · {rain} mm/h{duration_label}",
                on_click=st.session_state.__setitem__, args=(key, rain),
                width="stretch",
            )
    return st.slider(f"{label} {t('rainfall_mm_h')}", min_value=0, max_value=200, key=key)


def metric(label, value, note):
    st.markdown(
        f'<div class="metric"><div class="metric-label">{label}</div>'
        f'<div class="metric-value">{value}</div><div class="metric-note">{note}</div></div>',
        unsafe_allow_html=True,
    )


def number(value, digits=3):
    return f"{value:.{digits}f}" if pd.notna(value) else t("unavailable")


def chart_style(fig, height):
    fig.update_layout(height=height, margin=dict(l=10, r=12, t=16, b=10),
                      paper_bgcolor="white", plot_bgcolor="white", font=PLOT_FONT)
    fig.update_xaxes(gridcolor="#edf1ee")
    fig.update_yaxes(gridcolor="#edf1ee")
    return fig


def scenario_export(baseline, intervention):
    aligned = baseline.set_index("Entrance_ID").reindex(intervention["Entrance_ID"])
    detail = intervention[EXPORT_FIELDS].copy()
    for column in (
        "Rainfall_Scenario", "Rainfall_i", "Rainfall_Duration_h", "Inlet_Open_Ratio",
        "Runoff_C", "Manning_n", "Barrier_Height_m", "Water_Depth_h", "Freeboard",
        "Risk_Level", "Drainage_Status", "Exceedance_m",
    ):
        detail[f"Baseline_{column}"] = aligned[column].to_numpy()
    detail["Depth_Change_m"] = detail["Water_Depth_h"] - detail["Baseline_Water_Depth_h"]
    detail["Freeboard_Change_m"] = detail["Freeboard"] - detail["Baseline_Freeboard"]
    detail["Exceedance_Change_m"] = detail["Exceedance_m"] - detail["Baseline_Exceedance_m"]
    detail["Screening_Label"] = "DEMO ESTIMATES / NOT AN ENGINEERING FORECAST"
    return detail.sort_values(["Freeboard", "Water_Depth_h"], ascending=[True, False])


def profile_chart(baseline, intervention):
    labels = [t("baseline"), t("intervention")]
    fig = go.Figure()
    fig.add_bar(x=labels, y=[baseline["Water_Depth_h"], intervention["Water_Depth_h"]],
                marker_color=["#9ab8ac", "#367b65"], name=t("profile_depth_name"))
    if pd.notna(intervention["Delta_z"]):
        fig.add_scatter(
            x=labels, y=[baseline["Protection_Height_Hs"], intervention["Protection_Height_Hs"]],
            mode="markers", name=t("profile_protection_name"),
            marker=dict(color="#d18248", symbol="line-ew", size=21,
                        line=dict(color="#d18248", width=3)),
        )
    chart_style(fig, 295)
    fig.update_layout(legend=dict(orientation="h", y=-0.22),
                      yaxis_title=t("profile_y_title"))
    return fig


@st.dialog("Entrance details")
def show_entrance_popup(door):
    st.write(f"**{door['Entrance_ID']}**")
    for label, value in entrance_detail_rows(door, LANG):
        st.write(f"**{label}** · {value}")


@st.fragment
def render_map(intervention, footprints, breaks, building_error, focus):
    st.subheader(t("map_subheader"))
    map_provider = st.radio(
        t("basemap"), ["CARTO (PyDeck)", "OpenStreetMap (Folium)"],
        horizontal=True, help=t("basemap_help"),
    )
    layer_controls = st.columns(3)
    with layer_controls[0]:
        show_buildings = st.checkbox(t("layer_buildings"), value=True)
    with layer_controls[1]:
        show_slope = st.checkbox(t("layer_slope"))
    with layer_controls[2]:
        show_entrances = st.checkbox(t("layer_entrances"), value=True)
    if show_entrances:
        st.caption(t("map_pick_caption"))
    mapped = intervention.loc[
        np.isfinite(intervention["lon"]) & np.isfinite(intervention["lat"])
    ]
    if mapped.empty:
        st.info(t("map_no_coords"))
        return

    if show_buildings and building_error:
        st.warning(t("map_building_error").format(err=building_error))
    slope = None
    if show_slope:
        try:
            slope = slope_overlay(SLOPE.stat().st_mtime_ns)
        except (OSError, ValueError, RasterioIOError) as error:
            st.warning(t("map_slope_error").format(err=error))
    legend = legend_html(breaks if show_buildings else None, slope is not None, show_entrances, LANG)
    if legend:
        st.markdown(legend, unsafe_allow_html=True)
    points = entrance_markers(mapped, LANG)
    buildings = footprints if show_buildings and footprints["features"] else None
    if map_provider == "OpenStreetMap (Folium)":
        st.session_state.pop("map_popup_entrance", None)
        component_html(folium_map(points, buildings, slope, show_entrances=show_entrances,
                                  focus=focus, lang=LANG),
                       height=MAP_HEIGHT, scrolling=False)
        return

    # Keep map interactions within this fragment so the active tab survives.
    state = st.pydeck_chart(
        deck_map(points, buildings, slope, show_entrances=show_entrances, focus=focus, lang=LANG),
        key="campus_points", height=MAP_HEIGHT,
        on_select="rerun" if show_entrances else "ignore", selection_mode="single-object",
    )
    if not show_entrances:
        st.session_state.pop("map_popup_entrance", None)
        return
    picked = state.selection.objects.get(ENTRANCE_LAYER, [])
    door_id = picked[0].get("Entrance_ID") if picked else None
    if door_id is None:
        st.session_state.pop("map_popup_entrance", None)
        return

    current = points.loc[points["Entrance_ID"].eq(door_id)]
    if not current.empty:
        door = current.iloc[0]
        with st.container(border=True):
            st.write(f"**{door_id} · {door['Building']} · {door['Level']}**")
            st.write(t("map_popup_threshold").format(threshold=door["threshold"], width=door["width"]))
            st.caption(f"{door['risk_display']} · {door['status_display']}")
        if door_id != st.session_state.get("map_popup_entrance"):
            st.session_state["map_popup_entrance"] = door_id
            show_entrance_popup(door)


with st.sidebar:
    st.markdown(f'<div class="eyebrow">{t("eyebrow_sidebar")}</div>', unsafe_allow_html=True)
    st.title(t("scenario_controls"))
    st.caption(t("scenario_caption"))
    st.divider()

try:
    doors = cached_entrance_inventory(tuple(path.stat().st_mtime_ns for path in (MASTER, CATCHMENT, SLOPE)))
except (OSError, ValueError, BadZipFile, RasterioIOError) as error:
    st.error(f"Could not load entrance data: {error}")
    st.stop()
if doors.empty:
    st.error("The master workbook has no doors marked as exterior.")
    st.stop()

building_error = None
try:
    footprints, breaks = cached_campus_footprints(BUILDINGS.stat().st_mtime_ns)
except (OSError, ValueError, DataSourceError, DataLayerError, ShapelyError) as error:
    building_error = str(error)
    footprints, breaks = {"type": "FeatureCollection", "features": []}, None
doors = attach_building_flow(doors, footprints)

# 地图聚焦范围:UG4 / UG8 / UG9 三栋楼的外接框(WGS84)
focus = None
hall_names = set(DOOR_BUILDING_NAMES.values())
if footprints["features"]:
    hall_features = [f for f in footprints["features"] if f["properties"]["name"] in hall_names]
    if hall_features:
        rings = []
        for feature in hall_features:
            geometry = feature["geometry"]
            if geometry["type"] == "Polygon":
                rings.append(geometry["coordinates"][0])
            elif geometry["type"] == "MultiPolygon":
                rings.extend(polygon[0] for polygon in geometry["coordinates"])
        if rings:
            lons = [point[0] for ring in rings for point in ring]
            lats = [point[1] for ring in rings for point in ring]
            focus = (min(lons), min(lats), max(lons), max(lats))

with st.sidebar:
    building_options = sorted(doors["Building"].unique())
    buildings = st.multiselect("Buildings", building_options, default=building_options)
    available_floors = sorted(doors.loc[doors["Building"].isin(buildings), "Level"].unique())
    floors = st.multiselect("Floors", available_floors, default=available_floors)
    st.divider()

    st.caption(t("presets_caption"))
    st.markdown(f"**{t('baseline')}**")
    rain0 = rainfall_control("baseline_rainfall_mm_h", t("baseline"), "A")
    drain0 = st.select_slider(t("baseline_drainage"), options=OPEN_RATIOS[::-1], value=1.0,
                              key="baseline_drainage_open",
                              format_func=lambda value: f"{value:.0%}")
    st.markdown(f"**{t('intervention')}**")
    rain1 = rainfall_control("intervention_rainfall_mm_h", t("intervention"), "B")
    drain1 = st.select_slider(t("intervention_drainage"), options=OPEN_RATIOS[::-1], value=.50,
                              key="intervention_drainage_open",
                              format_func=lambda value: f"{value:.0%}")
    barrier_mm = st.slider(t("barrier_mm"), 0, 600, 150, 25, key="barrier_mm")

    st.divider()
    runoff = st.select_slider(t("runoff_c"), options=RUNOFF_COEFFICIENTS, value=.90,
                              key="runoff_c", format_func=lambda value: f"{value:.2f}")
    surface = st.selectbox(t("approach_surface"), list(ROUGHNESS), key="surface",
                           format_func=lambda choice: f"{tr(LANG, SURFACE_KEYS[choice])} · n = {ROUGHNESS[choice]:.3f}")
    st.caption(f"{t('model_caption')} · {MODEL_VERSION}")

selected = doors.loc[doors["Building"].isin(buildings) & doors["Level"].isin(floors)]
if selected.empty:
    st.warning(t("no_selection"))
    st.stop()

baseline = calculate(selected, Scenario(
    PRESET_BY_RAINFALL.get(rain0, "Manual"), drain0, 0.0, runoff, ROUGHNESS[surface], rainfall_mm_h=rain0,
))
intervention = calculate(selected, Scenario(
    PRESET_BY_RAINFALL.get(rain1, "Manual"), drain1, barrier_mm / 1000, runoff, ROUGHNESS[surface],
    rainfall_mm_h=rain1,
))
display = risk_display_map()
baseline["Risk_Display"] = baseline["Risk_Level"].map(display)
intervention["Risk_Display"] = intervention["Risk_Level"].map(display)
valid_ids = intervention["Entrance_ID"].tolist()
if st.session_state.get("entrance_choice") not in valid_ids:
    st.session_state["entrance_choice"] = valid_ids[0]
evaluated = int(intervention["Risk_Level"].ne("Undetermined").sum())
base_high = int(baseline["Risk_Level"].eq("High").sum())
intervention_high = int(intervention["Risk_Level"].eq("High").sum())

st.markdown(f'<div class="eyebrow">OPERATIONS / FLOOD SCENARIO LAB</div>', unsafe_allow_html=True)
st.markdown(
    f'<div class="hero"><div class="eyebrow" style="color:#8fb5a3">{t("hero_kicker")}</div>'
    f'<h1>{t("hero_title")}</h1><p>{t("hero_sub")}</p></div>',
    unsafe_allow_html=True,
)
st.markdown(f'<span class="badge">{t("demo_badge")}</span>'
            f'<span style="margin-left:8px" class="badge" >{t("screening_tag")}</span>'
            , unsafe_allow_html=True)
import datetime as _dt
st.markdown(
    f'<div class="pill-row">'
    f'<span class="pill"><span class="dot" style="background:#7aa8a0"></span><b>{t("baseline")}</b>'
    f'<span class="sep">·</span>{rain0} mm/h <span class="sep">·</span>'
    f'{t("chip_drain")} {drain0:.0%}</span>'
    f'<span class="pill" style="border-style:dashed"><span class="dot" style="background:#d59638"></span><b>{t("intervention")}</b>'
    f'<span class="sep">·</span>{rain1} mm/h <span class="sep">·</span>'
    f'{t("chip_drain")} {drain1:.0%} <span class="sep">·</span>'
    f'{t("chip_barrier")} {barrier_mm/10:.0f} cm</span>'
    f'<span class="pill"><span class="muted">{t("data_updated")}</span> '
    f'{_dt.datetime.fromtimestamp(MASTER.stat().st_mtime):%Y-%m-%d} · 53 {t("pill_doors")}</span>'
    f'</div>',
    unsafe_allow_html=True,
)
st.write("")

cards = st.columns(4)
with cards[0]:
    metric(t("kpi_entrances"), len(selected),
           t("kpi_classified").format(n=evaluated, m=len(selected) - evaluated))
with cards[1]:
    metric(t("kpi_base_high"), base_high if evaluated else "—",
           t("kpi_inlet").format(rain=rain0, drain=drain0))
with cards[2]:
    metric(t("kpi_inter_high"), intervention_high if evaluated else "—",
           t("kpi_inlet").format(rain=rain1, drain=drain1))
with cards[3]:
    metric(t("kpi_change"), f"{intervention_high - base_high:+d}" if evaluated else "—",
           t("kpi_change_note"))

overview_tab, map_tab, bim_tab, assets_tab, model_tab = st.tabs(
    [t("tab_overview"), t("tab_map"), t("tab_bim"), t("tab_assets"), t("tab_model")]
)

with overview_tab:
    left, right = st.columns([1.35, 1])
    with left:
        st.subheader(t("depth_screening"))
        st.caption(t("depth_caption"))
        ranked = intervention.sort_values("Water_Depth_h")
        color_map = risk_color_by_display()
        fig = px.bar(
            ranked, x="Water_Depth_h", y="Entrance_ID", color="Risk_Display", orientation="h",
            color_discrete_map=color_map,
            category_orders={"Entrance_ID": ranked["Entrance_ID"].tolist(),
                             "Risk_Display": list(color_map)},
            hover_data={"Building": True, "Freeboard": ":.3f", "Catchment_Area_A": ":.2f"},
            labels={"Water_Depth_h": t("depth_axis"), "Entrance_ID": "", "Risk_Display": t("risk_axis"),
                    "Catchment_Area_A": t("catchment_axis"), "Freeboard": t("freeboard_axis")},
        )
        fig.update_traces(marker_line_width=0, width=.62)
        # 防护高度 Hs 标记:每条横条上方一根短横线,水深接近它 = 危险
        fig.add_scatter(
            x=ranked["Protection_Height_Hs"], y=ranked["Entrance_ID"], mode="markers",
            name=t("profile_protection_name"),
            marker=dict(symbol="line-ew", size=13, color="#d18248",
                        line=dict(color="#d18248", width=2.5)),
            hovertemplate=(t("profile_protection_name") + ": %{x:.3f} m<extra></extra>"),
        )
        chart_style(fig, max(370, min(820, 18 * len(ranked))))
        fig.update_layout(
            legend=dict(orientation="h", y=1.06, font=dict(size=11)),
            bargap=.28,
        )
        fig.update_xaxes(showgrid=True, gridcolor="#edf1ee", zeroline=False)
        st.plotly_chart(fig, use_container_width=True)
    with right:
        st.subheader(t("base_vs_inter"))
        st.caption(t("base_vs_inter_caption"))
        comparison = pd.DataFrame({
            "Entrance": intervention["Entrance_ID"],
            "Baseline depth": baseline["Water_Depth_h"],
            "Intervention depth": intervention["Water_Depth_h"],
            "Risk_Display": intervention["Risk_Display"],
        })
        fig = px.scatter(
            comparison, x="Baseline depth", y="Intervention depth", hover_name="Entrance",
            color="Risk_Display", color_discrete_map=color_map,
            labels={"Baseline depth": t("baseline_depth"), "Intervention depth": t("intervention_depth")},
        )
        limit = max(.001, comparison[["Baseline depth", "Intervention depth"]].max().max()) * 1.06
        fig.add_shape(type="line", x0=0, y0=0, x1=limit, y1=limit, line=dict(color="#a8b8ae", dash="dash"))
        fig.update_xaxes(range=[0, limit])
        fig.update_yaxes(range=[0, limit], scaleanchor="x", scaleratio=1)
        chart_style(fig, 360)
        fig.update_layout(legend=dict(orientation="h", y=-.18))
        st.plotly_chart(fig, use_container_width=True)
        st.subheader(t("lowest_freeboard"))
        priority = intervention.dropna(subset=["Freeboard"]).nsmallest(5, "Freeboard")
        if priority.empty:
            st.caption(t("freeboard_needed"))
        else:
            freeboard_label = t("freeboard_axis")
            exceedance_label = t("exceedance_axis")
            risk_label = t("risk_axis")
            styled = priority[["Entrance_ID", "Risk_Display", "Freeboard", "Exceedance_m"]].rename(columns={
                "Risk_Display": risk_label,
                "Freeboard": freeboard_label,
                "Exceedance_m": exceedance_label,
            })

            def freeboard_color(value):
                # 0 m → 红, 0.5 m → 绿(无需 matplotlib 的线性渐变)
                ratio = min(max((value if pd.notna(value) else 0.0) / .5, 0.0), 1.0)
                red, green, blue = int(217 - 150 * ratio), int(83 + 77 * ratio), int(79 - 8 * ratio)
                return f"background-color: rgb({red},{green},{blue}); color: #fff"

            styler = (styled.style
                      .format({freeboard_label: "{:.3f}", exceedance_label: "{:.3f}"})
                      .map(freeboard_color, subset=[freeboard_label])
                      .set_properties(**{"font-family": "DM Sans"})
                      .set_table_styles([{
                          "selector": "th",
                          "props": [("font-family", "DM Mono"), ("font-size", "11px"),
                                    ("color", "#6b8178"), ("font-weight", "500")],
                      }]))
            st.dataframe(styler, use_container_width=True, hide_index=True)

with map_tab:
    render_map(intervention, footprints, breaks, building_error, focus)

with bim_tab:
    st.subheader(t("bim_subheader"))
    st.caption(t("bim_caption"))
    st.caption(t("bim_note"))
    model_pick = st.radio(
        t("bim_model_pick"), [t("bim_ug4"), t("bim_ug89")], horizontal=True,
    )
    prefix = "ug4" if model_pick == t("bim_ug4") else "ug89"
    model_buildings = ["UG4"] if prefix == "ug4" else ["UG8", "UG9"]
    left, right = st.columns([1, 1.15])
    with left:
        st.markdown(f'<div class="section-title">{t("bim_3d_title")}</div>', unsafe_allow_html=True)
        fig, matched = wireframe_3d(prefix, intervention, LANG)
        st.plotly_chart(fig, use_container_width=True)
        st.caption(f"{matched} " + t("bim_doors"))
    with right:
        st.markdown(f'<div class="section-title">{t("bim_table_title")}</div>', unsafe_allow_html=True)
        table = bim_attribute_table(intervention, LANG, buildings=model_buildings)
        st.dataframe(table, width="stretch", hide_index=True)

with assets_tab:
    left, right = st.columns([.85, 1.35])
    with left:
        st.subheader(t("assets_left"))
        choice = st.selectbox(t("assets_entrance"), valid_ids, key="entrance_choice")
        before = baseline.loc[baseline["Entrance_ID"].eq(choice)].iloc[0]
        after = intervention.loc[intervention["Entrance_ID"].eq(choice)].iloc[0]
        st.plotly_chart(profile_chart(before, after), use_container_width=True)
        st.caption(t("assets_threshold_caption").format(dz=number(after["Delta_z"]), status=after["Threshold_Status"]))
        st.caption(t("assets_catchment_caption").format(a=after["Catchment_Area_A"], src=after["Catchment_Source"]))
        st.caption(t("assets_freeboard_caption").format(before=number(before["Freeboard"]), after=number(after["Freeboard"])))
        if pd.notna(after.get("location_note")):
            st.text(str(after["location_note"]))
    with right:
        st.subheader(t("assets_register"))
        st.caption(t("assets_caption"))
        detail = scenario_export(baseline, intervention)
        column_config = {
            "Catchment_Area_A": st.column_config.NumberColumn(t("catchment_axis"), format="%.2f"),
            "Catchment_Area_A_sampled": st.column_config.NumberColumn("Sampled catchment (m²)", format="%.2f"),
            "Slope_S": st.column_config.NumberColumn("Slope (m/m)", format="%.4f"),
            "Building_Flow_Percentile": st.column_config.NumberColumn("Building Flow_max percentile", format="%.1f"),
            "Drainage_Status": st.column_config.TextColumn("Drainage status"),
            "Threshold_Status": st.column_config.TextColumn("Threshold data"),
            "Door_Width_B": st.column_config.NumberColumn("Door_Width_B (m)", format="%.3f"),
            "Delta_z": st.column_config.NumberColumn("Delta_z (m)", format="%.3f"),
            "Rainfall_i": st.column_config.NumberColumn("Rainfall_i (mm/h)"),
            "Water_Depth_h": st.column_config.NumberColumn("Water_Depth_h (m)", format="%.3f"),
            "Freeboard": st.column_config.NumberColumn(t("freeboard_axis"), format="%.3f"),
        }
        priority_fields = [
            "Entrance_ID", "Building", "Level", "Catchment_Area_A", "Slope_S",
            "Building_Flow_Percentile", "Drainage_Status", "Threshold_Status", "Risk_Level",
        ]
        st.dataframe(detail, width="stretch", hide_index=True, height=485, column_config=column_config,
                     column_order=priority_fields + [field for field in detail if field not in priority_fields])
        st.download_button(t("export_csv"),
                           detail.to_csv(index=False).encode("utf-8-sig"),
                           "campus_flood_scenarios.csv", "text/csv")

with model_tab:
    st.subheader(t("tab_model"))
    coverage = st.columns(3)
    with coverage[0]:
        st.metric(t("model_located"), f"{doors[['x_m', 'y_m']].notna().all(axis=1).sum()}/{len(doors)}")
    with coverage[1]:
        fallbacks = int(doors["Catchment_Source"].eq(CATCHMENT_FALLBACK_SOURCE).sum())
        st.metric(t("model_catchment_ok"), f"{len(doors) - fallbacks}/{len(doors)}",
                  help=t("model_catchment_help").format(n=fallbacks))
    with coverage[2]:
        st.metric(t("model_thresholds"), f"{doors['Delta_z'].notna().sum()}/{len(doors)}")

    st.markdown(tr(LANG, "model_sources"))
    st.markdown(tr(LANG, "model_refs"))
    st.markdown(tr(LANG, "model_formulas"))
    st.markdown(tr(LANG, "model_limits"))
    assumed_thresholds = doors.loc[
        doors["Threshold_Status"].eq("Assumed (member master)"),
        ["Entrance_ID", "Building", "Level", "Threshold_Status"],
    ].sort_values(["Building", "Level", "Entrance_ID"])
    with st.expander(t("assumed_expander").format(n=len(assumed_thresholds))):
        st.dataframe(assumed_thresholds, width="stretch", hide_index=True, height=340)
