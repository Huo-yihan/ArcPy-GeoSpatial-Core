#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
================================================================================
Script Name   : ndvi_gimms_clean_and_composite.py
Category      : 02_raster_remote_sensing (栅格与气象遥感预处理)
Universality  : ★★★ 100% 通用级 (已完成文件前缀、背景无效值、量纲系数与时间合成器全面解耦)
Summary       : 植被指数（NDVI / EVI / LAI）与通用月度遥感栅格清洗及多尺度时间合成管线。
                通过顶部 `RUN_STAGE` 开关可独立运行任一阶段：
                - 阶段 "STAGE_1A_NC"  : 多维半月/旬 .nc/.nc4 栅格量纲缩放、剔除越界值转单波段 TIF
                - 阶段 "STAGE_1B_MVC" : 半月/8天/16天多期 TIF 剔除指定背景值后，执行月度最大值合成(MVC)与月均值合成
                - 阶段 "STAGE_2_COMPOSITE" : 【通用月转年合成器】读取任意月度栅格序列，一键批量生成：
                                             年均值(Mean)、年最大值(Max)、年最小值(Min)、年极差(Range)、
                                             生长季均值(GS_Mean)、年标准差(Std)与年际变异系数(CV)。
Dependencies  : ArcGIS Pro Python 3.x (arcpy, Spatial Analyst)
Input         : 原始半月/旬 .nc4/.tif 或任意标准月度 .tif 文件夹
Output        : 清洗后的月度 TIF 及多统计量年度/生长季合成 GeoTIFF
================================================================================
"""

import os
import re
from datetime import datetime
from collections import defaultdict
import arcpy
from arcpy.sa import Raster, SetNull, CellStatistics, Divide, Minus

# ==================== 【用户参数配置区】（按需选择运行阶段并修改参数） ====================
# 选择要执行的阶段: "STAGE_1A_NC" | "STAGE_1B_MVC" | "STAGE_2_COMPOSITE"
RUN_STAGE            = "STAGE_2_COMPOSITE"

# --- [阶段 1A] NC4/NC 半月或月度数据转 TIF 参数 ---
NC_INPUT_FOLDER      = r"./data/input/raw_nc4"
NC_OUTPUT_FOLDER     = r"./data/output/submonthly_clean_tif"
NC_EXTENSION         = ".nc4"                       # 支持 ".nc4" 或 ".nc"
NC_VAR_NAME          = "ndvi"                       # NC 内部变量名
NC_LON_DIM           = "lon"
NC_LAT_DIM           = "lat"
NC_SCALE_DIVISOR     = 10000.0                      # 量纲除数 (如放大 10000 倍存储的数据填 10000.0)
NC_MIN_VALID         = 0.0                          # 低于该阈值(如负值水体/冰雪噪点)设为 NoData；不限制填 None

# --- [阶段 1B] 半月/旬 TIF 去背景值并执行月度 MVC 最大值/均值合成参数 ---
SUBMONTH_TIF_FOLDER  = r"./data/input/submonthly_raw_tif"
MONTHLY_OUT_FOLDER   = r"./data/output/monthly_mvc_tif"
SUBMONTH_NAME_FILTER = ""                           # 文件名需包含的子串 (如 "PKU_GIMMS"；设为空 "" 则匹配全部 .tif)
SUBMONTH_DATE_REGEX  = r"((?:19|20)\d{2}[01]\d)\d{0,2}" # 提取 6 位 YYYYMM 的正则表达式
TARGET_BAND_INDEX    = 1                            # 多波段 TIF (如波段1为值、波段2为QC) 提取的目标波段号
RAW_BG_NODATA_VAL    = 65535                        # 待剔除的原始背景填充值 (如 65535 或 -32768；无特定背景填 None)
TIF_SCALE_DIVISOR    = 1000.0                       # 像元缩放除数 (如 PKU-GIMMS 填 1000.0；MODIS 填 10000.0；已缩放填 1.0)

# --- [阶段 2] 通用月度栅格 -> 年度 / 生长季 / 变异系数(CV) 批量合成器参数 ---
MONTHLY_INPUT_FOLDER = r"./data/output/submonthly_clean_tif" # 输入月度(或半月)清洗后 TIF 文件夹
ANNUAL_OUTPUT_BASE   = r"./data/output/annual_composites"    # 年度合成结果根目录 (自动创建各统计量子文件夹)
OUT_VAR_PREFIX       = "NDVI"                                # 输出文件名前缀 (如 "NDVI", "EVI", "PRE")
MONTHLY_FILE_FILTER  = ""                                    # 可选文件名前缀过滤 (如仅读取 "max_" 开头月度文件；空 "" 读取全部 .tif)
# 自动从文件名中识别 (年份 YYYY, 月份 MM) 的通用正则：兼容 1982_01_1.tif, max_198201.tif, NDVI_2020-07.tif 等
YEAR_MONTH_REGEX     = r"((?:19|20)\d{2})[_-]?([01]\d)"
GROWING_SEASON_MONTHS = [4, 5, 6, 7, 8, 9, 10]               # 生长季月份列表 (北半球常规 4–10 月；南半球或自定义可随时修改)
EXPORT_EXTENDED_STATS = True                                 # True: 额外输出年最小(Min)、年极差(Range)、年标准差(Std)与变异系数(CV)
# ==========================================================================================


def run_stage_1a_nc_clean():
    """阶段 1A：读取 .nc/.nc4 多时间切片，执行缩放与下界掩膜清洗后导出单波段 TIF。"""
    os.makedirs(NC_OUTPUT_FOLDER, exist_ok=True)
    nc_files = sorted([f for f in os.listdir(NC_INPUT_FOLDER) if f.lower().endswith(NC_EXTENSION.lower())])
    print(f"[Stage 1A] 共找到 {len(nc_files)} 个 {NC_EXTENSION} 文件，开始提取并缩放 (/{NC_SCALE_DIVISOR})...")

    temp_layer = "tmp_nc_ndvi_lyr"
    for nc_file in nc_files:
        nc_path = os.path.join(NC_INPUT_FOLDER, nc_file)
        try:
            nc_fp = arcpy.NetCDFFileProperties(nc_path)
            time_size = nc_fp.getDimensionSize("time")
            for i in range(time_size):
                time_str = str(nc_fp.getDimensionValue("time", i))
                date_part = time_str.split(" ")[0]
                dt = datetime.strptime(date_part, "%Y/%m/%d") if "/" in date_part else datetime.strptime(date_part, "%Y-%m-%d")

                period = "1" if dt.day <= 15 else "2"
                out_name = f"{dt.year}_{dt.month:02d}_{period}.tif"
                out_path = os.path.join(NC_OUTPUT_FOLDER, out_name)

                arcpy.md.MakeNetCDFRasterLayer(
                    nc_path, NC_VAR_NAME, NC_LON_DIM, NC_LAT_DIM,
                    temp_layer, "", [["time", time_str]], "BY_VALUE",
                )
                scaled_ras = Raster(temp_layer) / float(NC_SCALE_DIVISOR)
                clean_ras = SetNull(scaled_ras < float(NC_MIN_VALID), scaled_ras) if NC_MIN_VALID is not None else scaled_ras
                clean_ras.save(out_path)
                arcpy.management.Delete(temp_layer)
                del scaled_ras, clean_ras
                print(f"  [已导出] {out_name}")
        except Exception as e:
            print(f"  [失败] {nc_file}: {e}")
            if arcpy.Exists(temp_layer):
                arcpy.management.Delete(temp_layer)


def run_stage_1b_submonthly_mvc():
    """阶段 1B：将半月/8天/16天原始 TIF 剔除背景值并缩放，按 YYYYMM 合成月最大值(max_)与月均值(ave_)。"""
    os.makedirs(MONTHLY_OUT_FOLDER, exist_ok=True)
    tif_files = sorted([
        f for f in os.listdir(SUBMONTH_TIF_FOLDER)
        if f.lower().endswith(".tif") and (not SUBMONTH_NAME_FILTER or SUBMONTH_NAME_FILTER.lower() in f.lower())
    ])

    file_groups = defaultdict(list)
    for f in tif_files:
        m = re.search(SUBMONTH_DATE_REGEX, f)
        if m:
            ym = m.group(1)[:6]
            file_groups[ym].append(os.path.join(SUBMONTH_TIF_FOLDER, f))

    print(f"[Stage 1B] 共匹配 {len(tif_files)} 幅子月度影像，归并为 {len(file_groups)} 个年月分组...")

    for ym in sorted(file_groups.keys()):
        flist = file_groups[ym]
        temp_clean_files = []
        try:
            for idx, fpath in enumerate(flist):
                tmp_lyr = f"tmp_subm_lyr_{ym}_{idx}"
                tmp_tif = os.path.join(MONTHLY_OUT_FOLDER, f"_tmp_{ym}_{idx}.tif")
                arcpy.management.MakeRasterLayer(fpath, tmp_lyr, band_index=str(TARGET_BAND_INDEX))
                in_ras = Raster(tmp_lyr)
                clean_ras = SetNull(in_ras == RAW_BG_NODATA_VAL, in_ras) if RAW_BG_NODATA_VAL is not None else in_ras
                clean_ras.save(tmp_tif)
                arcpy.management.Delete(tmp_lyr)
                temp_clean_files.append(tmp_tif)
                del in_ras, clean_ras

            ras_objs = [Raster(tf) for tf in temp_clean_files]
            max_ras = Divide(CellStatistics(ras_objs, "MAXIMUM", "DATA"), float(TIF_SCALE_DIVISOR))
            ave_ras = Divide(CellStatistics(ras_objs, "MEAN", "DATA"), float(TIF_SCALE_DIVISOR))

            max_ras.save(os.path.join(MONTHLY_OUT_FOLDER, f"max_{ym}.tif"))
            ave_ras.save(os.path.join(MONTHLY_OUT_FOLDER, f"ave_{ym}.tif"))
            print(f"  [{ym}] 月度合成完成 -> max_{ym}.tif & ave_{ym}.tif (源期数: {len(flist)})")
            del ras_objs, max_ras, ave_ras

        except Exception as e:
            print(f"  [失败] {ym}: {e}")
        finally:
            for tf in temp_clean_files:
                if arcpy.Exists(tf):
                    arcpy.management.Delete(tf)


def run_stage_2_annual_composite():
    """阶段 2：通用月度/半月栅格 -> 年度均值、最大值、生长季均值及变异系数(CV)合成器。"""
    sub_dirs = {
        "mean": os.path.join(ANNUAL_OUTPUT_BASE, "Annual_Mean"),
        "max":  os.path.join(ANNUAL_OUTPUT_BASE, "Annual_Max"),
        "gs":   os.path.join(ANNUAL_OUTPUT_BASE, "Growing_Season_Mean"),
    }
    if EXPORT_EXTENDED_STATS:
        sub_dirs.update({
            "min":   os.path.join(ANNUAL_OUTPUT_BASE, "Annual_Min"),
            "range": os.path.join(ANNUAL_OUTPUT_BASE, "Annual_Range"),
            "std":   os.path.join(ANNUAL_OUTPUT_BASE, "Annual_Std"),
            "cv":    os.path.join(ANNUAL_OUTPUT_BASE, "Annual_CV"),
        })
    for d in sub_dirs.values():
        os.makedirs(d, exist_ok=True)

    rasters = sorted([
        f for f in os.listdir(MONTHLY_INPUT_FOLDER)
        if f.lower().endswith(".tif") and (not MONTHLY_FILE_FILTER or f.startswith(MONTHLY_FILE_FILTER))
    ])
    if not rasters:
        raise FileNotFoundError(f"未在 {MONTHLY_INPUT_FOLDER} 中找到匹配的月度 .tif 文件！")

    yearly_dict = defaultdict(list)
    gs_dict = defaultdict(list)

    for ras in rasters:
        m = re.search(YEAR_MONTH_REGEX, ras)
        if not m:
            continue
        year_str, month_int = m.group(1), int(m.group(2))
        if not (1 <= month_int <= 12):
            continue
        full_p = os.path.join(MONTHLY_INPUT_FOLDER, ras)
        yearly_dict[year_str].append(full_p)
        if month_int in GROWING_SEASON_MONTHS:
            gs_dict[year_str].append(full_p)

    print(f"[Stage 2] 共识别出 {len(yearly_dict)} 个年份序列 | 生长季月份: {GROWING_SEASON_MONTHS}")

    for year in sorted(yearly_dict.keys()):
        yr_files = yearly_dict[year]
        print(f"  正在合成 {year} 年 ({len(yr_files)} 期影像)...")
        try:
            out_mean = CellStatistics(yr_files, "MEAN", "DATA")
            out_mean.save(os.path.join(sub_dirs["mean"], f"{OUT_VAR_PREFIX}_{year}_Mean.tif"))

            out_max = CellStatistics(yr_files, "MAXIMUM", "DATA")
            out_max.save(os.path.join(sub_dirs["max"], f"{OUT_VAR_PREFIX}_{year}_Max.tif"))

            if gs_dict.get(year):
                out_gs = CellStatistics(gs_dict[year], "MEAN", "DATA")
                out_gs.save(os.path.join(sub_dirs["gs"], f"{OUT_VAR_PREFIX}_{year}_GS_Mean.tif"))
                del out_gs

            if EXPORT_EXTENDED_STATS:
                out_min = CellStatistics(yr_files, "MINIMUM", "DATA")
                out_min.save(os.path.join(sub_dirs["min"], f"{OUT_VAR_PREFIX}_{year}_Min.tif"))

                out_range = Minus(out_max, out_min)
                out_range.save(os.path.join(sub_dirs["range"], f"{OUT_VAR_PREFIX}_{year}_Range.tif"))

                out_std = CellStatistics(yr_files, "STD", "DATA")
                out_std.save(os.path.join(sub_dirs["std"], f"{OUT_VAR_PREFIX}_{year}_Std.tif"))

                # 屏蔽均值为 0 的像元防止除零溢出
                safe_mean = SetNull(out_mean == 0, out_mean)
                out_cv = Divide(out_std, safe_mean)
                out_cv.save(os.path.join(sub_dirs["cv"], f"{OUT_VAR_PREFIX}_{year}_CV.tif"))
                del out_min, out_range, out_std, safe_mean, out_cv

            del out_mean, out_max
        except Exception as e:
            print(f"  [失败] {year} 年合成异常: {e}")

    print(f"\n[Stage 2] 年度与生长季多指标合成全部完成！输出目录: {ANNUAL_OUTPUT_BASE}")


if __name__ == "__main__":
    arcpy.env.overwriteOutput = True
    arcpy.env.addOutputsToMap = False

    if arcpy.CheckExtension("Spatial") == "Available":
        arcpy.CheckOutExtension("Spatial")
    else:
        raise RuntimeError("Spatial Analyst 扩展模块未授权或不可用。")

    try:
        stage = RUN_STAGE.strip().upper()
        if stage == "STAGE_1A_NC":
            run_stage_1a_nc_clean()
        elif stage == "STAGE_1B_MVC":
            run_stage_1b_submonthly_mvc()
        elif stage == "STAGE_2_COMPOSITE":
            run_stage_2_annual_composite()
        else:
            raise ValueError(f"未知的 RUN_STAGE: {RUN_STAGE}")
    finally:
        arcpy.CheckInExtension("Spatial")
