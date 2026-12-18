# Module 01 · 通用空间统计与面板提取 (`01_general_spatial_stats`)

> 🌐 **Language**: **简体中文** | [**English (`README_EN.md`)**](./README_EN.md)

本模块解决实证研究中最核心的一步：**如何把一张张遥感/气象栅格图（`.tif`）或矢量边界（`.shp`），变成 Stata / R / Python 可以直接回归的面板数据表（`.csv` / `.dbf` / `.dta`）**。

无需打开 ArcGIS 桌面软件逐年手工点击，修改脚本顶部的 `【用户参数配置区】` 即可一键跑完几十年序列。

## 脚本速查与典型场景

| 脚本文件 | 一句话解决的问题 | 典型科研案例 | 输出格式 |
| :--- | :--- | :--- | :--- |
| `zonal_stats_batch_long_panel.py` | 批量计算每个省/市/县/网格在每年的均值、总和或极值（或提取气象站/样本点所在位置的值） | 提取 2000–2023 年全国 2800 个区县的年均 PM2.5 或年降水量长面板表 | `.csv` + `.dbf` |
| `multiband_zonal_stats_long_panel.py` | 当几十年数据被打包在**同一个多波段 `.tif` 文件**里时，免拆分直接逐年提取面板 | GEE 或 ERA5 导出的单文件 43 波段（1980–2022）极端高温指数分区统计 | `.csv` + `.dbf` |
| `zonal_stats_with_resampling.py` | 栅格太粗（如 25km 一格）、区县或网格太细（如 5km）导致大量空白漏值时，先动态加密平滑再统计 | 将 $0.25^\circ$ ERA5 再分析风速数据双线性重采样至 $0.01^\circ$ 后匹配乡镇边界 | `.csv` + `.dbf` |
| `tabulate_class_area_long_panel.py` | 统计每个区县/网格内**各种土地利用类型（耕地、林地、建设用地等）各占多少平方公里** | 基于 CLCD 30m 土地覆被数据，构建 1990–2022 各县耕地与城市扩张面积面板 | `.csv` + `.dbf` |
| `landscan_fishnet_panel_extractor.py` | 双引擎（无 ArcGIS 也能用）极速提取全球人口/GDP/夜间灯光栅格到网格，**直接生成 Stata `.dta`** | 将全球 1km LandScan 人口栅格提取至 $0.1^\circ$ 渔网，直出总人口与人口密度 `.dta` | `.dta` + `.csv` + `.shp` |
| `grid_polygon_dummy_and_area_matrix.py` | 判断每个网格落在哪个省/流域内（生成 `0/1` 虚拟变量表）或计算跨界交集面积 | 为网格面板数据自动生成“所属省份固定效应 Dummy 矩阵”或流域面积权重表 | `.csv` |
| `auto_create_fishnet_utm_wgs84.py` | 给定研究区边界，自动选好最准的投影并生成 $1\text{km} / 5\text{km}$ 或 $0.1^\circ$ 标准网格 | 在中国或某省范围内一键生成严格等边长的 $5\text{km} \times 5\text{km}$ 空间计量标准渔网 | `.shp` |
| `raster_threshold_area_ratio_stats.py` | 统计研究区内每年**超过或低于某个阈值的达标面积与百分比**（自带地球曲率面积校正） | 统计北方干旱区每年降水量 $\ge 400\text{mm}$ 或 NDVI $\ge 0.3$ 的绿洲面积占比变化 | `.csv` |

> 完整的零基础运行步骤、目录摆法与参数修改示例请参见仓库根目录 [`README.md`](../README.md)。
