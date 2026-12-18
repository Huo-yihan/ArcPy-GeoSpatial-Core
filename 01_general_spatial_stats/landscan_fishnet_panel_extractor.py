#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
================================================================================
Script Name   : landscan_fishnet_panel_extractor.py
Category      : 01_general_spatial_stats (通用空间统计与面板提取)
Universality  : ★★★ 100% 通用级 (已完成文件前缀、变量列名与有效值下界参数化泛化)
Summary       : 全球/大尺度连续型栅格（如 LandScan 人口、WorldPop、网格化 GDP、夜间灯光、
                碳排放栅格等）高速提取至渔网/行政区双引擎工具。
                - 引擎 1 (首选): ArcGIS Pro 原生 FileGDB + 首年预栅格化加速引擎（提速 10 倍）
                - 引擎 2 (备用): 外部开源 geopandas + rasterio 窗口化矩阵引擎
                一键同时导出 Stata .dta 长面板、CSV 长/宽面板及挂载多期属性的 Shapefile。
                【泛化改进】已将原硬编码的 `landscan-global-*.tif` 与 `pop_sum/den` 全部抽离至
                顶部配置区（FILE_GLOB_PATTERN / VAR_SHORT_PREFIX / MIN_VALID_VALUE），可无缝
                适配人口、GDP、夜间灯光等任意栅格面板构建。
Dependencies  : ArcGIS Pro (arcpy, Spatial Analyst) 或 外部 Python (geopandas, rasterio, pandas, numpy)
Input         : 跨年份全球/区域连续栅格序列 (.tif) + 渔网/区划多边形 Shapefile
Output        : Stata 面板 (.dta)、CSV 长表、CSV 宽表、多期属性 Shapefile
================================================================================
"""

import os
import re
import glob
import shutil
import argparse
import warnings
import importlib.util
import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")

# ==================== 【用户参数配置区】（修改此处即可适配任意栅格数据集） ====================
DEFAULT_TIF_INPUT   = r"./data/input/rasters"               # 栅格所在文件夹路径（或单幅示例 .tif 路径）
FILE_GLOB_PATTERN   = "landscan-global-*.tif"               # 文件通配符 (如 "GDP_*.tif", "VIIRS_*.tif", "*.tif")
YEAR_REGEX          = r"((?:19|20)\d{2})"                   # 从文件名提取 4 位年份的正则表达式

DEFAULT_FISHNET_SHP = r"./data/input/fishnet01.shp"         # 目标渔网或区划面 Shapefile 路径
DEFAULT_OUT_DIR     = r"./data/output/fishnet_panel"        # 结果输出保存目录
OUTPUT_BASENAME     = "fishnet01_panel"                     # 输出文件名前缀 (生成 <前缀>_long.dta/.csv, _wide.csv, .shp)

# 变量命名与清洗规则（如人口设 "pop"，GDP 设 "gdp"，夜光设 "ntl"）
# 长表自动生成: <VAR>_sum, <VAR>_mean, <VAR>_dens_km2
# 宽表与Shp自动生成: <VAR[:3]>YYYY (总和), <DEN_PREFIX>YYYY (每平方公里密度，Shp字段限10字符)
VAR_SHORT_PREFIX    = "pop"                                 # 主变量短前缀 (建议 3~4 个英文字母，如 "pop", "gdp", "ntl")
DEN_SHORT_PREFIX    = "den"                                 # 密度变量短前缀 (建议 3 个英文字母，如 "den")
MIN_VALID_VALUE     = 0.0                                   # 有效像元最小阈值 (过滤如 -2147483647 等负值背景；若允许负值可设为 None)
SUM_ROUND_DIGITS    = 4                                     # 总和保留小数位 (人口整数可设 0；浮点型 GDP/夜光建议设 4)
ONLY_SINGLE_EXAMPLE = False                                 # True: 仅测试单幅文件；False: 批量提取目录下全部匹配年份
# ============================================================================================


def has_module(mod_name: str) -> bool:
    """无异常链干扰地检测 Python 模块是否已安装。"""
    try:
        return importlib.util.find_spec(mod_name) is not None
    except Exception:
        return False


def discover_yearly_tifs(tif_example_or_dir: str, pattern: str, single_only: bool = False):
    """根据目录或示例文件路径自动扫描全部匹配年份的 .tif 文件并按年份排序。"""
    if single_only and os.path.isfile(tif_example_or_dir):
        m = re.search(YEAR_REGEX, os.path.basename(tif_example_or_dir))
        yr = int(m.group(1)) if m else 2000
        return [(yr, tif_example_or_dir)]

    folder = tif_example_or_dir if os.path.isdir(tif_example_or_dir) else os.path.dirname(tif_example_or_dir)
    pat_upper = pattern[:-4] + ".TIF" if pattern.lower().endswith(".tif") else pattern.upper()
    candidates = sorted(
        glob.glob(os.path.join(folder, pattern))
        + glob.glob(os.path.join(folder, pat_upper))
    )
    seen = set()
    year_files = []
    for fp in candidates:
        norm_fp = os.path.normcase(os.path.abspath(fp))
        if norm_fp in seen:
            continue
        seen.add(norm_fp)
        m = re.search(YEAR_REGEX, os.path.basename(fp))
        if m:
            year_files.append((int(m.group(1)), fp))

    if not year_files and os.path.isfile(tif_example_or_dir):
        m = re.search(YEAR_REGEX, os.path.basename(tif_example_or_dir))
        yr = int(m.group(1)) if m else 2000
        year_files.append((yr, tif_example_or_dir))

    year_files.sort(key=lambda x: x[0])
    return year_files


# ==============================================================================
# 引擎 1（ArcGIS Pro 原生首选引擎）：arcpy + Spatial Analyst 高速分区统计
# ==============================================================================
def run_arcpy_engine(
    fishnet_shp: str,
    year_files: list,
    out_dir: str,
    out_base: str,
    var_pre: str,
    den_pre: str,
    min_valid,
    sum_digits: int,
):
    """ArcGIS Pro 原生引擎：FileGDB 临时空间 + 首年预栅格化复用 + ZonalStatisticsAsTable('SUM')。"""
    import arcpy
    from arcpy.sa import ZonalStatisticsAsTable, SetNull, Raster

    if arcpy.CheckExtension("Spatial") == "Available":
        arcpy.CheckOutExtension("Spatial")
    else:
        raise RuntimeError("ArcGIS Pro 未授权或未启用 Spatial Analyst 扩展模块。")

    prev_overwrite = arcpy.env.overwriteOutput
    prev_add_map   = arcpy.env.addOutputsToMap
    prev_snap      = arcpy.env.snapRaster
    prev_cell      = arcpy.env.cellSize

    arcpy.env.overwriteOutput = True
    arcpy.env.addOutputsToMap = False

    col_sum  = f"{var_pre}_sum"
    col_mean = f"{var_pre}_mean"
    col_dens = f"{var_pre}_dens_km2"
    w_sum_p  = var_pre[:6]
    w_den_p  = den_pre[:6]

    os.makedirs(out_dir, exist_ok=True)
    tmp_dir = os.path.join(out_dir, "_tmp_panel_arcpro")
    shutil.rmtree(tmp_dir, ignore_errors=True)
    os.makedirs(tmp_dir, exist_ok=True)

    work_gdb = os.path.join(tmp_dir, "work.gdb")
    arcpy.management.CreateFileGDB(tmp_dir, "work.gdb")

    try:
        print(f"[1/4] 正在读取区划/渔网矢量并计算 WGS84 椭球测地面积 (ArcPy 引擎): {fishnet_shp}")
        fc_zone = os.path.join(work_gdb, "fishnet_zone")
        arcpy.conversion.FeatureClassToFeatureClass(fishnet_shp, work_gdb, "fishnet_zone")

        wide_col_regex = re.compile(rf"^({re.escape(w_sum_p)}|{re.escape(w_den_p)})(19|20)\d{{2}}$", re.IGNORECASE)
        raw_fields = []
        existing_area_col = None
        for f in arcpy.ListFields(fc_zone):
            if f.type in ("Geometry", "OID"):
                continue
            fl = f.name.lower()
            if fl in ("shape_length", "shape_area", "ls_uid", "ls_area_km2"):
                continue
            if wide_col_regex.match(fl):
                continue
            if fl == "area_km2":
                existing_area_col = f.name
                continue
            raw_fields.append(f.name)

        cur_names_upper = {f.name.upper() for f in arcpy.ListFields(fc_zone)}
        if "LS_UID" not in cur_names_upper:
            arcpy.management.AddField(fc_zone, "LS_UID", "LONG")
        if "LS_AREA_KM2" not in cur_names_upper:
            arcpy.management.AddField(fc_zone, "LS_AREA_KM2", "DOUBLE")

        try:
            arcpy.management.CalculateGeometryAttributes(
                fc_zone, [["LS_AREA_KM2", "AREA_GEODESIC"]], area_unit="SQUARE_KILOMETERS"
            )
        except Exception:
            arcpy.management.CalculateField(
                fc_zone, "LS_AREA_KM2", "!shape.geodesicArea@SQUAREKILOMETERS!", "PYTHON3"
            )

        with arcpy.da.UpdateCursor(fc_zone, ["LS_UID"]) as ucur:
            for idx, row in enumerate(ucur, start=1):
                row[0] = idx
                ucur.updateRow(row)

        read_cols = ["LS_UID"] + raw_fields + ["LS_AREA_KM2"]
        rows_base = [r for r in arcpy.da.SearchCursor(fc_zone, read_cols)]
        base_df = pd.DataFrame(rows_base, columns=read_cols).rename(columns={"LS_AREA_KM2": "area_km2"})
        base_df["area_km2"] = np.round(pd.to_numeric(base_df["area_km2"], errors="coerce"), 4)
        attr_cols = raw_fields + ["area_km2"]
        n_grids = len(base_df)
        print(f"  空间单元数: {n_grids:,} | 保留基础字段: {attr_cols}")

        ras_sr = arcpy.Describe(year_files[0][1]).spatialReference
        shp_sr = arcpy.Describe(fc_zone).spatialReference
        fc_extract = fc_zone
        if (
            ras_sr is not None and shp_sr is not None
            and ras_sr.name != "Unknown" and shp_sr.name != "Unknown"
            and ras_sr.factoryCode != shp_sr.factoryCode and ras_sr.name != shp_sr.name
        ):
            print(f"  [坐标系对齐] 将提取用矢量临时投影至栅格坐标系: {ras_sr.name}")
            fc_extract = os.path.join(work_gdb, "fishnet_zone_ras_sr")
            arcpy.management.Project(fc_zone, fc_extract, ras_sr)

        ext = arcpy.Describe(fc_extract).extent
        if ras_sr is not None and ras_sr.type == "Geographic":
            xmin_c, ymin_c = max(-180.0, ext.XMin - 0.1), max(-90.0, ext.YMin - 0.1)
            xmax_c, ymax_c = min(180.0,  ext.XMax + 0.1), min(90.0,  ext.YMax + 0.1)
        else:
            pad_xy = max((ext.XMax - ext.XMin) * 0.01, 1000.0)
            xmin_c, ymin_c, xmax_c, ymax_c = ext.XMin - pad_xy, ext.YMin - pad_xy, ext.XMax + pad_xy, ext.YMax + pad_xy
        clip_rect = f"{xmin_c} {ymin_c} {xmax_c} {ymax_c}"

        cached_ras_sig = None
        zone_ras_path  = os.path.join(work_gdb, "zone_ras_uid")
        use_raster_zone = True

        long_records = []
        sum_maps, den_maps = {}, {}

        print(f"[2/4] 开始批量提取 {len(year_files)} 个年份的栅格序列 ...")
        for idx_y, (yr, tif_path) in enumerate(year_files, start=1):
            clip_tif = os.path.join(tmp_dir, f"clip_{yr}.tif")
            z_tbl    = os.path.join(work_gdb, f"zstat_{yr}")

            arcpy.management.Clip(
                in_raster=tif_path,
                rectangle=clip_rect,
                out_raster=clip_tif,
                in_template_dataset="#",
                nodata_value="#",
                clipping_geometry="NONE",
                maintain_clipping_extent="NO_MAINTAIN_EXTENT",
            )

            r_clip = Raster(clip_tif)
            arcpy.env.snapRaster = clip_tif
            arcpy.env.cellSize   = clip_tif

            ras_sig = (
                r_clip.width,
                r_clip.height,
                round(float(r_clip.extent.XMin), 5),
                round(float(r_clip.extent.YMax), 5),
                round(float(r_clip.meanCellWidth), 7),
            )
            if use_raster_zone and ras_sig != cached_ras_sig:
                if arcpy.Exists(zone_ras_path):
                    arcpy.management.Delete(zone_ras_path)
                arcpy.conversion.PolygonToRaster(
                    in_features=fc_extract,
                    value_field="LS_UID",
                    out_rasterdataset=zone_ras_path,
                    cell_assignment="CELL_CENTER",
                    priority_field="NONE",
                    cellsize=clip_tif,
                )
                z_cnt = int(arcpy.management.GetCount(zone_ras_path)[0])
                if z_cnt < int(n_grids * 0.98):
                    use_raster_zone = False
                cached_ras_sig = ras_sig

            clean_ras = SetNull(r_clip < float(min_valid), r_clip) if min_valid is not None else r_clip

            if use_raster_zone:
                ZonalStatisticsAsTable(zone_ras_path, "Value", clean_ras, z_tbl, "DATA", "SUM")
            else:
                ZonalStatisticsAsTable(fc_extract, "LS_UID", clean_ras, z_tbl, "DATA", "SUM")

            fmap = {f.name.upper(): f.name for f in arcpy.ListFields(z_tbl)}
            id_fld  = fmap.get("LS_UID") or fmap.get("VALUE")
            cnt_fld = fmap["COUNT"]
            sum_fld = fmap["SUM"]

            z_rows = [r for r in arcpy.da.SearchCursor(z_tbl, [id_fld, cnt_fld, sum_fld])]
            z_df = pd.DataFrame(z_rows, columns=["LS_UID", "valid_px", col_sum])
            z_df["LS_UID"]   = pd.to_numeric(z_df["LS_UID"], errors="coerce").astype(np.int64)
            z_df["valid_px"] = pd.to_numeric(z_df["valid_px"], errors="coerce").fillna(0).astype(np.int32)
            z_df[col_sum]    = pd.to_numeric(z_df[col_sum], errors="coerce")

            merged = base_df.merge(z_df, on="LS_UID", how="left")
            merged["year"]     = int(yr)
            merged["valid_px"] = merged["valid_px"].fillna(0).astype(np.int32)
            valid_m = merged["valid_px"] > 0

            raw_sum_vals = merged[col_sum]
            merged[col_sum]  = np.where(valid_m, np.round(raw_sum_vals, sum_digits), np.nan)
            merged[col_mean] = np.where(valid_m, np.round(raw_sum_vals / np.maximum(merged["valid_px"], 1), 4), np.nan)
            merged[col_dens] = np.where(
                valid_m & (merged["area_km2"] > 0),
                np.round(raw_sum_vals / merged["area_km2"], 4),
                np.nan,
            )

            long_records.append(merged[attr_cols + ["year", col_sum, col_mean, col_dens, "valid_px"]])
            sum_maps[yr] = dict(zip(merged["LS_UID"], np.where(np.isnan(merged[col_sum]), -9999.0, merged[col_sum])))
            den_maps[yr] = dict(zip(merged["LS_UID"], np.where(np.isnan(merged[col_dens]), -9999.0, merged[col_dens])))

            del clean_ras, r_clip
            for tmp_item in (clip_tif, z_tbl):
                if arcpy.Exists(tmp_item):
                    try:
                        arcpy.management.Delete(tmp_item)
                    except Exception:
                        pass

            tot_val = np.nansum(merged[col_sum].values)
            print(f"  [{idx_y}/{len(year_files)}] {yr} 年完成 | 有效单元: {int(valid_m.sum()):,} | 区域总和({col_sum}): {tot_val:,.2f}")

        out_shp_name = f"{out_base}.shp"
        out_shp = os.path.join(out_dir, out_shp_name)
        print(f"[3/4] 正在生成挂载全部年份宽表字段的矢量文件: {out_shp}")

        if existing_area_col is None:
            arcpy.management.AddField(fc_zone, "area_km2", "DOUBLE")
            existing_area_col = "area_km2"

        existing_upper = {f.name.upper() for f in arcpy.ListFields(fc_zone)}
        new_field_defs = []
        for yr, _ in year_files:
            s_fld, d_fld = f"{w_sum_p}{yr}", f"{w_den_p}{yr}"
            if s_fld.upper() not in existing_upper:
                new_field_defs.append([s_fld, "DOUBLE"])
            if d_fld.upper() not in existing_upper:
                new_field_defs.append([d_fld, "DOUBLE"])

        if new_field_defs:
            try:
                arcpy.management.AddFields(fc_zone, new_field_defs)
            except Exception:
                for f_name, f_type in new_field_defs:
                    arcpy.management.AddField(fc_zone, f_name, f_type)

        sum_flds = [f"{w_sum_p}{yr}" for yr, _ in year_files]
        den_flds = [f"{w_den_p}{yr}" for yr, _ in year_files]
        upd_cols = ["LS_UID", "LS_AREA_KM2", existing_area_col] + sum_flds + den_flds
        n_y = len(year_files)

        with arcpy.da.UpdateCursor(fc_zone, upd_cols) as ucur:
            for row in ucur:
                uid = row[0]
                row[2] = round(float(row[1]), 4) if row[1] is not None else 0.0
                for j, (yr, _) in enumerate(year_files):
                    row[3 + j]       = float(sum_maps[yr].get(uid, -9999.0))
                    row[3 + n_y + j] = float(den_maps[yr].get(uid, -9999.0))
                ucur.updateRow(row)

        drop_tmp_flds = [
            f for f in ("LS_UID", "LS_AREA_KM2")
            if f.upper() != existing_area_col.upper()
            and f.upper() in {x.name.upper() for x in arcpy.ListFields(fc_zone)}
        ]
        if drop_tmp_flds:
            arcpy.management.DeleteField(fc_zone, drop_tmp_flds)

        if arcpy.Exists(out_shp):
            arcpy.management.Delete(out_shp)
        arcpy.conversion.FeatureClassToFeatureClass(fc_zone, out_dir, out_shp_name)
        print(f"  -> 已保存输出矢量: {out_shp} (注: Shapefile 中无数据格网标记为 -9999)")

        return None, pd.concat(long_records, ignore_index=True), attr_cols

    finally:
        arcpy.env.overwriteOutput = prev_overwrite
        arcpy.env.addOutputsToMap = prev_add_map
        arcpy.env.snapRaster      = prev_snap
        arcpy.env.cellSize        = prev_cell
        try:
            if arcpy.Exists(work_gdb):
                arcpy.management.Delete(work_gdb)
        except Exception:
            pass
        shutil.rmtree(tmp_dir, ignore_errors=True)


# ==============================================================================
# 引擎 2（外部开源 Python 备用引擎）：geopandas + rasterio
# ==============================================================================
def safe_read_shapefile_gpd(shp_path: str):
    import geopandas as gpd
    cpg_path = os.path.splitext(shp_path)[0] + ".cpg"
    encs = (None, "utf-8", "gb18030", "latin1") if os.path.exists(cpg_path) else ("utf-8", "gb18030", "latin1")
    for enc in encs:
        try:
            return gpd.read_file(shp_path) if enc is None else gpd.read_file(shp_path, encoding=enc)
        except UnicodeDecodeError:
            continue
    return gpd.read_file(shp_path, encoding="latin1")


def calc_geodesic_area_km2_wgs84(gdf) -> np.ndarray:
    try:
        from pyproj import Geod
        geod = Geod(ellps="WGS84")
        return np.array(
            [abs(geod.geometry_area_perimeter(geom)[0]) / 1e6 if geom is not None and not geom.is_empty else np.nan
             for geom in gdf.geometry],
            dtype=np.float64,
        )
    except Exception:
        R = 6371.0088
        b = gdf.geometry.bounds
        lat1 = np.radians(b["miny"].values)
        lat2 = np.radians(b["maxy"].values)
        dlon = np.radians(b["maxx"].values - b["minx"].values)
        return (R ** 2) * dlon * np.abs(np.sin(lat2) - np.sin(lat1))


def run_rasterio_engine(
    fishnet_shp: str,
    year_files: list,
    var_pre: str,
    den_pre: str,
    min_valid,
    sum_digits: int,
):
    os.environ["GDAL_FILENAME_IS_UTF8"] = "YES"
    os.environ["SHAPE_ENCODING"] = "UTF-8"

    import rasterio
    from rasterio.windows import from_bounds
    from rasterio.features import rasterize

    col_sum  = f"{var_pre}_sum"
    col_mean = f"{var_pre}_mean"
    col_dens = f"{var_pre}_dens_km2"
    w_sum_p  = var_pre[:6]
    w_den_p  = den_pre[:6]

    print(f"[1/4] 正在读取区划/渔网矢量 (rasterio 引擎): {fishnet_shp}")
    gdf = safe_read_shapefile_gpd(fishnet_shp)
    if gdf.crs is None:
        gdf = gdf.set_crs("EPSG:4326")

    gdf = gdf.reset_index(drop=True)
    gdf["_uid"] = np.arange(1, len(gdf) + 1, dtype=np.int32)
    n_grids = len(gdf)

    gdf_wgs84 = gdf.to_crs("EPSG:4326") if gdf.crs.to_epsg() != 4326 else gdf
    area_km2 = calc_geodesic_area_km2_wgs84(gdf_wgs84)
    gdf["area_km2"] = np.round(area_km2, 4)

    attr_cols = [c for c in gdf.columns if c not in ("geometry", "_uid")]
    base_df = pd.DataFrame(gdf[attr_cols].copy())
    print(f"  空间单元数: {n_grids:,} | 基础字段: {attr_cols}")

    cached_sig = None
    zone_arr = None
    long_records = []

    print(f"[2/4] 开始批量提取 {len(year_files)} 个年份的栅格序列 ...")
    for idx_y, (yr, tif_path) in enumerate(year_files, start=1):
        with rasterio.open(tif_path) as src:
            gdf_proj = gdf.to_crs(src.crs) if (src.crs and gdf.crs != src.crs) else gdf
            minx, miny, maxx, maxy = gdf_proj.total_bounds
            pad = 0.05
            win = from_bounds(
                max(minx - pad, src.bounds.left),
                max(miny - pad, src.bounds.bottom),
                min(maxx + pad, src.bounds.right),
                min(maxy + pad, src.bounds.top),
                transform=src.transform,
            ).round_offsets().round_lengths()

            win_transform = src.window_transform(win)
            out_shape = (int(win.height), int(win.width))
            grid_sig = (out_shape, tuple(win_transform))
            if grid_sig != cached_sig:
                zone_arr = rasterize(
                    shapes=zip(gdf_proj.geometry, gdf_proj["_uid"]),
                    out_shape=out_shape,
                    transform=win_transform,
                    fill=0,
                    all_touched=False,
                    dtype=np.int32,
                )
                cached_sig = grid_sig

            raw = src.read(1, window=win)
            nodata = src.nodata

        valid_mask = (zone_arr > 0) & np.isfinite(raw)
        if min_valid is not None:
            valid_mask &= (raw >= float(min_valid))
        if nodata is not None and not np.isnan(nodata):
            valid_mask &= (raw != nodata)

        z_valid = zone_arr[valid_mask]
        v_valid = raw[valid_mask].astype(np.float64)

        val_sum_all = np.bincount(z_valid, weights=v_valid, minlength=n_grids + 1)[1:]
        px_cnt_all  = np.bincount(z_valid, minlength=n_grids + 1)[1:]

        val_sum  = np.where(px_cnt_all > 0, val_sum_all, np.nan)
        val_mean = np.where(px_cnt_all > 0, val_sum_all / np.maximum(px_cnt_all, 1), np.nan)
        val_dens = np.where((px_cnt_all > 0) & (area_km2 > 0), val_sum_all / area_km2, np.nan)

        yr_df = base_df.copy()
        yr_df["year"]     = int(yr)
        yr_df[col_sum]    = np.round(val_sum, sum_digits)
        yr_df[col_mean]   = np.round(val_mean, 4)
        yr_df[col_dens]   = np.round(val_dens, 4)
        yr_df["valid_px"] = px_cnt_all.astype(np.int32)
        long_records.append(yr_df)

        gdf[f"{w_sum_p}{yr}"] = np.where(np.isnan(val_sum), -9999.0, np.round(val_sum, sum_digits))
        gdf[f"{w_den_p}{yr}"] = np.where(np.isnan(val_dens), -9999.0, np.round(val_dens, 4))
        print(f"  [{idx_y}/{len(year_files)}] {yr} 年完成 | 有效单元: {int((px_cnt_all > 0).sum()):,} | 总和({col_sum}): {np.nansum(val_sum):,.2f}")

    return gdf.drop(columns=["_uid"]), pd.concat(long_records, ignore_index=True), attr_cols


def export_results(
    gdf_out,
    df_long: pd.DataFrame,
    attr_cols: list,
    out_dir: str,
    out_base: str,
    var_pre: str,
    den_pre: str,
):
    """统一导出 Stata 面板长表 (.dta)、CSV 长表、CSV 宽表（及非 ArcPy 模式下的 Shapefile）。"""
    os.makedirs(out_dir, exist_ok=True)
    col_sum  = f"{var_pre}_sum"
    col_mean = f"{var_pre}_mean"
    col_dens = f"{var_pre}_dens_km2"
    w_sum_p  = var_pre[:6]
    w_den_p  = den_pre[:6]

    print(f"[4/4] 正在导出面板长表与宽表至: {out_dir}")

    long_csv = os.path.join(out_dir, f"{out_base}_long.csv")
    df_long.to_csv(long_csv, index=False, encoding="utf-8-sig")
    print(f"  -> 已保存面板长表 CSV: {long_csv} ({len(df_long):,} 行)")

    long_dta = os.path.join(out_dir, f"{out_base}_long.dta")
    dta_df = df_long.replace([np.inf, -np.inf], np.nan).copy()
    col_rename = {}
    var_labels = {
        "year":     "Observation year",
        col_sum:    f"Zonal sum of {var_pre} within grid/unit",
        col_mean:   f"Zonal pixel mean of {var_pre} within grid/unit",
        col_dens:   f"Zonal density of {var_pre} per geodesic km2",
        "area_km2": "Unit geodesic area on WGS84 ellipsoid (km2)",
        "valid_px": "Number of valid raster pixels in unit",
    }
    used_names = set()
    for i, c in enumerate(dta_df.columns):
        c_str = str(c)
        if re.match(r"^[A-Za-z_][A-Za-z0-9_]{0,31}$", c_str) and c_str.lower() not in used_names:
            target_c = c_str
        else:
            target_c = f"attr_{i}"
            col_rename[c] = target_c
            var_labels[target_c] = f"Original field: {c_str[:20]}"
        used_names.add(target_c.lower())
        if dta_df[c].dtype == "object":
            dta_df[c] = dta_df[c].fillna("").astype(str)

    if col_rename:
        dta_df = dta_df.rename(columns=col_rename)

    valid_labels = {k: v for k, v in var_labels.items() if k in dta_df.columns}
    try:
        dta_df.to_stata(long_dta, write_index=False, version=118, variable_labels=valid_labels)
    except Exception:
        dta_df.to_stata(long_dta, write_index=False, version=118)
    print(f"  -> 已保存 Stata 面板长表: {long_dta}")

    n_years = df_long["year"].nunique()
    n_grids = len(df_long) // max(n_years, 1)
    tmp_long = df_long.copy()
    tmp_long["_row_id"] = np.tile(np.arange(n_grids), n_years)
    keep_attr = [c for c in attr_cols if c in tmp_long.columns]
    base_unique = tmp_long.drop_duplicates("_row_id")[["_row_id"] + keep_attr].set_index("_row_id")

    piv_sum = tmp_long.pivot(index="_row_id", columns="year", values=col_sum)
    piv_sum.columns = [f"{w_sum_p}{yr}" for yr in piv_sum.columns]
    piv_den = tmp_long.pivot(index="_row_id", columns="year", values=col_dens)
    piv_den.columns = [f"{w_den_p}{yr}" for yr in piv_den.columns]

    df_wide = pd.concat([base_unique, piv_sum, piv_den], axis=1).reset_index(drop=True)
    wide_csv = os.path.join(out_dir, f"{out_base}_wide.csv")
    df_wide.to_csv(wide_csv, index=False, encoding="utf-8-sig")
    print(f"  -> 已保存宽表 CSV: {wide_csv} ({len(df_wide):,} 行)")

    if gdf_out is not None:
        out_shp = os.path.join(out_dir, f"{out_base}.shp")
        gdf_shp = gdf_out.copy()
        shp_ren = {}
        for idx_c, col_c in enumerate(gdf_shp.columns):
            if col_c != "geometry" and len(str(col_c).encode("utf-8")) > 10:
                shp_ren[col_c] = (str(col_c).encode("ascii", "ignore").decode("ascii")[:10] or f"f_{idx_c}")
        if shp_ren:
            gdf_shp = gdf_shp.rename(columns=shp_ren)
        gdf_shp.to_file(out_shp, encoding="utf-8")
        print(f"  -> 已保存输出矢量: {out_shp}")

    print("\n全部跨年份栅格提取与面板导出任务已完成！")


def main():
    parser = argparse.ArgumentParser(description="全球/区域连续型时序栅格批量提取至渔网/区划双引擎工具")
    parser.add_argument("--tif",     default=DEFAULT_TIF_INPUT,   help="栅格目录或示例 .tif 路径")
    parser.add_argument("--pattern", default=FILE_GLOB_PATTERN,   help="栅格文件名匹配通配符")
    parser.add_argument("--shp",     default=DEFAULT_FISHNET_SHP, help="渔网/区划矢量 Shapefile 路径")
    parser.add_argument("--out",     default=DEFAULT_OUT_DIR,     help="输出保存目录")
    parser.add_argument("--base",    default=OUTPUT_BASENAME,     help="输出文件名前缀")
    parser.add_argument("--var",     default=VAR_SHORT_PREFIX,    help="主变量短前缀 (如 pop, gdp, ntl)")
    parser.add_argument("--single",  action="store_true", default=ONLY_SINGLE_EXAMPLE, help="仅处理单幅示例")
    args, _ = parser.parse_known_args()

    if not os.path.exists(args.shp):
        raise FileNotFoundError(f"未找到目标渔网/区划矢量文件: {args.shp}")

    year_files = discover_yearly_tifs(args.tif, args.pattern, single_only=args.single)
    if not year_files:
        raise FileNotFoundError(f"未在 {args.tif} 中找到匹配 '{args.pattern}' 且含 4 位年份的栅格文件。")

    print(f"共识别到 {len(year_files)} 个年份文件: {[y for y, _ in year_files]}")

    if has_module("arcpy"):
        print("[引擎] 检测到 ArcGIS Pro 环境，启用原生 ArcPy Spatial Analyst 预栅格化加速引擎...")
        gdf_out, df_long, attr_cols = run_arcpy_engine(
            args.shp, year_files, args.out, args.base, args.var, DEN_SHORT_PREFIX, MIN_VALID_VALUE, SUM_ROUND_DIGITS
        )
    elif has_module("geopandas") and has_module("rasterio"):
        print("[引擎] 启用外部开源 geopandas + rasterio 引擎...")
        gdf_out, df_long, attr_cols = run_rasterio_engine(
            args.shp, year_files, args.var, DEN_SHORT_PREFIX, MIN_VALID_VALUE, SUM_ROUND_DIGITS
        )
    else:
        raise ImportError("当前 Python 环境既未检测到 arcpy，也未安装 geopandas + rasterio。")

    export_results(gdf_out, df_long, attr_cols, args.out, args.base, args.var, DEN_SHORT_PREFIX)


if __name__ == "__main__":
    main()
