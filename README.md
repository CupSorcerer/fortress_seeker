# 下界要塞寻找器（Fortress Seeker）

**双模式查询：** 🌱 **种子模式**（仅需种子）+ 📂 **Region扫描**（分析 .mca 文件）

查找适合做**凋零骷髅刷怪塔**的下界要塞——只计 `minecraft:nebcr`（桥面四向交叉口）。

## 🚀 快速启动

### Windows — 双击运行

```powershell
.\start.bat
```
自动创建虚拟环境、安装依赖、打开图形界面。

### PowerShell

```powershell
# 图形界面
.\run_fortress_seeker.ps1 -GUI

# CLI 种子查询
python fortress_locator.py 325799 5000

# CLI Region扫描
python fortress_seeker.py --version 1.21 --region-dir nether_region_copy --min-area 40000
```

## 📁 项目文件

| 文件 | 说明 |
|------|------|
| `fortress_gui.py` | 图形界面 (tkinter) |
| `fortress_locator.py` | 种子→要塞位置计算 |
| `fortress_seeker.py` | CLI .mca 文件扫描 |
| `run_fortress_seeker.ps1` | PowerShell 启动脚本 |
| `start.bat` | Windows 一键启动 |
| `_query_results.py` | 快速查询脚本 |
| `requirements.txt` | Python 依赖 |

## ⚙️ 手动安装

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install nbtlib numpy
python fortress_gui.py
```

## 🔍 过滤条件

| 参数 | 默认值 | 说明 |
|------|--------|------|
| `--min-area` | `40000` | 最小投影面积 |
| `--min-side` | `200` | 包围盒最小边长 |
| `--required-intersections` | `2` | 最少 bridge cross road |
| `--intersection-shape` | `2x2` | 布局: `2x2`, `2x3`, `auto` |

## ⚠️ 说明

只计 `minecraft:nebcr`（Nether Bridge Cross Road）——**唯一适合生成凋零骷髅**的交叉口。
.mca文件在\saves\你的存档名\DIM-1\entities\下，文件名格式为 `r.-X.-Y.mca`，其中 X 和 Y 是坐标。