<div align="center">

# 🌍 ArcPy-GeoSpatial-Core

**🌐 Language / 语言切换**: **简体中文** | [**English Version (`README_EN.md`)**](./README_EN.md)


**把复杂的 GIS 空间分析变成“改三行路径、按一下回车”的经济学与环境科学面板数据流水线**

[![Python](https://img.shields.io/badge/Python-3.9%2B-1e3a5f?logo=python&logoColor=white)](https://www.python.org/)
[![ArcGIS Pro](https://img.shields.io/badge/ArcGIS_Pro-2.8%20%7C%203.x-0f766e?logo=arcgis&logoColor=white)](https://pro.arcgis.com/)
[![Open Source Engines](https://img.shields.io/badge/Pure_Python_Fallback-xarray_%7C_rasterio_%7C_GDAL-0284c7)]()
[![Stata & R Ready](https://img.shields.io/badge/Output-CSV_%7C_Stata_.dta_%7C_DBF_%7C_GeoTIFF-d97706)]()
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](./LICENSE)

[为什么需要这个库](#-为什么需要这个库) •
[零基础 5 分钟上手](#-零基础-5-分钟上手无需打开-arcgis-界面) •
[按科研问题找脚本](#-场景速查字典遇到什么问题跑哪个脚本) •
[26 个脚本全集与实例](#-26-个脚本实战指南场景--用法--输出) •
[常见问题避坑](#-新手常见问题与避坑指南-faq)

</div>

---

## 💡 为什么需要这个库？

做空间计量经济学、环境地理学、区域经济或生态遥感实证研究时，你手里通常有两类原始数据：
- **栅格图像**（`.tif` / `.nc` / `.hdf`）：比如逐年降水量、气温、夜间灯光、NDVI 植被指数、30米土地利用、人口分布网格；
- **矢量图形**（`.shp`）：比如全国省市县边界、企业/村庄经纬度坐标点、高速公路网、政策试点区多边形。

而你的回归软件（**Stata / R / Python**）只需要一张**干净的面板表格**（每一行是 `地区ID + 年份 + 指标数值`）。如果用传统 GIS 桌面软件手工点鼠标：
1. **重复劳动极重**：20 年 × 12 个月 = 240 张图，每张图手动做投影、裁剪、分区统计、表转 Excel，点错一次就要重来；
2. **容易踩进计量陷阱**：用经纬度直接算面积导致高纬度地区面积严重膨胀；直接求省界距离导致落在省内的点距离全变成 `0`；C 盘不知不觉被几十 GB 临时缓存塞爆死机。

**`ArcPy-GeoSpatial-Core` 把最常用的 26 个空间数据处理算子做成了“傻瓜式配置模板”**：
- **零 GIS 软件操作经验友好**：你**不需要**打开复杂的 ArcGIS 地图界面去点工具箱，只需在记事本或 VS Code 里改好脚本最顶部的文件夹路径，双击或一行命令就能跑完几十年数据；
- **直接吐出实证面板长表**：默认输出带 UTF-8 BOM 的 `.csv`（Excel 双击不乱码，Stata `import delimited` 直接读）、`.dbf` 甚至原生 Stata `.dta`；
- **内置纯开源免安装通道**：核心的 NetCDF 气象转 TIF、全球栅格提取至渔网脚本内置了 `xarray / rasterio / GDAL` 纯开源引擎——**就算电脑没装 ArcGIS 也能直接跑**；
- **全程防爆 C 盘与地球曲率保护**：自动重定向临时缓存目录，自动识别经纬度并切换等面积投影（Albers / 当地最佳 UTM）或椭球测地线（Geodesic）算法。

---

## 🚀 零基础 5 分钟上手（无需打开 ArcGIS 界面）

哪怕你以前从未用过 ArcGIS 或没写过 Python 代码，只需按下面 **3 步**操作即可运行本仓库中的任何一个脚本。

### 第一步：确认你的 Python 运行环境（二选一）

#### 方案 A：电脑上装有 ArcGIS Pro（推荐，可运行全部 26 个脚本）
ArcGIS Pro 安装时已经自带了一个配好所有空间库的专用 Python，**千万不要自己去重装 Python**，直接调用它即可：
1. 按键盘 `Win` 键，在开始菜单找到 **ArcGIS** 文件夹，点击打开 **`Python Command Prompt`**（Python 命令提示符）；
2. *(或者在 VS Code / PyCharm 中，将右下角 Python 解释器路径选为：`C:\Program Files\ArcGIS\Pro\bin\Python\envs\arcgispro-py3\python.exe`)*。

#### 方案 B：电脑没装 ArcGIS（纯开源轻量化运行）
如果你只需要处理气象 `.nc` 数据或把全球栅格（人口/夜光/GDP）提取到网格，用 Anaconda / Miniconda 一行命令配好开源环境即可：
```bash
conda create -n geo_core python=3.10 xarray rasterio geopandas netcdf4 gdal pandas numpy pyproj -c conda-forge -y
conda activate geo_core
```

### 第二步：按标准摆放你的数据文件夹

把本仓库下载解压后，在仓库根目录下新建一个 `data` 文件夹（仓库自带的 `.gitignore` 已经保护了 `data/`，不用担心把几个 G 的数据误传到网上）：

```text
ArcPy-GeoSpatial-Core/
├── data/
│   ├── input/               👈 把你的原始数据（.tif / .nc / .shp）放进这里
│   ├── output/              👈 不用建，脚本运行后会自动把结果表格（.csv / .dta / .tif）生成到这里
│   └── scratch/             👈 脚本运行时的临时草稿箱（放在空间大的 D盘/E盘，跑完自动清空，绝不占 C 盘）
├── 01_general_spatial_stats/
├── 02_raster_remote_sensing/
└── 03_distance_buffer_network/
```

> ⚠️ **Shapefile 新手必读提示**：GIS 里的矢量文件（`.shp`）不是单个文件，它是一组同名文件（至少包含 `.shp`、`.shx`、`.dbf`、`.prj` 四个后缀）。复制移动数据时，**必须把同名的这几个文件一起放进同一个文件夹**，只拷一个 `.shp` 是读不出来的！

### 第三步：只改脚本最顶部的“配置区”，然后运行！

用任意文本编辑器（VS Code / Notepad++ / 记事本）打开你需要的脚本，**你只需要看最前排的 `【用户参数配置区】`**，后面的核心算法代码一行都不用动：

```python
# ==================== 【用户参数配置区】（修改此处即可直接复用） ====================
IN_TIF_FOLDER    = r"./data/input/annual_rain"              # 1. 改成你存放栅格图的文件夹路径
OUT_DBF_FOLDER   = r"./data/output/county_rain_panel"       # 2. 改成你想保存结果表格的路径

ZONE_TASKS = [
    # (你的区县/网格 shp 路径, 里面代表地区唯一编码的列名, 输出结果文件名)
    (r"./data/input/county_2022.shp", "PAC", "county_rain_2000_2023.dbf"),
]
STATS_TYPE       = "MEAN"   # 求均值填 "MEAN"，求总和（如总人口/总灯光）填 "SUM"
# ====================================================================================
```

> 💡 **Windows 路径小贴士**：填写电脑绝对路径时，请保留引号前面的字母 `r`（例如 `r"D:\我的课题\降水数据"`），这样斜杠 `\` 就不会报错。

保存文件后，在第一步打开的终端窗口里输入两行命令即可开跑：
```bash
cd D:\你的路径\ArcPy-GeoSpatial-Core
python 01_general_spatial_stats/zonal_stats_batch_long_panel.py
```
喝杯咖啡回来，`data/output/` 目录下就已经躺着可以直接导入 Stata 的 `county_rain_2000_2023.csv` 长面板表了！

---

## 🧭 场景速查字典：遇到什么问题，跑哪个脚本？

不知道该选哪个脚本？直接对照你的科研需求查找：

| 我手头有什么数据 & 我想得到什么结果？ | 直接用这个脚本 | 所在目录 |
| :--- | :--- | :---: |
| 有逐年/逐月 `.tif`（气温/降水/PM2.5/夜光），想算**每个省/市/县/网格的均值或总和面板表** | `zonal_stats_batch_long_panel.py` | `01` |
| 几十年数据全压在**同一个多波段 `.tif`** 里，想直接算出每个地区的逐年面板表 | `multiband_zonal_stats_long_panel.py` | `01` |
| 气象栅格格子太大（如 25km），小县城或 5km 网格算出来全是空值，想**先加密平滑再统计** | `zonal_stats_with_resampling.py` | `01` |
| 有土地利用分类图（如耕地=1, 林地=2...），想算**每个县每年各类土地各有多少平方公里** | `tabulate_class_area_long_panel.py` | `01` |
| 有全球人口/GDP/夜光栅格，想极速提取到网格并**直接生成 Stata `.dta` 长面板和宽表** | `landscan_fishnet_panel_extractor.py` | `01` |
| 想把研究区划成整整齐齐的 **$5\text{km} \times 5\text{km}$ 或 $0.1^\circ \times 0.1^\circ$ 渔网格网** | `auto_create_fishnet_utm_wgs84.py` | `01` |
| 想知道每个网格属于哪个省/哪个流域，生成 **`0/1` 虚拟变量矩阵或交集面积矩阵** | `grid_polygon_dummy_and_area_matrix.py` | `01` |
| 想统计研究区里每年**降水量 $\ge 400\text{mm}$ 或温度 $>35^\circ\text{C}$ 的达标面积和占比** | `raster_threshold_area_ratio_stats.py` | `01` |
| 下载了气象 `.nc` 文件（逐月），想**不用 ArcGIS** 直接按年累加/求平均转成 `.tif` | `nc_monthly_to_annual_xarray.py` | `02` |
| 下载了单个几十 GB 的超长年份 `.nc`（如 1951–2024），想**只切出 2014–2022 逐月 `.tif`** | `nc_subset_clean_nodata_gdal.py` | `02` |
| 下载了几千个 NASA MODIS `.hdf` 遥感包，想**批量抽取出里面的 NDVI/EVI 波段转 `.tif`** | `hdf_subdataset_to_tif_batch.py` | `02` |
| 从 GEE 云端导出大区域被切成了好几块（Tile 1, Tile 2），想**按同名波段无缝拼成一张图** | `multiband_tiles_merge_by_bandname.py` | `02` |
| 手头有一堆分省/分幅的 `.tif` 瓦片文件夹，想**批量无缝拼接（镶嵌）成全国一张图** | `batch_mosaic_rasters_hierarchy.py` | `02` |
| 有逐月 NDVI/气象 `.tif`，想一键合成**年均值、年最大值、4–10月生长季均值和变异系数 CV** | `ndvi_gimms_clean_and_composite.py` | `02` |
| 有逐日气温 `.nc`，想算农业经济学常用的 **$\ge 10^\circ\text{C}$ 活动积温（GDD）和初日/终日** | `gdd_active_accumulated_temp_calculator.py` | `02` |
| 只有几百个气象站点的观测表格点，想**批量做反距离插值（IDW）铺满整个研究区** | `point_fields_batch_idw_interpolation.py` | `02` |
| 有 10 万个企业/村庄坐标点，想算它们每年**距离最近耕地/水体/森林/城市边缘多少公里** | `point_to_target_raster_tiered_distance.py` | `03` |
| 做**边界断点回归（Spatial RDD）**，想算样本点到**省界/国界分界线**的最短公里数 | `point_to_polygon_border_geodesic_dist.py` | `03` |
| 想算每个网格或企业到**最近（第1近）和次近（第2近）高铁站/开发区**的距离及对应编号 | `kth_nearest_neighbor_dist_table.py` | `03` |
| 做**空间 DID**，想围绕试点区生成 10km/30km 缓冲带，并**剥离两个试点缓冲区重叠的污染样本** | `buffer_overlap_modes_generator.py` | `03` |
| 想找**每个县周边 50km 内有哪些邻居县**导出 Excel，或查缓冲区里落入了哪些目标点 | `adjacent_units_and_buffer_points_lookup.py` | `03` |
| 做空间计量（SAR/SDM/SLX），想按**邻居距离倒数加权（$1/d$）计算空间滞后解释变量 $W X_{it}$** | `spatial_lag_idw_neighbor_panel.py` | `03` |
| 有历年公路/铁路/河流线 `.shp`，想算**每个县每年的总里程（km）和路网密度（$\text{km}/\text{km}^2$）** | `county_road_network_length_density.py` | `03` |

---

## 📖 26 个脚本实战指南（场景 + 用法 + 输出）

下面按三大模块逐一给出每个脚本的**真实科研案例、核心参数改法与输出结果样式**。

---

### 📦 模块 01：通用空间统计与面板提取 (`01_general_spatial_stats/`)

#### `01-1` `zonal_stats_batch_long_panel.py` — 单波段时序栅格批量分区统计 / 点值提取（主力首选）
- **🎯 应用场景举例**：你有 `rain_2000.tif` ~ `rain_2023.tif` 共 24 张全国年降水量栅格图，还有一份全国区县边界 `county.shp`（唯一编码列叫 `PAC`）和一份气象站点 `stations.shp`（站点号列叫 `st_id`），想一次性算出所有区县和站点 24 年的降水量面板表。
- **🛠️ 怎么修改使用**：
  1. `IN_TIF_FOLDER = r"./data/input/rain_tifs"`（指向放 `.tif` 的文件夹）；
  2. `ZONE_TASKS = [(r"./data/input/county.shp", "PAC", "county_rain.dbf"), (r"./data/input/stations.shp", "st_id", "station_rain.dbf")]`（自动识别面和点，一次跑完多套尺度）；
  3. `STATS_TYPE = "MEAN"`（降水/气温/NDVI 填 `"MEAN"`；总灯光/总产量填 `"SUM"`）。若存在面积很小的微型区县，保持默认 `OVERSAMPLE_RATIO = 10.0` 自动细分像元防漏值。
- **📄 输出结果**：同时生成 `.dbf` 与可直接用 Excel / Stata 打开的 `county_rain.csv`，列结构为 `FILE_ID (2000), PAC (110101), MEAN (642.35)`。

#### `01-2` `multiband_zonal_stats_long_panel.py` — 多波段堆栈 TIF 免拆分直接提取长面板
- **🎯 应用场景举例**：从 Google Earth Engine 或 ERA5 下载了一张名叫 `ERA5_TXx_1980_2022.tif` 的单文件，里面包含 43 个波段（Band 1 是 1980 年最高温，Band 43 是 2022 年最高温）。不用先把它拆成 43 张图，直接在内存里一步提取出全国各省 43 年的长面板。
- **🛠️ 怎么修改使用**：设置 `IN_MULTIBAND_TIF` 路径，填好 `VARIABLE_NAME = "TXx"`、`START_YEAR = 1980`、`YEAR_STEP = 1`（如果文件自带语义波段名，也可设 `USE_REAL_BAND_NAME = True`）。
- **📄 输出结果**：长面板 `.csv` 与 `.dbf`，列结构为 `Band_Year (TXx_1980), number (101), MEAN (36.42)`。

#### `01-3` `zonal_stats_with_resampling.py` — 粗栅格动态加密重采样后再分区统计
- **🎯 应用场景举例**：全球气候模式或早期再分析数据分辨率只有 $0.25^\circ$（约 25km 一个大格子），而你的研究单元是 $5\text{km}$ 网格或乡镇边界。直接统计会导致大量小网格因为没压住大格子中心而全部缺失（Missing）。本脚本在循环内把每期粗图动态双线性插值到 $0.01^\circ$（约 1km），统计完当场删除临时图不占硬盘。
- **🛠️ 怎么修改使用**：设置 `TARGET_CELL_SIZE = 0.01`（目标精细度数或米数），连续变量设 `RESAMPLE_METHOD = "BILINEAR"`（分类图设 `"NEAREST"`）。
- **📄 输出结果**：无漏值的完整长面板 `.csv` 与 `.dbf`。

#### `01-4` `tabulate_class_area_long_panel.py` — 土地利用/分类栅格等面积投影与分类面积面板
- **🎯 应用场景举例**：手头有武汉大学 CLCD 1990–2022 年 30m 土地覆被分类栅格（`1`=耕地，`2`=森林，`4`=草地，`8`=不透水建设用地），想精确算出每个县每年每种地类各有多少平方公里。**哪怕你的原图是经纬度，脚本也会自动转成 Albers 等面积投影再算面积，杜绝经纬度直接算面积的严重失真。**
- **🛠️ 怎么修改使用**：填入 `IN_TIF_FOLDER`、`IN_ZONE_DATA`（必须为多边形 `.shp`）与 `ZONE_FIELD`（如 `"PAC"`）。
- **📄 输出结果**：仅保留非零面积的长面板 `.csv` 与 `.dbf`，含 `FILE_ID (2020), PAC, CLASS_VAL (1), AREA_M2, AREA_KM2`。

#### `01-5` `landscan_fishnet_panel_extractor.py` — 全球/区域大尺度栅格双引擎提取直出 Stata `.dta`
- **🎯 应用场景举例**：想把 2000–2023 年全球 1km LandScan 人口栅格（或网格化 GDP、VIIRS 夜间灯光栅格）提取到 $0.1^\circ$ 渔网格网中，同时得到格网总人口、像元均值和每平方公里人口密度（按 WGS84 椭球真实面积核算），并直接拿到带变量标签的 Stata `.dta` 文件去 `merge`。
- **🛠️ 怎么修改使用**：
  - 装了 ArcGIS Pro 会自动走首年预栅格化加速引擎（25 年提取提速 10 倍）；**没装 ArcGIS 会自动切换 `geopandas + rasterio` 引擎直接跑**；
  - 提取人口设 `FILE_GLOB_PATTERN = "landscan-global-*.tif"`、`VAR_SHORT_PREFIX = "pop"`；提取 GDP 仅需改成 `"GDP_*.tif"` 与 `"gdp"`。
- **📄 输出结果**：一键生成 4 份文件：`*_long.dta`（Stata 14+ 原生面板表）、`*_long.csv`、`*_wide.csv`（宽表）及挂载历年属性的 `.shp`。

#### `01-6` `grid_polygon_dummy_and_area_matrix.py` — 网格与政区 `0/1` 虚拟变量矩阵 & 交集面积矩阵
- **🎯 应用场景举例**：在网格尺度做回归时，审稿人要求控制“省份×年份固定效应”或按网格在各流域内的面积加权。本脚本自动判断每个网格跟哪些省份/流域相交。
- **🛠️ 怎么修改使用**：设置 `GRID_SHP`（网格）与 `POLYGON_SHP`（省份/流域），`RUN_MODE` 选 `"DUMMY"`（输出相交为 `1`、不相交为 `0` 的虚拟变量表）、`"AREA"`（输出每个网格落在各省内的精确平方公里数）或 `"BOTH"`（两张表一起出）。不在任何多边形内的边缘网格也会自动补 `0` 保留。
- **📄 输出结果**：以网格 ID 为行、政区代码为列的标准化矩阵 `.csv`。

#### `01-7` `auto_create_fishnet_utm_wgs84.py` — 自适应 UTM / WGS84 标准渔网生成器
- **🎯 应用场景举例**：想给京津冀、黄土高原或某个国家画一套 $5\text{km} \times 5\text{km}$ 的正方形网格，但不知道当地该选第几号 UTM 投影分带。
- **🛠️ 怎么修改使用**：填入研究区边界 `TEMPLATE_SHP`，想要 5 公里网格就填 `GRID_SIZE = 5000`、`GRID_UNIT = "m"`（脚本自动根据中心经纬度推算最佳 UTM 分带）；想要 $0.25^\circ$ 经纬度网格就填 `GRID_SIZE = 0.25`、`GRID_UNIT = "degree"`。设 `CLIP_TO_BOUNDARY = True` 可自动裁掉研究区外面的空白格子。
- **📄 输出结果**：带标准空间参考和连续 `grid_id` 编号的多边形渔网 `.shp`。

#### `01-8` `raster_threshold_area_ratio_stats.py` — 连续栅格阈值达标面积与占比极速统计
- **🎯 应用场景举例**：想看研究区里每年降水量 $\ge 400\text{mm}$（半湿润线）的面积占总面积百分之多少，或者每年夏季最高温 $> 35^\circ\text{C}$ 的高温暴露国土面积变化趋势。
- **🛠️ 怎么修改使用**：设置 `TIF_FOLDER`、研究区掩膜 `MASK_SHP_PATH`（不裁剪填 `None`）、`THRESHOLD = 400.0` 以及比较符号 `COMPARE_OP = ">="`（支持 `>=`, `>`, `<=`, `<`）。脚本自动识别投影米制或按中心纬度余弦修正经纬度球面面积。
- **📄 输出结果**：汇总表 `.csv`，含每年达标面积（$\text{km}^2$）、未达标面积、有效总面积及达标百分比。

---

### 🛰️ 模块 02：栅格与气象遥感预处理 (`02_raster_remote_sensing/`)

#### `02-1` `nc_monthly_to_annual_xarray.py` — 免 ArcGIS！纯开源月度/日度 `.nc` 转年度 `.tif`
- **🎯 应用场景举例**：从国家青藏高原科学数据中心或 Peng et al. 下载了中国 1km 逐月降水量 `.nc` 文件（每年 1 个 `.nc`，内含 12 个月，原始数值单位为 `0.1 mm`），想在普通笔记本或 Linux 服务器上批量转成年度总降水量（单位 `mm`）的 `.tif` 图。
- **🛠️ 怎么修改使用**：设 `VAR_NAME = "pre"`、`AGG_METHOD = "sum"`（若处理气温求年均温则改 `"mean"`）、`SCALE_FACTOR = 0.1`（若开尔文温度转摄氏度则设 `SCALE_FACTOR = 1.0, ADD_OFFSET = -273.15`）。脚本会自动检查南北纬顺序防止导出的地图上下颠倒。
- **📄 输出结果**：带 LZW 无损压缩的年度标准 WGS84 GeoTIFF（`.tif`）。

#### `02-2` `nc_monthly_to_annual_arcpy.py` — ArcGIS 原生多维引擎 `.nc` 聚合转年度 `.tif`
- **🎯 应用场景举例**：部分气象机构的 `.nc` 文件带有特殊投影或非标准维度属性，用 ArcGIS Pro 原生多维图层逐月读取累加/求平均并输出极值质检报告。
- **🛠️ 怎么修改使用**：配置 `NC_VARIABLE`、`X_DIMENSION`/`Y_DIMENSION`、`AGG_METHOD`（`"SUM"` 或 `"MEAN"`）及 `SCALE_FACTOR`。
- **📄 输出结果**：年度单波段 `.tif`，并在终端打印每年的最小值、最大值和均值供肉眼核验量纲是否正确。

#### `02-3` `nc_subset_clean_nodata_gdal.py` — 免 ArcGIS！超长时序单文件 `.nc` 按年份切片转逐月 `.tif`
- **🎯 应用场景举例**：下载了 CMFD 或 CRU 单个文件囊括 1951–2024 年全部月份的超大 `.nc` 文件，而你的面板回归只需要 2014–2022 年的逐月数据，且需要把海洋或境外填充值 `_FillValue` 干净地设为 `NoData`。
- **🛠️ 怎么修改使用**：填好 `NC_FILE`、`VAR_NAME`，设置 `START_YEAR = 2014`、`END_YEAR = 2022`。
- **📄 输出结果**：`201401` ~ `202212` 共 108 张干净的逐月 `.tif` 栅格。

#### `02-4` `hdf_subdataset_to_tif_batch.py` — MODIS `.hdf` 遥感影像防报错批量提取转 `.tif`
- **🎯 应用场景举例**：从 NASA 下载了几千景 MODIS 植被或地表温度 `.hdf` 文件，直接用常规工具转格式经常因为内部子数据集名字带空格（如 `250m 16 days EVI`）而报错中断。
- **🛠️ 怎么修改使用**：填入 `INPUT_FOLDER` 和 `OUTPUT_FOLDER`，通过 `SUBDATASET_INDEX = 0`（取第 1 个波段层）或 `SUBDATASET_KEYWORD = "EVI"`（按名字关键词自动匹配）指定提取层。中途断电重跑会自动跳过已转换文件（`SKIP_EXISTING = True`）。
- **📄 输出结果**：与原 `.hdf` 同名的单波段 `.tif` 序列。

#### `02-5` `multiband_split_by_name_or_year.py` — 多波段堆栈 `.tif` 按年份或波段名拆分为单张图
- **🎯 应用场景举例**：合作者发来一张合并好的 20 波段 `.tif`，你想把它拆成一年一张单独的 `.tif` 方便放进地图出图或做其他运算。
- **🛠️ 怎么修改使用**：
  - 若波段名叫 `Band_1, Band_2...`：设 `SPLIT_MODE = "BY_YEAR"`、`START_YEAR = 2000`、`YEAR_STEP = 1`、`OUTPUT_PREFIX = "LUCC_"`；
  - 若文件内部自带真实波段名（如 `wheat_area, corn_area`）：设 `SPLIT_MODE = "BY_BANDNAME"`，脚本会自动按波段名建子文件夹归类导出。
- **📄 输出结果**：拆分后的单波段 `.tif` 文件集合。

#### `02-6` `multiband_tiles_merge_by_bandname.py` — GEE 大区域分块导出堆栈按同名波段无缝拼接
- **🎯 应用场景举例**：在 Google Earth Engine 导出全国或全球高分辨率多波段影像时，超过体积上限被 GEE 自动切成了 `Stack_00001.tif`、`Stack_00002.tif` 等多块。本脚本自动扫描所有分块内部波段，把同一月份/年份的分块配对拼成完整大图，并自动忽略边缘 `NaN`。
- **🛠️ 怎么修改使用**：把分块 `.tif` 全放进 `INPUT_TILES_DIR`，直接运行即可。
- **📄 输出结果**：按波段名排列的完整研究区单波段 `.tif` 序列。

#### `02-7` `batch_mosaic_rasters_hierarchy.py` — 单层/双层文件夹分幅瓦片动态位深批量镶嵌
- **🎯 应用场景举例**：下载了按年份文件夹存放的全国分幅遥感瓦片（例如 `2020/` 文件夹里有 40 张分块 `.tif`），或者按 `年份/指标名/` 双层目录存放的全球物候分幅图，需要批量合并成每年一张完整图。脚本自动探测原图是整型还是 32 位浮点型，绝不损失小数精度。
- **🛠️ 怎么修改使用**：单层子目录选 `DIRECTORY_MODE = "SINGLE_LEVEL"`；`年份/指标` 双层子目录选 `"TWO_LEVEL"`。若想顺手把背景 `0` 值挖空设为透明 `NoData`，设 `SET_NODATA_VALUE = 0`。
- **📄 输出结果**：每个子目录拼接完成的单幅 `.tif`。

#### `02-8` `ndvi_gimms_clean_and_composite.py` — 遥感植被指数清洗、MVC 月合成与通用年/生长季/CV 合成器
- **🎯 应用场景举例**：
  - **场景 A**：手头有每月两期（半月/16天）的原始 NDVI（`.nc4` 或带 `65535` 背景值的 `.tif`），想先用国际标准的“最大值合成法（MVC）”去除云层遮挡合成逐月 NDVI；
  - **场景 B（通用任意月度数据）**：手头已有任意逐月栅格（如 `NDVI_2015_01.tif` ~ `NDVI_2015_12.tif`），想一键算出每年的**全年均值、全年最大值、4–10月生长季均值（`GS_Mean`）以及年内波动变异系数（`CV = 标准差 / 均值`）**。
- **🛠️ 怎么修改使用**：通过 `RUN_STAGE` 选择运行阶段；若已有月度 `.tif`，直接设 `RUN_STAGE = "STAGE_2_COMPOSITE"` 并按需调整 `GROWING_SEASON_MONTHS = [4, 5, 6, 7, 8, 9, 10]`。
- **📄 输出结果**：自动在输出目录下分门别类建好 `Annual_Mean/`、`Annual_Max/`、`Growing_Season_Mean/`、`Annual_CV/` 等子文件夹并输出年度 `.tif`。

#### `02-9` `gdd_active_accumulated_temp_calculator.py` — 逐日气温活动积温（GDD）与界限温度物候期引擎
- **🎯 应用场景举例**：气候经济学与农业地理经典指标——输入每天 1 个 `.nc` 的逐日平均气温数据，采用农气标准 **5 日滑动平均**，一次性算出每年稳定通过 $\ge 10^\circ\text{C}$（或 $\ge 0^\circ\text{C}$ / $\ge 35^\circ\text{C}$ 热浪）的**活动积温总和、初日（第几天入春）、终日、持续天数及最长连续活跃天数**。
- **🛠️ 怎么修改使用**：设置 `MAIN_NC_FOLDER`、务必将 `SCRATCH_FOLDER` 指向空间充裕的非 C 盘目录，设置阈值 `THRESH_TEMP = 10.0`、窗口 `SMOOTH_WINDOW = 5` 及起止年份（若原数据是开尔文温度 K，设 `TEMP_OFFSET = -273.15`）。
- **📄 输出结果**：每年输出 6 张指标 `.tif`（`gdd_sum_YYYY.tif`, `first_doy_YYYY.tif`, `last_doy_YYYY.tif`, `span_days_YYYY.tif`, `max_consec_YYYY.tif`, `start_max_YYYY.tif`）。

#### `02-10` `raster_nodata_conditional_mask_clean.py` — 标准栅格清洗三件套（裁黑边 / 二值化 / 像素严格对齐）
- **🎯 应用场景举例**：
  - 模式 `A_TRIM_AND_SCALE`：把栅格里的 `-32768` 异常值清成透明 `NoData`、除以 `10` 还原真实单位，并裁掉四周大片空白黑边；
  - 模式 `B_BINARY_RECLASS`：把所有大于 `0` 的水体或夜光像元统一变成 `1`、其余变成 `0`（制作二值掩膜图）；
  - 模式 `C_STRICT_ALIGN`：做栅格相减或叠加前，把两套分辨率/行列号微差几个像素的栅格，按一张基准底图强制做到 **100% 像素级严丝合缝对齐**。
- **🛠️ 怎么修改使用**：修改 `CLEAN_MODE` 切换上述三种模式并填写对应小节的 2–3 个参数。
- **📄 输出结果**：清洗或配准对齐后的标准 `.tif` 序列。

#### `02-11` `point_fields_batch_idw_interpolation.py` — 观测站点多指标批量反距离权重插值（IDW）
- **🎯 应用场景举例**：你把全国 600 个气象站 2015–2022 年的“年均风速”做成了点矢量 `wind_stations.shp`（里面有 `ws2015, ws2016 ... ws2022` 共 8 列数值，同时还有 `lon, lat, station_id` 列），想一键插值出 8 张覆盖全国研究区范围的连续风速栅格图。
- **🛠️ 怎么修改使用**：设置站点 `POINT_SHP`、研究区边界 `BOUNDARY_SHP` 和网格大小 `CELL_SIZE`。脚本内置了 `EXCLUDE_FIELDS` 黑名单保护，**会自动跳过经纬度、ID 和年份列**，绝不会误把经度插值成地图；也可在 `TARGET_FIELDS` 中直接点名要插值的列。
- **📄 输出结果**：以各指标字段名命名的连续插值栅格（如 `ws2015.tif` ~ `ws2022.tif`）。

---

### 📏 模块 03：空间距离、缓冲区与网络计算 (`03_distance_buffer_network/`)

#### `03-1` `point_to_target_raster_tiered_distance.py` — 海量点到任意目标地类像元的阶梯加速测距
- **🎯 应用场景举例**：你有 5 万个农村调查户或新建光伏项目坐标点，以及 2014–2022 年全国 30m 土地利用栅格图（已投影为米制，如 Albers），想知道每个点在每一年**距离最近的耕地（或水体、森林、城市建设用地）有多少公里**。如果全图暴力算欧氏距离会卡死十几个小时；本脚本通过“空间聚簇排序 + 0km 秒筛 + 3km→10km→100km→500km 阶梯搜索”提速数十倍。
- **🛠️ 怎么修改使用**：
  1. `RASTER_NAME_TEMPLATE = "CLCD_v01_{year}_albert.tif"`（把文件名里的年份数字换成 `{year}` 占位符）；
  2. `TARGET_PIXEL_VALUES = [1]`（测到耕地填 `[1]`；测到水体填 `[5]`；测到林地或灌木并集可填多个值 `[2, 3]`）。
- **📄 输出结果**：点-年最短距离长面板 `.csv` 与 `.dbf`，列为 `number, year, dist_km`（落在目标地类内部距离精确为 `0.0`）。

#### `03-2` `point_to_polygon_border_geodesic_dist.py` — 样本点到省界/政策边界线的最短测地线距离（Spatial RDD）
- **🎯 应用场景举例**：做**空间断点回归（Spatial RDD）**研究两省交界处的政策差异时，需要算出每个企业或村庄到省界分界线的最短距离。**新手在 GIS 里直接求“点到省多边形的距离”，落在省里面的点算出来距离全都是 `0`！** 本脚本自动先把多边形转成外轮廓边界线，再用地球椭球测地线（`GEODESIC`）算出精确公里数。
- **🛠️ 怎么修改使用**：填入样本点 `POINT_SHP`、边界面 `POLYGON_SHP` 以及新输出文件名 `OUTPUT_POINT_SHP`。
- **📄 输出结果**：附带 `border_km` 精确边界距离字段的新点矢量 `.shp`（其配套 `.dbf` 可直接拖进 Excel 或用 Stata 读取）。

#### `03-3` `kth_nearest_neighbor_dist_table.py` — 到最近、第二近……第 K 近目标设施的距离与归属 ID
- **🎯 应用场景举例**：研究高铁开通或国家级开发区辐射效应时，不仅想知道每个县/网格距离**最近（第 1 近）**开发区的距离和名字，还想知道**次近（第 2 近乃至第 K 近）**开发区的距离以检验竞争或多重辐射效应。
- **🛠️ 怎么修改使用**：设置待测图层 `TARGET_IN_SHP`、基准设施图层 `BASE_IN_SHP`、设施唯一编号列 `BASE_ID_FIELD = "Cluster_ID"`，想要前几近就设 `K_NEIGHBORS = 2`（设为 `3` 就自动算前 3 近）。默认 `DIST_METHOD = "GEODESIC"` 无需操心投影即可算准全国距离。
- **📄 输出结果**：自动在输出 `.shp` 属性表中新增 `Dist_1_km, NearID_1, Dist_2_km, NearID_2 ...` 字段。

#### `03-4` `buffer_overlap_modes_generator.py` — 空间 DID 专用：三态对照组溢出缓冲区生成器
- **🎯 应用场景举例**：做**空间双重差分（Spatial DID）**评估生态保护区或产业园对周边 10km、30km 的溢出效应时，经常遇到两个相邻保护区的 30km 缓冲圈撞在一起重叠了——重叠区到底算谁的溢出？本脚本一次运行自动给你切好 **3 套标准对照组**：
  1. `NoDissolve`：完整保留每个项目各自的缓冲圈；
  2. `StandaloneOnly`：**纯净孤立样本**（凡是跟别人缓冲圈发生一点点重叠的项目直接剔除，审稿人最爱的稳健性检验样本）；
  3. `NoOverlap`：挖掉两两重叠的交叉公共区，只保留干净的不重叠外环。
- **🛠️ 怎么修改使用**：设置处理组图层 `IN_CORE_SHP` 和半径米数列表 `BUFFER_DISTANCES_M = [10000, 30000]`。若想顺便把中间保护区自身面积挖空只留外围圆环，设 `ERASE_CORE_FEATURES = True`。
- **📄 输出结果**：每个半径自动输出上述 3 个 `.shp` 缓冲区文件。

#### `03-5` `adjacent_units_and_buffer_points_lookup.py` — 地理邻近县矩阵导出 & 缓冲区内点位检索三合一
- **🎯 应用场景举例**：
  - 模式 `A_NEIGHBOR_MATRIX`：给定全国区县质心点或行政面，一键找出**每个县周边 50km（或 100km）内有哪些邻居县**，直接导出成 Excel 邻接表；
  - 模式 `B_SPLIT_BUFFERS` + `C_POINTS_IN_BUFFER`：给每个城市单独生成一个 200km 缓冲圈 `.shp`，然后把落入每个城市 200km 圈内的所有污染企业/气象站点全部捞出来汇总成一张 CSV 大表。
- **🛠️ 怎么修改使用**：无需打开任何 ArcGIS 工程，修改顶部 `LOOKUP_MODE` 选择对应模式并填好输入路径与缓冲半径（如 `"50 Kilometers"`）。
- **📄 输出结果**：邻近配对 `.xlsx` 表（可直接喂给下一个脚本算空间滞后项）或点位归属汇总 `.csv`。

#### `03-6` `spatial_lag_idw_neighbor_panel.py` — 反距离加权空间滞后变量（$W X_{it}$ / $W Y_{it}$）面板计算器
- **🎯 应用场景举例**：做空间计量或溢出效应分析时，需要构造“某县所有邻近县在当年的反距离加权平均 GDP 或政策强度”：
  $$W Y_{it} = \frac{\sum_{j \in N(i), j \neq i} d_{ij}^{-p} \cdot Y_{jt}}{\sum_{j \in N(i), j \neq i} d_{ij}^{-p}}$$
  本脚本读取邻近关系表与各年（或各月）的点数据图层，自动排除该县自身（$j \neq i$ 防自环内生污染），批量算出所有指定变量的空间滞后项。
- **🛠️ 怎么修改使用**：填入邻近表 `NEAR_TABLE_PATH`（支持 `.dbf` 或 `.csv`）、分期点文件夹 `POINTS_FOLDER`，在 `TARGET_COLUMNS` 中写明要算滞后的列名（留空 `[]` 则自动算全部数值指标列），`DISTANCE_POWER = 1.0` 为标准距离倒数 $1/d$（设 `2.0` 则为距离平方倒数 $1/d^2$）。
- **📄 输出结果**：空间滞后面板 `.csv` 与 `.dbf`，含 `PAC, YEAR, MONTH, nb_count, W_指标1, W_指标2...`。

#### `03-7` `county_road_network_length_density.py` — 分区域历年公路/铁路/河网总里程与密度面板核算
- **🎯 应用场景举例**：收集了 2000–2022 年每年的全国高速公路或铁路线矢量（`road_2000.shp` ~ `road_2022.shp`，文件名里只要带有 4 位年份数字即可），想算出每个区县每年的道路总里程（公里）以及道路面积密度（公里/平方公里）。
- **🛠️ 怎么修改使用**：填入线要素文件夹 `LINE_FOLDER`、区县多边形 `ZONE_POLYGON_FC` 及区县编码列 `ZONE_ID_FIELD = "PAC"`。脚本会根据研究区位置自动定制双标准纬线 Albers 等积投影，把跨县道路在县界处精确切断再汇总。
- **📄 输出结果**：长面板 `.csv` 与 `.dbf`，字段为 `PAC, Year, LengthKm (总里程), AreaKm2 (区划面积), DensKm2 (路网密度)`。

---

## ❓ 新手常见问题与避坑指南 (FAQ)

<details>
<summary><b>Q1：生成的 <code>.dbf</code> 或 <code>.csv</code> 怎么导入 Stata 和 R？</b></summary>

- **最推荐直接读 `.csv`**：本库所有脚本导出的 `.csv` 均采用 `utf-8-sig` 编码，Windows Excel 双击打开中文绝不乱码；在 Stata 中一行命令直接导入：
  ```stata
  import delimited "D:/ArcPy-GeoSpatial-Core/data/output/county_rain.csv", clear encoding("utf-8")
  ```
- 若使用 `01-5 landscan_fishnet_panel_extractor.py`，脚本已经直接生成了原生 Stata `.dta` 文件，双击或 `use "xxx_long.dta", clear` 即可直接与你的主回归面板 `merge 1:1 grid_id year using ...`。
</details>

<details>
<summary><b>Q2：运行报错 <code>RuntimeError: Spatial Analyst 扩展模块未授权或不可用</code> 怎么办？</b></summary>

打开一次 ArcGIS Pro 软件界面 -> 点击左上角 **工程 (Project)** -> **许可 (Licensing)** -> 在下方扩展模块列表中确认 **Spatial Analyst** 已勾选启用。启用过一次后即可关掉软件，在命令行里畅通运行。
</details>

<details>
<summary><b>Q3：跑了几百张大图，电脑 C 盘会不会被塞满崩溃？</b></summary>

不会。本仓库中涉及大数据量中间写入的脚本（如逐日积温 `02-9`、阶梯测距 `03-1`、动态重采样 `01-3`、分区统计磁盘模式 `01-1`）全部预设了 `SCRATCH_FOLDER` / `TEMP_WORKSPACE`。只要你把该路径指向剩余空间充足的移动硬盘或 D/E 盘（例如 `r"E:\GIS_Temp"`），所有临时文件都会在外部盘流转并在跑完后自动销毁。
</details>

<details>
<summary><b>Q4：我的栅格文件名叫 <code>China_PM25_V4_2018_annual.tif</code>，脚本怎么知道它是 2018 年？</b></summary>

本库已全面采用正则表达式 `TIME_REGEX = r"((?:19|20)\d{2}(?:\d{2,4})?)"` 自动抓取文件名里的 `19xx` 或 `20xx` 年份（或 `201805` 年月、`20180501` 日期）。只要你的文件名中只有一个年份数字，**无需改任何代码就能自动识别**；如果文件名里同时有两个年份（比如 `1980_2022_mean_2018.tif`），只需把顶部 `TIME_SLICE` 设为对应字符位置（如 `(-8, -4)`）即可精准指定。
</details>

---

## 🗺️ 相关仓库生态 (Ecosystem)

本仓库是模块化地理空间实证工具链的**日常高频通用核心库（Core Engine）**：
- 📦 **`ArcPy-GeoSpatial-Core`（本仓库）**：日常高频使用的空间面板统计（`01`）、遥感气象预处理（`02`）与空间距离/DID缓冲区/空间溢出测度（`03`）；
- 📊 **`GeoSpatial-LUCC-Cloud-Viz`（配套扩展库）**：大尺度土地利用转移矩阵、600 DPI 出版级热力图与 Plotly 多期冲积桑基图（`04`）、Google Earth Engine 云端气候/耕地批量导出（`06`）与批处理工具（`07`）；
- 🔬 **`Thematic-Research-Pipelines`（专题论文复现库）**：多源沙漠光伏空间追踪与板下治沙核算、双底图沙漠化提纯、400mm 等降水线摆动重心迁移、中亚五国断点回归等完整论文级流水线（`05`）。

详细的版本更新与底层泛化改进记录请查阅 [`CHANGELOG.md`](./CHANGELOG.md)。

---

## 📄 开源许可与引用 (License)

本项目基于 [MIT License](./LICENSE) 开源，欢迎任何高校课题组、青年学者与实证研究者自由使用、修改与分发。如果本工具库为你节省了宝贵的科研数据处理时间，欢迎在右上角点亮一颗 **⭐ Star** 收藏备用！
