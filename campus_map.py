"""Campus map with the same data and risk colors in both renderers."""

from html import escape

import folium
import pandas as pd
import pydeck as pdk
from pydeck.types import String

from flood_data import BUILDING_FLOW_COLORS, SLOPE_BREAKS, SLOPE_COLORS
from flood_model import RISK_COLORS
from site_manager import CATCHMENT_BREAKS, CATCHMENT_COLORS
from translations import tr

ENTRANCE_LAYER = "entrances"
MAP_HEIGHT = 540

FLOW_LABEL_KEYS = ["flow_lowest", "flow_lower", "flow_moderate", "flow_higher", "flow_highest"]


def _meters(value, lang):
    return f"{value:.3f} m" if pd.notna(value) else tr(lang, "unavailable")


def entrance_markers(entrances, lang="en"):
    points = entrances[[
        "Entrance_ID", "Building", "Level", "Risk_Level", "Drainage_Status", "Threshold_Status", "lat", "lon",
    ]].copy()
    points["threshold"] = entrances["Delta_z"].map(lambda value: _meters(value, lang))
    points["width"] = entrances["Door_Width_B"].map(lambda value: _meters(value, lang))
    points["catchment"] = entrances["Catchment_Area_A"].map(lambda value: f"{value:,.2f} m²")
    points["catchment"] += " · " + entrances["Catchment_Source"]
    points["slope"] = entrances["Slope_S"].map(lambda value: f"{value:.1%}") + " · " + entrances["Slope_Source"]
    points["flow"] = entrances["Building_Flow_Percentile"].map(
        lambda value: f"P{value:.1f} {tr(lang, 'campus_wide')}" if pd.notna(value) else tr(lang, "unavailable")
    )
    points["risk_display"] = points["Risk_Level"].map({
        "Low": tr(lang, "risk_low"), "Medium": tr(lang, "risk_medium"),
        "High": tr(lang, "risk_high"), "Undetermined": tr(lang, "risk_undetermined"),
    })
    points["status_display"] = points["Threshold_Status"].map({
        "Field measured": tr(lang, "thr_measured"),
        "Assumed (member master)": tr(lang, "thr_assumed"),
        "Pending measurement": tr(lang, "thr_pending"),
    })
    points["risk_color"] = points["Risk_Level"].map(RISK_COLORS)
    points["color"] = points["risk_color"].map(
        lambda color: [int(color[offset:offset + 2], 16) for offset in (1, 3, 5)] + [245]
    )
    return points


def entrance_detail_rows(door, lang="en"):
    return [
        (tr(lang, "detail_building"), door["Building"]),
        (tr(lang, "detail_floor"), door["Level"]),
        (tr(lang, "detail_threshold"), door["threshold"]),
        (tr(lang, "detail_width"), door["width"]),
        (tr(lang, "detail_thr_status"), door.get("status_display", door["Threshold_Status"])),
        (tr(lang, "detail_catchment"), door["catchment"]),
        (tr(lang, "detail_slope"), door["slope"]),
        (tr(lang, "detail_flow"), door["flow"]),
        (tr(lang, "detail_drainage"), door["Drainage_Status"]),
        (tr(lang, "detail_risk"), door.get("risk_display", door["Risk_Level"])),
    ]


def _zoom_for_bounds(bounds, width_px=700, height_px=MAP_HEIGHT, pad=0.55):
    """Web Mercator zoom so the bbox fills ~pad of the viewport (留出四周余量)."""
    import math
    from pyproj import Transformer
    west, south, east, north = bounds
    to_mercator = Transformer.from_crs(4326, 3857, always_xy=True)
    x0, y1 = to_mercator.transform(west, north)
    x1, y0 = to_mercator.transform(east, south)
    width_m = max(x1 - x0, 1e-6)
    height_m = max(y1 - y0, 1e-6)
    meters_per_pixel = max(width_m / (width_px * pad), height_m / (height_px * pad))
    zoom = math.log2(40_075_016.686 / (256 * meters_per_pixel))
    return max(10.0, min(18.5, zoom))


def deck_map(points, buildings=None, slope=None, catchment=None, *, show_entrances=True, focus=None, lang="en"):
    layers = []
    if slope is not None:
        layers.append(pdk.Layer(
            "BitmapLayer", id="slope", image=String(slope["image"]), bounds=slope["bounds"], opacity=.72,
        ))
    if catchment is not None:
        layers.append(pdk.Layer(
            "BitmapLayer", id="catchment", image=String(catchment["image"]), bounds=catchment["bounds"], opacity=.80,
        ))
    if buildings is not None:
        layers.append(pdk.Layer(
            "GeoJsonLayer", id="buildings", data=buildings, pickable=False,
            stroked=True, filled=True, get_fill_color="properties.fill_rgba",
            get_line_color=[55, 68, 61, 200], line_width_min_pixels=0.65,
        ))
    if show_entrances:
        layers.append(pdk.Layer(
            "ScatterplotLayer", id=ENTRANCE_LAYER, data=points.to_dict("records"),
            get_position="[lon, lat]", get_fill_color="color", get_line_color=[255, 255, 255],
            get_radius=3, radius_min_pixels=6, stroked=True, line_width_min_pixels=1.2,
            pickable=True, auto_highlight=True,
        ))
    if focus is not None:
        lon0 = (focus[0] + focus[2]) / 2
        lat0 = (focus[1] + focus[3]) / 2
        zoom = _zoom_for_bounds(focus)
    else:
        lon0, lat0 = float(points["lon"].median()), float(points["lat"].median())
        zoom = 15.4
    return pdk.Deck(
        layers=layers, map_provider="carto", map_style="light",
        initial_view_state=pdk.ViewState(latitude=lat0, longitude=lon0, zoom=zoom, pitch=0),
        tooltip={
            "text": tr(lang, "tooltip_text").format(
                id="{Entrance_ID}", building="{Building}", level="{Level}",
                threshold="{threshold}", width="{width}",
                risk="{risk_display}", status="{status_display}",
            ),
            "style": {"backgroundColor": "#17312a", "color": "white"},
        },
    )


def folium_map(points, buildings=None, slope=None, catchment=None, *, show_entrances=True, focus=None, lang="en"):
    if focus is not None:
        location = [(focus[1] + focus[3]) / 2, (focus[0] + focus[2]) / 2]
    else:
        location = [float(points["lat"].median()), float(points["lon"].median())]
    campus = folium.Map(
        location=location, zoom_start=16, tiles="OpenStreetMap", control_scale=True,
    )
    if focus is not None:
        campus.fit_bounds([[focus[1], focus[0]], [focus[3], focus[2]]])
    if slope is not None:
        left, bottom, right, top = slope["bounds"]
        folium.raster_layers.ImageOverlay(
            image=slope["image"], bounds=[[bottom, left], [top, right]], opacity=.72,
        ).add_to(campus)
    if catchment is not None:
        left, bottom, right, top = catchment["bounds"]
        folium.raster_layers.ImageOverlay(
            image=catchment["image"], bounds=[[bottom, left], [top, right]], opacity=.80,
        ).add_to(campus)
    if buildings is not None and buildings["features"]:
        folium.GeoJson(
            buildings, name="Building Flow_max",
            style_function=lambda feature: {
                "fillColor": feature["properties"]["fill"], "fillOpacity": .68,
                "color": "#394b43", "weight": .7,
            },
            tooltip=folium.GeoJsonTooltip(fields=["flow", "band"], aliases=["Flow_max", "Flow class"]),
        ).add_to(campus)

    if show_entrances:
        for door in points.to_dict("records"):
            title = escape(str(door["Entrance_ID"]))
            lines = "".join(
                f"<br>{label}: {escape(str(value))}" for label, value in entrance_detail_rows(door, lang)
            )
            folium.CircleMarker(
                location=[door["lat"], door["lon"]], radius=6, color="white", weight=1.3,
                fill_color=door["risk_color"], fill=True, fill_opacity=.96, tooltip=title,
                popup=folium.Popup(f"<strong>{title}</strong>{lines}", max_width=340),
            ).add_to(campus)
    return campus.get_root().render()


def legend_html(flow_breaks, show_slope=False, show_catchment=False, show_entrances=True, lang="en"):
    def swatch(label, color):
        return (f'<span class="map-key"><span class="map-swatch" style="background:{color}">'
                f'</span>{escape(label)}</span>')

    legends = []
    if show_entrances:
        risk_labels = {
            "Low": tr(lang, "risk_low"), "Medium": tr(lang, "risk_medium"),
            "High": tr(lang, "risk_high"), "Undetermined": tr(lang, "risk_undetermined"),
        }
        entrance_items = "".join(swatch(risk_labels[risk], color) for risk, color in RISK_COLORS.items())
        legends.append(f'<div><b>{tr(lang, "legend_entrance_risk")}</b><br>{entrance_items}</div>')
    if flow_breaks is not None:
        intervals = zip(FLOW_LABEL_KEYS, BUILDING_FLOW_COLORS, flow_breaks[:-1], flow_breaks[1:])
        building_items = "".join(
            swatch(f"{tr(lang, key)} ({lower:.2f}–{upper:.2f})", color)
            for key, (label, color), lower, upper in intervals
        )
        legends.append(f'<div><b>{tr(lang, "legend_building_flow")}</b><br>{building_items}</div>')
    if show_catchment:
        starts = (50, *CATCHMENT_BREAKS[:-1])
        bands = [f"{int(low):,}–<{int(high):,}" for low, high in zip(starts, CATCHMENT_BREAKS)] + [f"≥{int(CATCHMENT_BREAKS[-1]):,} m²"]
        catch_items = "".join(swatch(band, color) for band, color in zip(bands, CATCHMENT_COLORS))
        legends.append(f'<div><b>{tr(lang, "legend_catchment")}</b><br>{catch_items}</div>')
    if show_slope:
        starts = (0, *SLOPE_BREAKS[:-1])
        bands = [f"{low}–<{high}%" for low, high in zip(starts, SLOPE_BREAKS)] + [f"≥{SLOPE_BREAKS[-1]}%"]
        slope_items = "".join(swatch(band, color) for band, color in zip(bands, SLOPE_COLORS))
        legends.append(f'<div><b>{tr(lang, "legend_slope")}</b><br>{slope_items}</div>')
    return '<div class="map-legend">' + "".join(legends) + "</div>" if legends else ""
