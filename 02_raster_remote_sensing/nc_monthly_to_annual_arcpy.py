#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
================================================================================
Script Name   : nc_monthly_to_annual_arcpy.py
Category      : 02_raster_remote_sensing (栅格与气象遥感预处理)
Universality  : ★★★ 100% 通用级 (已完成变量名、维度名、聚合方式与缩放系数参数化泛化)
Summary       : 基于 ArcGIS Pro 原生多维工具 (NetCDFFileProperties + MakeNetCDFRasterLayer)
                遍历 .nc 文件所有时间步长，支持按 SUM / MEAN / MAXIMUM / MINIMUM 聚合，
                并执行线性缩放与偏移换算（如除以 10 或 K 转 °C）后导出为年度单波段 GeoTIFF。
                【泛化改进】已将原固定 `variable="pre"` 与 `/ 10.0` 上提至顶部配置常量。
Dependencies  : ArcGIS Pro Python 3.x (arcpy, Spatial Analyst)
Input         : NetCDF (.nc) 文件夹
Output        : 年度聚合单波段 GeoTIFF (.tif) 及极值/均值质量校验日志
================================================================================
"""

import os
import arcpy
from arcpy.sa import Raster, CellStatistics

# ==================== 【用户参数配置区】（修改此处即可适配任意气象 NC） ====================
INPUT_FOLDER   = r"./data/input/nc_monthly"          # 待处理 .nc 文件夹路径
OUTPUT_FOLDER  = r"./data/output/annual_tif_arcpy"   # 输出 .tif 文件夹路径

NC_VARIABLE    = "pre"                               # NC 内部变量名 (如 "pre", "tmp", "tas"；设为 None 自动取首个非坐标变量)
X_DIMENSION    = "lon"                               # 经度维度名 (如 "lon" 或 "longitude")
Y_DIMENSION    = "lat"                               # 纬度维度名 (如 "lat" 或 "latitude")
TIME_DIMENSION = "time"                              # 时间维度名 (如 "time")

AGG_METHOD     = "SUM"                               # 聚合统计方式: "SUM" (累加), "MEAN" (均值), "MAXIMUM", "MINIMUM", "STD"
SCALE_FACTOR   = 0.1                                 # 乘法缩放因子 (如除以 10 填 0.1；不缩放填 1.0)
ADD_OFFSET     = 0.0                                 # 加法偏移量 (如开尔文转摄氏度填 -273.15；无偏移填 0.0)
# ==========================================================================================


def process_nc_files(
    input_folder: str,
    output_folder: str,
    nc_var: str,
    x_dim: str,
    y_dim: str,
    t_dim: str,
    agg_method: str = "SUM",
    scale_factor: float = 1.0,
    add_offset: float = 0.0,
):
    """遍历目录下所有 NC 文件，按时间步长提取图层并聚合缩放为单波段 GeoTIFF。"""
    if not os.path.exists(input_folder):
        raise FileNotFoundError(f"输入文件夹不存在: {input_folder}")
    os.makedirs(output_folder, exist_ok=True)

    arcpy.env.workspace = input_folder
    arcpy.env.overwriteOutput = True
    arcpy.env.addOutputsToMap = False

    nc_files = arcpy.ListFiles("*.nc") or []
    if not nc_files:
        print(f"在 {input_folder} 中未找到任何 .nc 文件。")
        return

    print(f"共找到 {len(nc_files)} 个 NC 文件 | 聚合方式: {agg_method} | 换算: * {scale_factor} + ({add_offset})")

    for nc_file in nc_files:
        base_name = os.path.splitext(nc_file)[0]
        final_tif = os.path.join(output_folder, f"{base_name}.tif")
        nc_file_path = os.path.join(input_folder, nc_file)
        print(f"\n{'=' * 55}\n正在处理: {nc_file}")

        nc_props = arcpy.NetCDFFileProperties(nc_file_path)
        dims = [nc_props.getDimensions()[i] for i in range(nc_props.getDimensions().__len__())]
        vars_all = [nc_props.getVariables()[i] for i in range(nc_props.getVariables().__len__())]

        active_var = nc_var
        if not active_var:
            active_var = next((v for v in vars_all if v not in dims), vars_all[0])
        print(f"  变量列表: {vars_all} -> 选用变量: {active_var}")

        time_len = nc_props.getDimensionSize(t_dim)
        print(f"  时间维度 ({t_dim}) 步长数: {time_len}")

        temp_layers = []
        step_rasters = []
        try:
            for t_idx in range(time_len):
                time_val = nc_props.getDimensionValue(t_dim, t_idx)
                temp_layer = f"tmp_nc_{t_idx}"
                arcpy.md.MakeNetCDFRasterLayer(
                    in_netCDF_file=nc_file_path,
                    variable=active_var,
                    x_dimension=x_dim,
                    y_dimension=y_dim,
                    out_raster_layer=temp_layer,
                    dimension_values=[[t_dim, time_val]],
                    value_selection_method="BY_VALUE",
                )
                temp_layers.append(temp_layer)
                step_rasters.append(Raster(temp_layer))

            if not step_rasters:
                print(f"  [跳过] {nc_file} 未能成功加载任何时间切片。")
                continue

            agg_ras = CellStatistics(step_rasters, agg_method.upper(), "DATA")
            final_raster = agg_ras * float(scale_factor) + float(add_offset)
            final_raster.save(final_tif)

            min_v = arcpy.management.GetRasterProperties(final_tif, "MINIMUM").getOutput(0)
            max_v = arcpy.management.GetRasterProperties(final_tif, "MAXIMUM").getOutput(0)
            mean_v = arcpy.management.GetRasterProperties(final_tif, "MEAN").getOutput(0)
            print(f"  [保存成功] {final_tif} | 范围: [{min_v}, {max_v}], 均值: {mean_v}")
            del agg_ras, final_raster, step_rasters

        except Exception as e:
            print(f"  [错误] 处理 {nc_file} 失败: {e}")
        finally:
            for lyr in temp_layers:
                if arcpy.Exists(lyr):
                    arcpy.management.Delete(lyr)


if __name__ == "__main__":
    if arcpy.CheckExtension("Spatial") == "Available":
        arcpy.CheckOutExtension("Spatial")
    else:
        raise RuntimeError("Spatial Analyst 扩展模块未授权或不可用。")

    try:
        process_nc_files(
            input_folder=INPUT_FOLDER,
            output_folder=OUTPUT_FOLDER,
            nc_var=NC_VARIABLE,
            x_dim=X_DIMENSION,
            y_dim=Y_DIMENSION,
            t_dim=TIME_DIMENSION,
            agg_method=AGG_METHOD,
            scale_factor=SCALE_FACTOR,
            add_offset=ADD_OFFSET,
        )
    finally:
        arcpy.CheckInExtension("Spatial")
