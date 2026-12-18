#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
================================================================================
Script Name   : spatial_lag_idw_neighbor_panel.py
Category      : 03_distance_buffer_network (空间距离、缓冲区与网络计算)
Universality  : ★★★ 100% 通用级 (已完成文件前缀、目标变量列、ID字段与距离衰减幂参数化泛化)
Summary       : 空间滞后项 / 空间溢出效应反距离加权（IDW Spatial Lag, W*Y）面板构建器。
                读取预先构建的邻近单元关系表（目标单元 ID -> 邻居单元 ID）与多期（月度 YYYYMM
                或年度 YYYY）空间点图层，按各邻居距离倒数的幂 ($1 / d^p$) 计算一个或多个目标
                变量的空间滞后加权均值（自动剔除单元自身 $i=j$ 防止内生自环污染），输出可直接用于
                空间计量回归（SAR / SDM / SLX）的面板 DBF 与 CSV。
                【泛化改进】已将原硬编码的 `pv_YYYYMM.shp`、`PAC/PAC_ADD` 及 `allnum/allarea` 列名
                全部提至顶部配置区，并支持 `TARGET_COLUMNS=[]` 自动识别全部数值变量列。
Dependencies  : ArcGIS Pro Python 3.x (arcpy, pandas, numpy)
Input         : 邻近关系表 (.dbf/.csv) + 分期点要素文件夹 (.shp)
Output        : 空间反距离加权滞后面板表 (.dbf 与 .csv)
================================================================================
"""

import os
import re
from collections import defaultdict
import numpy as np
import pandas as pd
import arcpy

# ==================== 【用户参数配置区】（修改此处即可适配任意空间溢出面板） ====================
NEAR_TABLE_PATH   = r"./data/input/neighbor_pairs.dbf"        # 邻近关系表路径 (支持 .dbf, .csv 或 GDB 表)
NEAR_TARGET_COL   = "PAC"                                     # 邻近表中代表“目标单元 ID”的字段名
NEAR_NEIGHBOR_COL = "PAC_ADD"                                 # 邻近表中代表“邻居单元 ID”的字段名

POINTS_FOLDER     = r"./data/input/period_point_shps"         # 存放各期点要素 (.shp) 的文件夹
FILE_PREFIX       = ""                                        # 点文件名前缀过滤 (如 "pv_"；设为空 "" 则匹配全部 .shp)
PERIOD_REGEX      = r"((?:19|20)\d{2})([01]\d)?"              # 自动识别年度(YYYY)或年月(YYYYMM)的正则表达式

POINT_ID_FIELD    = "PAC"                                     # 点图层中的单元唯一 ID 字段名
# 需要计算空间滞后项的目标数值变量列表；若设为空列表 [] 则自动扫描除 ID/坐标/时间外的全部数值字段
TARGET_COLUMNS    = []
EXCLUDE_AUTO_COLS = {"id", "fid", "oid", "pac", "year", "month", "lon", "lat", "x", "y"}

DISTANCE_POWER    = 1.0                                       # 距离衰减幂指数 p (权重 w_ij = 1 / d_ij^p，标准反距离为 1.0 或 2.0)
EXCLUDE_SELF_LOOP = True                                      # True: 强制排除邻居 ID == 自身 ID 的记录 (空间计量标准规范 w_ii = 0)
OUT_LAG_PREFIX    = "W_"                                      # 输出空间滞后变量列名前缀 (如 W_gdp；设为空 "" 则保持原列名)
OUTPUT_FOLDER     = r"./data/output/spatial_lag_panel"        # 输出目录
OUTPUT_BASENAME   = "spatial_lag_idw_panel"                   # 输出表基础名 (同时生成 .csv 与 .dbf)
# ============================================================================================


def load_neighbor_dict(table_path: str, target_col: str, neighbor_col: str, exclude_self: bool = True) -> dict:
    """读取邻接关系表（兼容 CSV 或 ArcGIS 表），返回 {target_id: [neighbor_id, ...]}。"""
    near_dict = defaultdict(list)
    if table_path.lower().endswith(".csv"):
        df_n = pd.read_csv(table_path)
        for t_id, n_id in zip(df_n[target_col], df_n[neighbor_col]):
            if pd.notna(t_id) and pd.notna(n_id):
                if exclude_self and t_id == n_id:
                    continue
                near_dict[t_id].append(n_id)
    else:
        if not arcpy.Exists(table_path):
            raise FileNotFoundError(f"未找到邻近关系表: {table_path}")
        with arcpy.da.SearchCursor(table_path, [target_col, neighbor_col]) as cursor:
            for t_id, n_id in cursor:
                if t_id is not None and n_id is not None:
                    if exclude_self and t_id == n_id:
                        continue
                    near_dict[t_id].append(n_id)
    return near_dict


def discover_period_shps(folder: str, prefix: str) -> list:
    """扫描点图层并解析年份与月份标签。"""
    matched = []
    for fname in sorted(os.listdir(folder)):
        if not fname.lower().endswith(".shp"):
            continue
        if prefix and not fname.startswith(prefix):
            continue
        fpath = os.path.join(folder, fname)
        m = re.search(PERIOD_REGEX, os.path.splitext(fname)[0])
        yr = int(m.group(1)) if m else 0
        mo = int(m.group(2)) if (m and m.group(2)) else 0
        matched.append((fpath, yr, mo))
    return matched


def main():
    os.makedirs(OUTPUT_FOLDER, exist_ok=True)
    arcpy.env.overwriteOutput = True
    arcpy.env.addOutputsToMap = False

    near_dict = load_neighbor_dict(NEAR_TABLE_PATH, NEAR_TARGET_COL, NEAR_NEIGHBOR_COL, EXCLUDE_SELF_LOOP)
    print(f"成功加载 {len(near_dict):,} 个空间单元的邻接拓扑关系。")

    shp_tasks = discover_period_shps(POINTS_FOLDER, FILE_PREFIX)
    if not shp_tasks:
        raise FileNotFoundError(f"未在 {POINTS_FOLDER} 中找到匹配的 .shp 点图层。")
    print(f"共扫描到 {len(shp_tasks)} 期空间点图层。")

    all_results = []
    final_lag_cols = []

    for shp_path, year, month in shp_tasks:
        fields = arcpy.ListFields(shp_path)
        field_names = [f.name for f in fields]
        if POINT_ID_FIELD not in field_names:
            print(f"  [跳过] {os.path.basename(shp_path)} 中未找到 ID 字段 '{POINT_ID_FIELD}'")
            continue

        if TARGET_COLUMNS:
            avail_cols = [c for c in TARGET_COLUMNS if c in field_names]
        else:
            avail_cols = [
                f.name for f in fields
                if f.type in ("Double", "Single", "Integer", "SmallInteger")
                and f.name.lower() not in EXCLUDE_AUTO_COLS
            ]

        if not avail_cols:
            print(f"  [跳过] {os.path.basename(shp_path)} 无可用数值变量列。")
            continue

        records = []
        search_flds = [POINT_ID_FIELD] + avail_cols + ["SHAPE@X", "SHAPE@Y"]
        with arcpy.da.SearchCursor(shp_path, search_flds) as cur:
            for row in cur:
                rec = {"_ID": row[0], "_X": row[-2], "_Y": row[-1]}
                for idx, col in enumerate(avail_cols, start=1):
                    rec[col] = float(row[idx]) if row[idx] is not None else np.nan
                records.append(rec)

        if not records:
            continue

        df_pt = pd.DataFrame(records).drop_duplicates(subset=["_ID"]).set_index("_ID")
        coords_x = df_pt["_X"].to_dict()
        coords_y = df_pt["_Y"].to_dict()

        processed_cnt = 0
        for target_id, neighbor_ids in near_dict.items():
            if target_id not in coords_x:
                continue
            valid_nbs = [nid for nid in neighbor_ids if nid in coords_x]
            if not valid_nbs:
                continue

            tx, ty = coords_x[target_id], coords_y[target_id]
            nx_arr = np.array([coords_x[nid] for nid in valid_nbs], dtype=np.float64)
            ny_arr = np.array([coords_y[nid] for nid in valid_nbs], dtype=np.float64)
            dists = np.hypot(tx - nx_arr, ty - ny_arr)
            raw_weights = np.where(dists > 0, 1.0 / (dists ** float(DISTANCE_POWER)), 1.0)

            out_row = {
                POINT_ID_FIELD: target_id,
                "YEAR": year,
                "MONTH": month,
                "nb_count": len(valid_nbs),
            }

            nb_sub = df_pt.loc[valid_nbs]
            for col in avail_cols:
                lag_col = f"{OUT_LAG_PREFIX}{col}"[:10]
                if lag_col not in final_lag_cols:
                    final_lag_cols.append(lag_col)
                vals = nb_sub[col].values.astype(np.float64)
                valid_m = np.isfinite(vals)
                if np.any(valid_m) and np.sum(raw_weights[valid_m]) > 0:
                    out_row[lag_col] = float(np.average(vals[valid_m], weights=raw_weights[valid_m]))
                else:
                    out_row[lag_col] = np.nan

            all_results.append(out_row)
            processed_cnt += 1

        print(f"  [完成] {os.path.basename(shp_path)} (年:{year}, 月:{month}) -> 核算单元数: {processed_cnt}")

    if not all_results:
        print("未生成任何空间滞后记录，请核对邻近表与点图层的 ID 编码是否一致。")
        return

    res_df = pd.DataFrame(all_results)
    csv_out = os.path.join(OUTPUT_FOLDER, f"{OUTPUT_BASENAME}.csv")
    res_df.to_csv(csv_out, index=False, encoding="utf-8-sig")
    print(f"\n[CSV 导出成功] {csv_out} (总行数: {len(res_df):,})")

    # 同步写出 ArcGIS DBF 表
    dbf_name = f"{OUTPUT_BASENAME}.dbf"
    dbf_out = os.path.join(OUTPUT_FOLDER, dbf_name)
    if arcpy.Exists(dbf_out):
        arcpy.management.Delete(dbf_out)
    arcpy.management.CreateTable(OUTPUT_FOLDER, dbf_name)

    is_str_id = (res_df[POINT_ID_FIELD].dtype == "object")
    if is_str_id:
        arcpy.management.AddField(dbf_out, POINT_ID_FIELD, "TEXT", field_length=30)
    else:
        arcpy.management.AddField(dbf_out, POINT_ID_FIELD, "LONG")
    arcpy.management.AddField(dbf_out, "YEAR", "SHORT")
    arcpy.management.AddField(dbf_out, "MONTH", "SHORT")
    arcpy.management.AddField(dbf_out, "nb_count", "SHORT")
    for lc in final_lag_cols:
        arcpy.management.AddField(dbf_out, lc, "DOUBLE")

    write_flds = [POINT_ID_FIELD, "YEAR", "MONTH", "nb_count"] + final_lag_cols
    with arcpy.da.InsertCursor(dbf_out, write_flds) as ic:
        for _, r in res_df.iterrows():
            row_vals = [
                str(r[POINT_ID_FIELD]) if is_str_id else int(r[POINT_ID_FIELD]),
                int(r["YEAR"]),
                int(r["MONTH"]),
                int(r["nb_count"]),
            ] + [None if pd.isna(r.get(lc)) else float(r[lc]) for lc in final_lag_cols]
            ic.insertRow(row_vals)

    print(f"[DBF 导出成功] {dbf_out}")


if __name__ == "__main__":
    main()
