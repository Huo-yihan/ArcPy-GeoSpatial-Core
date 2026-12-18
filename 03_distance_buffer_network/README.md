# Module 03 · 空间距离、缓冲区与网络计算 (`03_distance_buffer_network`)

> 🌐 **Language**: **简体中文** | [**English (`README_EN.md`)**](./README_EN.md)

本模块专为**空间因果识别（Spatial DID / Spatial RDD）、经济地理区位测度与空间计量溢出模型（SAR / SDM / SLX）**打造，解决“到某地有多远”、“周边几公里算处理组/溢出带”、“邻居加权变量怎么算”以及“路网河网密度怎么算”四大核心问题。

## 脚本速查与典型场景

| 脚本文件 | 一句话解决的问题 | 典型科研案例 | 输出格式 |
| :--- | :--- | :--- | :--- |
| `point_to_target_raster_tiered_distance.py` | 高速计算成千上万个样本点（企业/村庄/网格）每年到某种地类（耕地/水体/森林/城市）的最短距离 | 计算 10 万家工业企业或光伏电站每年距离最近耕地或水源地像元的公里数 | `.csv` + `.dbf` |
| `point_to_polygon_border_geodesic_dist.py` | 精确计算样本点到**省界/国界/政策区边界线**的最短地球曲面距离（避免落在省内距离变成 0） | 省界断点回归（Spatial RDD）中，计算边界两侧村庄或企业到省界分界线的精确公里数 | `.shp`（带距离列） |
| `kth_nearest_neighbor_dist_table.py` | 同时求出每个样本距离**最近（第 1 近）、第二近……第 K 近**目标设施的距离及该设施编号 | 计算每个网格距离最近和次近高铁站/开发区的距离（km）并记录对应站点 ID | `.shp`（带 K 近邻列） |
| `buffer_overlap_modes_generator.py` | 一键生成 `10km/30km/50km` 缓冲区，并自动切出**保留重叠、纯净无交叉孤立样本、挖除交集净外环**三种对照组 | 空间 DID 评估开发区或生态工程周边 10–30km 溢出效应时，剥离多个项目缓冲区交叉污染 | `.shp`（三套模式） |
| `adjacent_units_and_buffer_points_lookup.py` | 导出“每个县周边 50km 内有哪些邻居县”的对应表，或统计每个缓冲区里落入了多少个目标点 | 生成全国区县 50km 地理邻接矩阵表（Excel），或统计每个城市周边 100km 内的煤矿/电厂清单 | `.xlsx` / `.csv` / `.shp` |
| `spatial_lag_idw_neighbor_panel.py` | 根据邻近关系表，按**距离倒数加权（$1/d^p$，自动排除自身）**批量计算邻居变量的空间滞后项 $W X_{it}$ | 构造邻近区县反距离加权的 GDP、政策强度或污染排放空间溢出面板变量，直接放进回归方程 | `.csv` + `.dbf` |
| `county_road_network_length_density.py` | 把历年公路/铁路/河网线按区县边界精确切分，汇总每个县每年的**总里程（km）与路网密度（$\text{km}/\text{km}^2$）** | 利用 2000–2022 年全国高速公路与国道 Shapefile，构建分县逐年交通基础设施密度面板 | `.csv` + `.dbf` |

> 完整的零基础运行步骤、目录摆法与参数修改示例请参见仓库根目录 [`README.md`](../README.md)。
