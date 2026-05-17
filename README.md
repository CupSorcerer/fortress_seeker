# ⛏ 下界要塞搜寻器（Nether Fortress Seeker）

> 查找适合做**凋零骷髅刷怪塔**的下界要塞——自动分析要塞的桥面交叉口数量、面积、群系等关键指标。

## 📖 背景

在 Minecraft 中，下界要塞（Nether Fortress）是获取凋零骷髅头颅的关键结构。但并非所有要塞都适合建造凋零骷髅刷怪塔——只有包含足够多 **`minecraft:nebcr`**（桥面四向交叉口）的要塞才能高效生成凋零骷髅。

本工具提供两种模式来帮助你快速筛选：

| 特性 | 🌱 种子模式 | 📂 Region 扫描模式 |
|------|:-----------:|:------------------:|
| 需要的输入 | 仅世界种子 | 种子 + `.mca` 区域文件 |
| 要塞坐标 | ✅ | ✅ |
| 生物群系 | ❌ | ✅ |
| 交叉口数量 | ❌ | ✅ |
| 包围盒/面积 | ❌ | ✅ |
| 空间布局分析 | ❌ | ✅ |
| 速度 | 极快（纯计算） | 较慢（需解析文件） |

> **简而言之**：种子模式快速定位要塞坐标，Region 模式深入分析要塞是否适合建塔。

## 📸 界面预览

```
┌──────────────────────────────────────────────────────────┐
│  ⛏ 下界要塞寻找器              v1.0 · 种子模式 + Region扫描 │
│──────────────────────────────────────────────────────────│
│ ┌─ 模式 ──────┐  ┌────────────────────────────────────┐ │
│ │ ○ 种子模式   │  │  # │   X   │   Z  │ 距离 │ 面积  │ │
│ │ ● Region扫描 │  │  1 │  120  │ -340 │ 360m │ 90000 │ │
│ └─────────────┘  │  2 │ -240  │  260 │ 354m │ 67600 │ │
│ ┌─ 种子参数 ──┐  └────────────────────────────────────┘ │
│ │ 种子: 2024.. │  ┌─ 📋 选中要塞详情 ──────────────────┐ │
│ │ 版本: [1.21] │  │ 📍 坐标: (120, -340)              │ │
│ └─────────────┘  │ 📐 面积: 90000 方块²               │ │
│ ┌─ 过滤条件 ──┐  │ 🔀 桥面交叉口(nebcr): 3            │ │
│ │ 搜索半径:5000│  │ 🏔️ 生物群系: soul_sand_valley      │ │
│ │ 交叉口布局..│  └────────────────────────────────────┘ │
│ │ [🔍 开始搜索]│                                        │
│ └─────────────┘                                        │
└──────────────────────────────────────────────────────────┘
```

## 🚀 快速启动

### 前置要求

- **Python 3.8+**（需包含 `tkinter`，通常 Python 安装时自带）
- **Windows** 操作系统（GUI 模式；CLI 模式理论上跨平台）

### Windows — 一键启动

```powershell
.\start.bat
```

自动完成：创建虚拟环境 → 安装依赖 → 打开图形界面。

### PowerShell（高级用法）

```powershell
# 图形界面
.\run_fortress_seeker.ps1 -GUI

# CLI 种子查询：python fortress_locator.py <种子> <搜索半径(方块)>
python fortress_locator.py 325799 5000

# CLI Region 扫描
python fortress_seeker.py --version 1.21 --region-dir nether_region_copy --min-area 40000
```

### 手动安装

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python fortress_gui.py
```

## 📁 项目文件

| 文件 | 说明 |
|------|------|
| `fortress_gui.py` | 图形界面 (tkinter)，主入口 |
| `fortress_locator.py` | 种子→要塞位置计算（纯数学，无需文件） |
| `fortress_seeker.py` | CLI .mca 文件扫描引擎 |
| `_query_results.py` | 快速查询脚本（示例/调试用） |
| `run_fortress_seeker.ps1` | PowerShell 启动脚本 |
| `start.bat` | Windows 一键启动 |
| `requirements.txt` | Python 依赖 |
| `nether_region_copy/` | 示例 .mca 区域文件目录 |

## 🔍 过滤条件详解

### 种子模式参数

| 参数 | 默认值 | 说明 |
|------|--------|------|
| 搜索半径 | `5000` | 以原点为中心的搜索半径（方块） |

> 种子模式仅能计算要塞坐标，无法获取面积、群系、交叉口等信息。

### Region 扫描模式参数

| 参数 | CLI 参数 | 默认值 | 说明 |
|------|---------|--------|------|
| 搜索半径 | `--search-radius` | `5000` | 搜索半径（方块） |
| 最小面积 | `--min-area` | `62500` | 要塞包围盒最小投影面积（XZ 平面） |
| 最小边长 | `--min-side` | `0` | 包围盒最小边长（方块） |
| 最少交叉口 | `--required-intersections` | `2` | 最少 `nebcr` 桥面四向交叉口数 |
| 交叉口布局 | `--intersection-shape` | `2x2` | 交叉口空间布局：`2x2`、`2x3`、`auto` |
| 目标群系 | `--target-biome` | `soul_sand_valley` | 筛选特定群系中的要塞 |

### 交叉口布局说明

| 布局 | 含义 |
|------|------|
| `2x2` | 交叉口呈紧凑 2×2 排列（跨度 ≤ 32 方块），最适合紧凑型刷怪塔 |
| `2x3` | 交叉口呈 2×3 排列（跨度 ≤ 51 方块），适合更大规模刷怪塔 |
| `auto` | 自动匹配 2x2 或 2x3 布局 |

> **为什么是 32 和 51？** Minecraft 中 `nebcr` 交叉口的标准尺寸约为 19 方块，2 个紧邻交叉口跨度约 32 方块，3 个方向延伸约 51 方块。

## 🧱 关于 nebcr（桥面四向交叉口）

Minecraft 下界要塞有多种结构构件，其中只有 **`minecraft:nebcr`**（Nether Bridge Cross Road，桥面四向交叉口）能生成凋零骷髅。其他交叉口类型（如 `nescrt`、`neccs`）不会生成凋零骷髅，因此不计入刷怪塔候选。

本工具**仅统计 `nebcr` 类型**的交叉口，确保筛选结果真正适合建造凋零骷髅刷怪塔。

## 📂 如何获取 .mca 文件

Region 扫描模式需要下界的 `.mca` 区域文件。获取步骤：

1. 打开 Minecraft 存档目录：
   - Windows: `%APPDATA%\.minecraft\saves\`
   - macOS: `~/Library/Application Support/minecraft/saves/`
   - Linux: `~/.minecraft/saves/`

2. 进入你的存档文件夹，找到下界维度目录：
   ```
   saves/你的存档名/DIM-1/region/
   ```

3. 将 `DIM-1/region/` 目录下的 `.mca` 文件复制到本项目的 `nether_region_copy/` 目录中。

> ⚠️ `.mca` 文件名格式为 `r.X.Z.mca`，其中 X、Z 是区域坐标（非方块坐标）。每个区域文件覆盖 32×32 个区块。

## ⚙️ 支持的游戏版本

| 版本 | 种子模式 | Region 扫描 |
|------|:-------:|:-----------:|
| 1.16 | ✅ | ⚠️ 未测试 |
| 1.17 | ✅ | ⚠️ 未测试 |
| 1.18+ | ✅ | ✅ |
| 1.19 | ✅ | ✅ |
| 1.20 | ✅ | ✅ |
| 1.21 | ✅ | ✅ |

> Region 扫描模式支持 1.18+ 区块格式（DataVersion 2860+）。1.16-1.17 使用旧格式，可能无法正确解析。

## ❓ 常见问题

### Q: 启动时提示 `ModuleNotFoundError: No module named 'nbtlib'`
运行 `pip install -r requirements.txt` 安装依赖，或使用 `start.bat` 自动安装。

### Q: 启动时提示 `ModuleNotFoundError: No module named 'tkinter'`
tkinter 通常随 Python 自带。如果缺失：
- Windows: 重新运行 Python 安装程序，勾选 "tcl/tk and IDLE"
- Linux: `sudo apt-get install python3-tk`

### Q: Region 扫描找不到要塞？
- 确认 `.mca` 文件路径正确（应是 `DIM-1/region/` 目录，不是 `DIM-1/entities/`）
- 确认 `.mca` 文件非空（文件大小 > 0）
- 尝试放宽过滤条件（降低最小面积、最少交叉口数）

### Q: 种子模式和 Region 扫描结果不一致？
种子模式计算的是**要塞可能生成的位置**，Region 扫描解析的是**实际已生成的要塞**。两者结果应一致，但种子模式下无法获取面积、群系等详细信息。

### Q: 支持基岩版吗？
不支持。本工具基于 Java 版的结构生成算法和 NBT 格式。

## 📜 许可证

本项目仅供学习和个人使用。
