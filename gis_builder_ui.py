"""Streamlit UI tab for running the local generic GIS hydrology preprocessing engine."""

from io import BytesIO
from pathlib import Path
from typing import Dict, List, Optional

import openpyxl
import pandas as pd
import pyogrio
import streamlit as st

from site_manager import (
    SiteDescriptor,
    build_site_from_config_file,
    build_site_from_uploads,
    default_sites_output_root,
    discover_config_files,
    local_gis_engine_available,
)
from translations import tr


def _save_uploaded_files(files, dest_dir: Path) -> List[Path]:
    dest_dir.mkdir(parents=True, exist_ok=True)
    saved: List[Path] = []
    for item in files:
        target = dest_dir / Path(item.name).name
        target.write_bytes(item.getbuffer())
        saved.append(target)
    return saved


def _save_single_upload(item, dest_dir: Path) -> Path:
    dest_dir.mkdir(parents=True, exist_ok=True)
    target = dest_dir / Path(item.name).name
    target.write_bytes(item.getbuffer())
    return target


def _pick_col(options: List[str], candidates: List[str], allow_none: bool = True) -> Optional[str]:
    lower_map = {c.lower(): c for c in options}
    for cand in candidates:
        if cand.lower() in lower_map:
            return lower_map[cand.lower()]
    if allow_none:
        return None
    return options[0] if options else None


def _read_uploaded_csv_cols(uploaded_file) -> List[str]:
    try:
        df = pd.read_csv(BytesIO(uploaded_file.getvalue()), nrows=5, encoding="utf-8-sig")
        return [str(c).split("\n", 1)[0].strip() for c in df.columns]
    except Exception:
        return []


def _read_uploaded_vector_meta(uploaded_file) -> Dict[str, List[str]]:
    suffix = Path(uploaded_file.name).suffix.lower()
    if suffix != ".gpkg":
        return {"layers": [], "columns": []}
    try:
        raw_bytes = uploaded_file.getvalue()
        layers = [row[0] for row in pyogrio.list_layers(raw_bytes)]
        return {"layers": layers, "columns": []}
    except Exception:
        return {"layers": [], "columns": []}


def _read_excel_sheets(uploaded_file) -> List[str]:
    if not uploaded_file.name.lower().endswith((".xlsx", ".xlsm", ".xls")):
        return []
    try:
        wb = openpyxl.load_workbook(BytesIO(uploaded_file.getvalue()), read_only=True)
        sheets = list(wb.sheetnames)
        wb.close()
        return sheets
    except Exception:
        return []


def _show_run_result(result: dict, lang: str) -> None:
    manifest = result["manifest"]
    logs = result.get("logs", [])
    st.success(
        tr(lang, "builder_success").format(
            site_id=manifest["site_id"],
            doors=manifest["door_count"],
            buildings=manifest["building_count"],
            crs=manifest["projected_crs"],
        )
    )
    cols = st.columns(4)
    cols[0].metric(tr(lang, "builder_metric_doors"), manifest["door_count"])
    cols[1].metric(tr(lang, "builder_metric_buildings"), manifest["building_count"])
    res_pair = manifest.get("dtm_resolution_m", ["?", "?"])
    cols[2].metric(tr(lang, "builder_metric_res"), f"{res_pair[0]}×{res_pair[1]} m")
    val = manifest.get("validation_summary") or {}
    area_r = (val.get("catchment_area_m2_vs_A_max") or {}).get("pearson_r")
    cols[3].metric(tr(lang, "builder_metric_mode"), f"r={area_r:.4f}" if area_r is not None else manifest["pipeline_mode"])

    if logs:
        with st.expander(tr(lang, "builder_logs_title"), expanded=False):
            st.code("\n".join(logs), language="text")


def render_gis_builder_tab(lang: str, active_site: SiteDescriptor) -> None:
    """Render the GIS Site Builder tab (local execution only; read-only notice on cloud)."""
    st.subheader(tr(lang, "tab_builder"))
    st.caption(tr(lang, "builder_subtitle"))

    available, reason = local_gis_engine_available()
    if not available:
        if reason == "cloud":
            st.info(tr(lang, "builder_cloud_notice"))
        else:
            st.warning(tr(lang, "builder_unavailable_notice").format(reason=reason))
        return

    default_out_root = default_sites_output_root()
    mode_labels = [tr(lang, "builder_mode_config"), tr(lang, "builder_mode_upload")]
    picked_mode = st.radio(tr(lang, "builder_mode_label"), mode_labels, horizontal=True, key="builder_submode")

    if picked_mode == mode_labels[0]:
        configs = discover_config_files()
        if not configs:
            st.info(tr(lang, "builder_no_configs"))
            return

        cfg_options = {p.name: p for p in configs}
        c1, c2 = st.columns([1.4, 1])
        with c1:
            cfg_name = st.selectbox(tr(lang, "builder_select_cfg"), list(cfg_options.keys()), key="builder_cfg_name")
            run_mode = st.radio(
                tr(lang, "builder_exec_mode"),
                ["full", "reuse"],
                horizontal=True,
                key="builder_exec_mode",
                help=tr(lang, "builder_exec_mode_help"),
            )
            site_id_override = st.text_input(
                tr(lang, "builder_site_id_override"),
                value="",
                placeholder="e.g. hkust_test_run",
                key="builder_cfg_site_override",
            )
        with c2:
            breach_method = st.selectbox(
                tr(lang, "builder_breach_method"),
                ["full", "least_cost"],
                index=0,
                key="builder_cfg_breach",
            )
            burn_height = st.number_input(
                tr(lang, "builder_burn_height"),
                min_value=1.0,
                max_value=100.0,
                value=20.0,
                step=1.0,
                key="builder_cfg_burn",
            )
            buffer_radius = st.number_input(
                tr(lang, "builder_buffer_radius"),
                min_value=0.5,
                max_value=10.0,
                value=2.0,
                step=0.5,
                key="builder_cfg_radius",
            )

        out_root_str = st.text_input(
            tr(lang, "builder_output_root"),
            value=str(default_out_root),
            key="builder_cfg_out_root",
        )

        if st.button(tr(lang, "builder_run_btn"), type="primary", key="builder_run_cfg_btn"):
            with st.status(tr(lang, "builder_running"), expanded=True) as status:
                try:
                    res = build_site_from_config_file(
                        config_path=cfg_options[cfg_name],
                        mode=run_mode,
                        site_id_override=site_id_override or None,
                        output_root=Path(out_root_str),
                        breach_method=breach_method,
                        burn_height_m=burn_height,
                        buffer_radius_m=buffer_radius,
                    )
                    status.update(label=tr(lang, "builder_done"), state="complete", expanded=False)
                except Exception as exc:
                    status.update(label=tr(lang, "builder_failed"), state="error", expanded=True)
                    st.error(f"{type(exc).__name__}: {exc}")
                    return

            st.cache_data.clear()
            st.session_state["selected_site_id"] = res["manifest"]["site_id"]
            st.session_state["builder_last_result"] = res
            st.rerun()

    else:
        st.markdown(f"**{tr(lang, 'builder_upload_meta')}**")
        m1, m2, m3 = st.columns([1, 1.4, 1.4])
        new_site_id = m1.text_input(tr(lang, "builder_new_site_id"), value="new_campus_site", key="builder_up_id")
        new_site_name = m2.text_input(tr(lang, "builder_new_site_name"), value="New Study Area", key="builder_up_name")
        out_root_str = m3.text_input(tr(lang, "builder_output_root"), value=str(default_out_root), key="builder_up_out_root")
        new_desc = st.text_input(tr(lang, "builder_new_desc"), value="", key="builder_up_desc")

        u1, u2, u3 = st.columns(3)
        with u1:
            dtm_files = st.file_uploader(
                tr(lang, "builder_up_dtm"),
                type=["tif", "tiff"],
                accept_multiple_files=True,
                key="builder_up_dtm_files",
            )
            dtm_fallback_crs = st.text_input(
                tr(lang, "builder_fallback_crs"),
                value="",
                placeholder="Auto (e.g. EPSG:2326 / EPSG:4326)",
                key="builder_up_dtm_crs",
            )
            dtm_target_crs = st.text_input(
                tr(lang, "builder_target_crs"),
                value="",
                placeholder="Auto metric UTM",
                key="builder_up_target_crs",
            )

        with u2:
            bld_file = st.file_uploader(
                tr(lang, "builder_up_bld"),
                type=["gpkg", "geojson", "json"],
                accept_multiple_files=False,
                key="builder_up_bld_file",
            )
            bld_meta = _read_uploaded_vector_meta(bld_file) if bld_file else {"layers": []}
            bld_layer = None
            if bld_meta["layers"]:
                bld_layer = st.selectbox(tr(lang, "builder_layer"), bld_meta["layers"], key="builder_up_bld_layer")
            bld_name_fields_str = st.text_input(
                tr(lang, "builder_bld_name_fields"),
                value="name:en, name, building_id",
                key="builder_up_bld_names",
            )

        with u3:
            ent_file = st.file_uploader(
                tr(lang, "builder_up_ent"),
                type=["csv", "gpkg", "geojson", "json"],
                accept_multiple_files=False,
                key="builder_up_ent_file",
            )
            ent_layer = None
            ent_cols: List[str] = []
            is_csv = bool(ent_file and ent_file.name.lower().endswith(".csv"))
            if ent_file and ent_file.name.lower().endswith(".gpkg"):
                ent_meta = _read_uploaded_vector_meta(ent_file)
                if ent_meta["layers"]:
                    ent_layer = st.selectbox(tr(lang, "builder_layer"), ent_meta["layers"], key="builder_up_ent_layer")
            elif is_csv:
                ent_cols = _read_uploaded_csv_cols(ent_file)

            ent_src_crs = st.text_input(
                tr(lang, "builder_ent_crs"),
                value="EPSG:4326" if is_csv else "",
                placeholder="e.g. EPSG:4326 or EPSG:2326",
                key="builder_up_ent_crs",
            )

        # Interactive CSV / vector attribute mapping
        x_col = y_col = None
        id_col = "door_id"
        ent_col_map: Dict[str, str] = {}
        ent_unit_scales: Dict[str, float] = {}
        if is_csv and ent_cols:
            with st.expander(tr(lang, "builder_mapping_title"), expanded=True):
                mc1, mc2, mc3, mc4 = st.columns(4)
                id_col = mc1.selectbox(
                    "door_id *", ent_cols,
                    index=ent_cols.index(_pick_col(ent_cols, ["door_id", "Master_Door_ID", "Door_ID", "id"], False)),
                    key="map_id_col",
                )
                x_col = mc2.selectbox(
                    "X / lon *", ent_cols,
                    index=ent_cols.index(_pick_col(ent_cols, ["lon", "x", "x_m", "X_HK1980", "easting"], False)),
                    key="map_x_col",
                )
                y_col = mc3.selectbox(
                    "Y / lat *", ent_cols,
                    index=ent_cols.index(_pick_col(ent_cols, ["lat", "y", "y_m", "Y_HK1980", "northing"], False)),
                    key="map_y_col",
                )
                unit_choice = mc4.radio(tr(lang, "builder_dim_unit"), ["m", "mm"], horizontal=True, key="map_dim_unit")
                scale = 0.001 if unit_choice == "mm" else 1.0

                none_opt = "(none)"
                opts_none = [none_opt] + ent_cols
                mc5, mc6, mc7, mc8 = st.columns(4)
                bld_c = mc5.selectbox("building_id", opts_none,
                                      index=opts_none.index(_pick_col(ent_cols, ["building", "building_id", "Building"]) or none_opt),
                                      key="map_bld_col")
                lvl_c = mc6.selectbox("level", opts_none,
                                      index=opts_none.index(_pick_col(ent_cols, ["level", "Level", "floor"]) or none_opt),
                                      key="map_lvl_col")
                wid_c = mc7.selectbox("width_b_m", opts_none,
                                      index=opts_none.index(_pick_col(ent_cols, ["width_b_m", "width_m", "Width_B_m", "width"]) or none_opt),
                                      key="map_wid_col")
                dz_c = mc8.selectbox("threshold_dz_m (Δz)", opts_none,
                                     index=opts_none.index(_pick_col(ent_cols, ["threshold_dz_m", "dz_m", "Δz_m", "Delta_z", "sill_m"]) or none_opt),
                                     key="map_dz_col")

                ent_col_map[id_col] = "door_id"
                if bld_c != none_opt:
                    ent_col_map[bld_c] = "building_id"
                if lvl_c != none_opt:
                    ent_col_map[lvl_c] = "level"
                if wid_c != none_opt:
                    ent_col_map[wid_c] = "width_b_m"
                    ent_unit_scales["width_b_m"] = scale
                if dz_c != none_opt:
                    ent_col_map[dz_c] = "threshold_dz_m"
                    ent_unit_scales["threshold_dz_m"] = scale

        bim_file = st.file_uploader(
            tr(lang, "builder_up_bim"),
            type=["xlsx", "xlsm", "csv"],
            accept_multiple_files=False,
            key="builder_up_bim_file",
        )
        bim_sheet = None
        bim_header_row = 0
        if bim_file:
            sheets = _read_excel_sheets(bim_file)
            b1, b2 = st.columns(2)
            if sheets:
                bim_sheet = b1.selectbox(tr(lang, "builder_bim_sheet"), sheets, key="builder_up_bim_sheet")
            bim_header_row = int(b2.number_input(tr(lang, "builder_bim_header_row"), min_value=0, max_value=10, value=0, key="builder_up_bim_hdr"))

        with st.expander(tr(lang, "builder_hydro_params"), expanded=False):
            h1, h2, h3, h4, h5 = st.columns(5)
            burn_h = h1.number_input(tr(lang, "builder_burn_height"), 1.0, 100.0, 20.0, 1.0, key="up_burn_h")
            breach_m = h2.selectbox(tr(lang, "builder_breach_method"), ["full", "least_cost"], key="up_breach")
            flow_alg = h3.selectbox(tr(lang, "builder_flow_alg"), ["fd8", "d8"], key="up_flow_alg")
            buf_r = h4.number_input(tr(lang, "builder_buffer_radius"), 0.5, 10.0, 2.0, 0.5, key="up_buf_r")
            min_s = h5.number_input(tr(lang, "builder_min_slope"), 0.001, 0.05, 0.005, 0.001, format="%.3f", key="up_min_s")

        ready = bool(new_site_id.strip() and dtm_files and bld_file and ent_file)
        if st.button(tr(lang, "builder_build_btn"), type="primary", disabled=not ready, key="builder_build_upload_btn"):
            clean_id = "".join(ch if (ch.isalnum() or ch in ("-", "_")) else "_" for ch in new_site_id.strip()).strip("_")
            out_root = Path(out_root_str)
            upload_dir = out_root / "_uploads" / (clean_id or "upload_site")
            with st.status(tr(lang, "builder_running"), expanded=True) as status:
                try:
                    saved_dtms = _save_uploaded_files(dtm_files, upload_dir / "dtm")
                    saved_bld = _save_single_upload(bld_file, upload_dir / "buildings")
                    saved_ent = _save_single_upload(ent_file, upload_dir / "entrances")
                    saved_bim = _save_single_upload(bim_file, upload_dir / "bim") if bim_file else None
                    name_fields = [s.strip() for s in bld_name_fields_str.split(",") if s.strip()]

                    res = build_site_from_uploads(
                        site_id=clean_id,
                        site_name=new_site_name,
                        description=new_desc,
                        dtm_paths=saved_dtms,
                        buildings_path=saved_bld,
                        entrances_path=saved_ent,
                        output_root=out_root,
                        dtm_fallback_crs=dtm_fallback_crs or None,
                        dtm_target_crs=dtm_target_crs or None,
                        buildings_layer=bld_layer,
                        building_name_fields=name_fields or None,
                        entrances_layer=ent_layer,
                        entrances_source_crs=ent_src_crs or None,
                        x_col=x_col,
                        y_col=y_col,
                        id_col=id_col,
                        entrance_column_mapping=ent_col_map,
                        entrance_unit_scales=ent_unit_scales,
                        bim_path=saved_bim,
                        bim_sheet_name=bim_sheet,
                        bim_header_row=bim_header_row,
                        min_slope=min_s,
                        building_burn_height_m=burn_h,
                        breach_method=breach_m,
                        flow_algorithm=flow_alg,
                        entrance_buffer_radius_m=buf_r,
                    )
                    status.update(label=tr(lang, "builder_done"), state="complete", expanded=False)
                except Exception as exc:
                    status.update(label=tr(lang, "builder_failed"), state="error", expanded=True)
                    st.error(f"{type(exc).__name__}: {exc}")
                    return

            st.cache_data.clear()
            st.session_state["selected_site_id"] = res["manifest"]["site_id"]
            st.session_state["builder_last_result"] = res
            st.rerun()

    last_res = st.session_state.get("builder_last_result")
    if last_res and last_res["manifest"]["site_id"] == active_site.site_id:
        st.divider()
        _show_run_result(last_res, lang)
