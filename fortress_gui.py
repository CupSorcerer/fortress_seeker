"""
fortress_gui.py — 下界要塞寻找器 图形界面

提供双模式查询:
  [种子模式] 仅靠种子计算要塞位置 (无需 .mca 文件)
  [Region模式] 扫描 .mca 文件获取详细信息 (生物群系、交叉口、大小)
"""

import math
import os
import threading
import tkinter as tk
from tkinter import ttk, filedialog, scrolledtext
from typing import List, Dict, Any, Optional

# ── 导入核心模块 ──
try:
    from fortress_locator import get_fortress_blocks, SUPPORTED_VERSIONS
    LOCATOR_AVAILABLE = True
except ImportError:
    LOCATOR_AVAILABLE = False
    SUPPORTED_VERSIONS = ['1.16', '1.17', '1.18', '1.19', '1.20', '1.21']

try:
    from fortress_seeker import (
        scan_regions_for_fortresses,
        _normalize_biome,
        filter_and_choose,
        bbox_side_ok,
        detect_intersections,
        haversine_dx_dz,
        INTERSECTION_PIECE_IDS,
    )
    SEEKER_AVAILABLE = True
except ImportError as e:
    print(f"警告: 无法加载 fortress_seeker: {e}")
    SEEKER_AVAILABLE = False


# ── 颜色主题 (黑白现代风) ──
THEME = {
    'bg': '#ffffff',
    'fg': '#1a1a2e',
    'accent': '#2d3436',
    'accent_hover': '#555b6e',
    'accent_fg': '#ffffff',
    'success': '#00b894',
    'error': '#d63031',
    'warning': '#636e72',
    'select_bg': '#dfe6e9',
    'frame_bg': '#f5f6fa',
    'frame_border': '#e0e0e0',
    'entry_bg': '#f8f9fa',
    'entry_fg': '#2d3436',
    'button_bg': '#edf2f7',
    'button_fg': '#2d3436',
    'button_hover': '#d5dde8',
    'sidebar_bg': '#fafbfc',
    'table_heading': '#f5f6fa',
    'table_row_even': '#ffffff',
    'table_row_odd': '#f8f9fa',
}


class RoundedButton(tk.Canvas):
    """用 Canvas 绘制的圆角按钮，支持悬停高亮。"""

    def __init__(self, master, text='', command=None, width=120, height=36,
                 radius=10, bg=None, fg=None, hover_bg=None, font=None,
                 state='normal', **kwargs):
        # 尝试继承父容器背景色
        parent_bg = '#f5f6fa'
        try:
            parent_bg = master.cget('bg') or parent_bg
        except Exception:
            pass
        super().__init__(master, width=width, height=height,
                         highlightthickness=0, bg=parent_bg, **kwargs)
        self.command = command
        self.bg = bg or THEME['accent']
        self.fg = fg or THEME['accent_fg']
        self.hover_bg = hover_bg or THEME['accent_hover']
        self.text = text
        self.radius = radius
        self.font = font or ('Segoe UI', 10, 'bold')
        self._state = state

        self._draw(self.bg if state == 'normal' else '#b2bec3')
        self.bind('<ButtonPress-1>', self._on_press)
        self.bind('<ButtonRelease-1>', self._on_release)
        self.bind('<Enter>', self._on_enter)
        self.bind('<Leave>', self._on_leave)

    def _draw(self, color):
        self.delete('all')
        w, h = int(self.cget('width')), int(self.cget('height'))
        r = self.radius
        self.create_arc(0, 0, r * 2, r * 2, start=90, extent=90, fill=color, outline='')
        self.create_arc(w - r * 2, 0, w, r * 2, start=0, extent=90, fill=color, outline='')
        self.create_arc(0, h - r * 2, r * 2, h, start=180, extent=90, fill=color, outline='')
        self.create_arc(w - r * 2, h - r * 2, w, h, start=270, extent=90, fill=color, outline='')
        self.create_rectangle(r, 0, w - r, h, fill=color, outline='')
        self.create_rectangle(0, r, w, h - r, fill=color, outline='')
        self.create_text(w / 2, h / 2, text=self.text, fill=self.fg, font=self.font)

    def _on_enter(self, e):
        if self._state == 'normal':
            self._draw(self.hover_bg)
            self.configure(cursor='hand2')

    def _on_leave(self, e):
        if self._state == 'normal':
            self._draw(self.bg)
            self.configure(cursor='')

    def _on_press(self, e):
        if self._state == 'normal':
            self._draw(THEME['accent'])

    def _on_release(self, e):
        if self._state == 'normal':
            self._draw(self.hover_bg)
            if self.command:
                self.command()

    def set_state(self, state):
        self._state = state
        if state == 'disabled':
            self._draw('#b2bec3')
            self.configure(cursor='')
        else:
            self._draw(self.bg)


class FortressGUI:
    """下界要塞寻找器主界面。

    架构概览:
      - 左侧面板: 模式选择、参数输入、过滤条件
      - 右侧面板: 结果表格 + 选中要塞详情

    数据流:
      用户输入 → _start_search() → 后台线程 _do_search()
        → 种子模式: _search_by_seed() 调用 fortress_locator
        → Region模式: _scan_region() 调用 fortress_seeker
      → _display_results() 更新表格 → _on_select() 显示详情

    线程安全: 搜索在 daemon 线程中执行，通过 root.after() 更新 UI。
    """

    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("下界要塞寻找器 — Nether Fortress Seeker")
        self.root.geometry("1100x780")
        self.root.configure(bg=THEME['bg'])

        # 全局默认字体
        self._font_base = ('Segoe UI', 10)
        self._font_title = ('Segoe UI', 18, 'bold')
        self._font_subtitle = ('Segoe UI', 9)
        self._font_mono = ('Consolas', 10)

        # 设置 ttk 样式
        self._setup_styles()

        # 状态
        self.results: List[Dict[str, Any]] = []
        self.region_dir: Optional[str] = None
        self.cancelled = False

        # 构建界面
        self._build_ui()

    def _setup_styles(self):
        style = ttk.Style()
        style.theme_use('clam')

        # ── 全局白色主题 ──
        style.configure('.', font=self._font_base, background=THEME['bg'],
                       foreground=THEME['fg'], fieldbackground=THEME['bg'])

        # Frame / LabelFrame
        style.configure('Card.TFrame', background=THEME['frame_bg'],
                        relief='flat', borderwidth=0)
        style.configure('Card.TLabelframe', background=THEME['frame_bg'],
                        foreground=THEME['fg'], relief='flat', borderwidth=0)
        style.configure('Card.TLabelframe.Label', background=THEME['frame_bg'],
                        foreground=THEME['fg'], font=('Segoe UI', 9, 'bold'))

        # Labels
        style.configure('Custom.TLabel', background=THEME['bg'],
                       foreground=THEME['fg'], font=self._font_base)
        style.configure('Title.TLabel', background=THEME['bg'],
                       foreground=THEME['fg'], font=self._font_title)
        style.configure('Heading.TLabel', background=THEME['frame_bg'],
                       foreground=THEME['accent'], font=('Segoe UI', 10, 'bold'))

        # Entry
        style.configure('Custom.TEntry', background=THEME['entry_bg'],
                       foreground=THEME['entry_fg'], fieldbackground=THEME['entry_bg'],
                       insertcolor=THEME['entry_fg'], borderwidth=1,
                       relief='solid', padding=(6, 4))
        style.map('Custom.TEntry',
                  fieldbackground=[('focus', '#ffffff')],
                  bordercolor=[('focus', THEME['accent'])])

        # Combobox
        style.configure('Custom.TCombobox', background=THEME['entry_bg'],
                       foreground=THEME['entry_fg'], fieldbackground=THEME['entry_bg'],
                       arrowcolor=THEME['fg'], borderwidth=1, relief='solid',
                       padding=(6, 4))

        # Radiobutton
        style.configure('Custom.TRadiobutton', background=THEME['frame_bg'],
                       foreground=THEME['fg'], font=self._font_base,
                       indicatorrelief='flat')
        style.map('Custom.TRadiobutton',
                  background=[('active', THEME['button_hover'])])

        # Treeview (表格)
        style.configure('Treeview',
                       background=THEME['table_row_even'],
                       foreground=THEME['fg'],
                       fieldbackground=THEME['table_row_even'],
                       rowheight=30,
                       font=self._font_base,
                       borderwidth=0)
        style.configure('Treeview.Heading',
                       background=THEME['table_heading'],
                       foreground=THEME['accent'],
                       font=('Segoe UI', 9, 'bold'),
                       relief='flat',
                       borderwidth=0)
        style.map('Treeview.Heading',
                  background=[('active', THEME['button_hover'])])
        style.map('Treeview',
                  background=[('selected', THEME['select_bg'])],
                  foreground=[('selected', THEME['fg'])])

        # 水平分隔线
        style.configure('Separator.TSeparator', background=THEME['frame_border'])

    def _build_ui(self):
        """构建主界面布局：顶部标题栏 + 左侧控制面板 + 右侧结果面板。"""
        # ── 顶部标题栏 ──
        header = tk.Frame(self.root, bg=THEME['bg'])
        header.pack(fill='x', padx=20, pady=(16, 6))

        tk.Label(header, text="⛏ 下界要塞寻找器", font=self._font_title,
                bg=THEME['bg'], fg=THEME['fg']).pack(side='left')

        tk.Label(header, text=f"v1.0 · 种子模式 + Region扫描",
                font=self._font_subtitle,
                bg=THEME['bg'], fg=THEME['warning']).pack(side='right', anchor='s')

        # 分隔线
        sep = tk.Frame(self.root, height=1, bg=THEME['frame_border'])
        sep.pack(fill='x', padx=20)

        # ── 主内容区域 ──
        main_frame = tk.Frame(self.root, bg=THEME['bg'])
        main_frame.pack(fill='both', expand=True, padx=20, pady=10)

        # 左侧: 参数面板 (使用固定宽度 Frame)
        left_frame = tk.Frame(main_frame, bg=THEME['frame_bg'],
                              highlightthickness=1, highlightcolor=THEME['frame_border'])
        left_frame.pack(side='left', fill='y', padx=(0, 12))
        left_frame.pack_propagate(False)
        left_frame.configure(width=260)

        # 左侧内边距容器
        left_inner = tk.Frame(left_frame, bg=THEME['frame_bg'])
        left_inner.pack(fill='both', expand=True, padx=10, pady=10)
        self._build_control_panel(left_inner)

        # 右侧: 结果显示
        right_frame = tk.Frame(main_frame, bg=THEME['frame_bg'],
                               highlightthickness=1, highlightcolor=THEME['frame_border'])
        right_frame.pack(side='right', fill='both', expand=True)
        right_inner = tk.Frame(right_frame, bg=THEME['frame_bg'])
        right_inner.pack(fill='both', expand=True, padx=10, pady=10)
        self._build_results_panel(right_inner)

    def _build_control_panel(self, parent):
        """构建左侧控制面板：模式选择、种子参数、原点坐标、Region目录、过滤条件、搜索按钮。"""
        # ── 辅助函数：创建带标题的卡片 ──
        def make_card(parent, title):
            card = tk.Frame(parent, bg='#ffffff',
                           highlightthickness=1, highlightcolor=THEME['frame_border'])
            card.pack(fill='x', pady=(0, 8))
            card_inner = tk.Frame(card, bg='#ffffff')
            card_inner.pack(fill='x', padx=10, pady=(8, 10))
            tk.Label(card_inner, text=title, font=('Segoe UI', 9, 'bold'),
                    bg='#ffffff', fg=THEME['accent']).pack(anchor='w', pady=(0, 6))
            return card_inner

        # ── 模式选择 ──
        card_mode = make_card(parent, "模 式")
        self.mode_var = tk.StringVar(value='seed')
        for val, txt in [('seed', '🌱 种子模式（无需文件）'),
                         ('region', '📂 Region扫描（分析.mca）')]:
            rb = tk.Radiobutton(card_mode, text=txt, variable=self.mode_var,
                               value=val, command=self._on_mode_change,
                               bg='#ffffff', fg=THEME['fg'],
                               selectcolor='#ffffff',
                               activebackground='#ffffff',
                               font=self._font_base,
                               padx=0, pady=1,
                               highlightthickness=0)
            rb.pack(anchor='w')

        # ── 种子参数 ──
        card_seed = make_card(parent, "种 子 参 数")
        self.seed_frame = card_seed

        row_seed = tk.Frame(card_seed, bg='#ffffff')
        row_seed.pack(fill='x', pady=2)
        tk.Label(row_seed, text="种子", width=6, anchor='w',
                bg='#ffffff', fg=THEME['fg'], font=self._font_base).pack(side='left')
        self.seed_entry = tk.Entry(row_seed, font=self._font_base,
                                   bg=THEME['entry_bg'], fg=THEME['entry_fg'],
                                   relief='solid', borderwidth=1,
                                   highlightthickness=1, highlightcolor=THEME['frame_border'],
                                   insertbackground=THEME['entry_fg'])
        self.seed_entry.insert(0, "20241029")
        self.seed_entry.pack(side='right', fill='x', expand=True, padx=(6, 0), ipady=4)

        row_ver = tk.Frame(card_seed, bg='#ffffff')
        row_ver.pack(fill='x', pady=2)
        tk.Label(row_ver, text="版本", width=6, anchor='w',
                bg='#ffffff', fg=THEME['fg'], font=self._font_base).pack(side='left')
        self.version_combo = ttk.Combobox(row_ver, values=SUPPORTED_VERSIONS,
                                          state='readonly', width=10,
                                          style='Custom.TCombobox')
        self.version_combo.set('1.21')
        self.version_combo.pack(side='right', padx=(6, 0))

        # ── 原点坐标 ──
        card_origin = make_card(parent, "原 点 坐 标")
        row_o = tk.Frame(card_origin, bg='#ffffff')
        row_o.pack(fill='x', pady=2)
        for label, attr in [('X', 'ox_entry'), ('Z', 'oz_entry')]:
            tk.Label(row_o, text=label, width=3, anchor='w',
                    bg='#ffffff', fg=THEME['fg'], font=self._font_base).pack(side='left')
            entry = tk.Entry(row_o, width=10, font=self._font_base,
                            bg=THEME['entry_bg'], fg=THEME['entry_fg'],
                            relief='solid', borderwidth=1,
                            highlightthickness=1, highlightcolor=THEME['frame_border'],
                            insertbackground=THEME['entry_fg'])
            entry.insert(0, "0")
            entry.pack(side='left', padx=(4, 12), ipady=4)
            setattr(self, attr, entry)

        # ── Region 目录 ──
        card_region = make_card(parent, "Region 目录")
        self.region_frame = card_region
        row_r = tk.Frame(card_region, bg='#ffffff')
        row_r.pack(fill='x')
        self.region_path = tk.StringVar(value="nether_region_copy")
        region_entry = tk.Entry(row_r, textvariable=self.region_path,
                                font=self._font_base,
                                bg=THEME['entry_bg'], fg=THEME['entry_fg'],
                                relief='solid', borderwidth=1,
                                highlightthickness=1, highlightcolor=THEME['frame_border'],
                                insertbackground=THEME['entry_fg'])
        region_entry.pack(side='left', fill='x', expand=True, ipady=4)
        RoundedButton(row_r, text='浏览', width=60, height=30, radius=8,
                      bg=THEME['button_bg'], fg=THEME['button_fg'],
                      hover_bg=THEME['button_hover'],
                      command=self._browse_region).pack(side='right', padx=(6, 0))

        self.region_frame.pack_forget()  # 默认隐藏

        # ── 过滤条件 ──
        card_filter = make_card(parent, "过 滤 条 件")

        self.filter_params = {}
        params = [
            ('搜索半径', 'radius', 5000, True),
            ('最小面积', 'min_area', 40000, False),
            ('最小边长', 'min_side', 200, False),
            ('最少交叉口(nebcr)', 'min_intersections', 2, False),
        ]
        for label, key, default, always_applicable in params:
            row = tk.Frame(card_filter, bg='#ffffff')
            row.pack(fill='x', pady=2)

            lbl = tk.Label(row, text=label, width=18, anchor='w',
                          bg='#ffffff', fg=THEME['fg'], font=self._font_base)
            lbl.pack(side='left')

            var = tk.StringVar(value=str(default))
            entry = tk.Entry(row, textvariable=var, width=8, font=self._font_base,
                            bg=THEME['entry_bg'], fg=THEME['entry_fg'],
                            relief='solid', borderwidth=1,
                            highlightthickness=1, highlightcolor=THEME['frame_border'],
                            insertbackground=THEME['entry_fg'])
            entry.pack(side='right', ipady=3)

            # "不适用" 标注
            note = tk.Label(row, text='(不适用)',
                           bg='#ffffff', fg=THEME['warning'],
                           font=('Segoe UI', 8))
            note.pack_forget()

            self.filter_params[key] = var
            self.filter_params[key + '_lbl'] = lbl
            self.filter_params[key + '_note'] = note

        # 交叉口布局
        row_shape = tk.Frame(card_filter, bg='#ffffff')
        row_shape.pack(fill='x', pady=2)
        tk.Label(row_shape, text="交叉口布局", width=12, anchor='w',
                bg='#ffffff', fg=THEME['fg'], font=self._font_base).pack(side='left')
        self.shape_var = tk.StringVar(value='2x2')
        shape_frame = tk.Frame(row_shape, bg='#ffffff')
        shape_frame.pack(side='right')
        for shape in ['2x2', '2x3', 'auto']:
            rb = tk.Radiobutton(shape_frame, text=shape,
                               variable=self.shape_var, value=shape,
                               bg='#ffffff', fg=THEME['fg'],
                               selectcolor='#ffffff',
                               activebackground='#ffffff',
                               font=self._font_base,
                               highlightthickness=0)
            rb.pack(side='left', padx=2)

        # ── 按钮区域 ──
        btn_frame = tk.Frame(parent, bg=THEME['frame_bg'])
        btn_frame.pack(fill='x', pady=(4, 0))

        self.search_btn = RoundedButton(btn_frame, text='🔍  开始搜索',
                                        width=220, height=40, radius=12,
                                        command=self._start_search)
        self.search_btn.pack(fill='x', pady=(0, 6))

        self.cancel_btn = RoundedButton(btn_frame, text='取消',
                                        width=220, height=34, radius=10,
                                        bg=THEME['button_bg'], fg=THEME['button_fg'],
                                        hover_bg=THEME['button_hover'],
                                        command=self._cancel_search,
                                        state='disabled')
        self.cancel_btn.pack(fill='x')

    def _build_results_panel(self, parent):
        # ── 状态栏 ──
        self.status_var = tk.StringVar(value="就绪。输入种子并点击搜索。")
        status_bar = tk.Label(parent, textvariable=self.status_var,
                             bg=THEME['frame_bg'], fg=THEME['warning'],
                             font=('Segoe UI', 9), anchor='w')
        status_bar.pack(fill='x', pady=(0, 6))

        # ── 结果表格 ──
        columns = ('#', 'X', 'Z', '距离(m)', '面积', '尺寸', '交叉口', '群系', '来源')
        self.tree = ttk.Treeview(parent, columns=columns, show='headings',
                                 selectmode='browse', height=14)
        col_widths = [36, 75, 75, 85, 75, 80, 65, 120, 90]
        for col, w in zip(columns, col_widths):
            self.tree.heading(col, text=col)
            self.tree.column(col, width=w, anchor='center')

        vsb = ttk.Scrollbar(parent, orient='vertical', command=self.tree.yview)
        self.tree.configure(yscrollcommand=vsb.set)
        self.tree.pack(fill='both', expand=True)
        vsb.pack(side='right', fill='y')

        self.tree.bind('<<TreeviewSelect>>', self._on_select)

        # 空白占位
        sep2 = tk.Frame(parent, height=6, bg=THEME['frame_bg'])
        sep2.pack(fill='x')

        # ── 详情面板 ──
        detail_frame = tk.Frame(parent, bg='#ffffff',
                               highlightthickness=1, highlightcolor=THEME['frame_border'])
        detail_frame.pack(fill='both', expand=True)

        # 详情标题
        tk.Label(detail_frame, text="📋 选中要塞详情",
                font=('Segoe UI', 9, 'bold'),
                bg='#ffffff', fg=THEME['accent']).pack(anchor='w', padx=8, pady=(6, 2))

        self.detail_text = scrolledtext.ScrolledText(
            detail_frame, height=8, wrap='word',
            bg='#ffffff', fg=THEME['fg'],
            insertbackground=THEME['fg'],
            font=self._font_mono, relief='flat', borderwidth=0)
        self.detail_text.pack(fill='both', expand=True, padx=8, pady=(0, 8))
        self.detail_text.insert('1.0', "选择结果查看详情...")
        self.detail_text.configure(state='disabled')

    def _on_mode_change(self):
        """切换种子/Region模式 — 更新过滤条件的可用性"""
        if self.mode_var.get() == 'seed':
            self.region_frame.pack_forget()
            self.seed_frame.pack(fill='x', pady=2)
            self.filter_params['radius'].set('5000')
            for key in ['min_area', 'min_side', 'min_intersections']:
                self.filter_params[key + '_lbl'].configure(fg=THEME['warning'])
                self.filter_params[key + '_note'].pack(side='right', padx=(3, 0))
        else:
            self.seed_frame.pack_forget()
            self.region_frame.pack(fill='x', pady=2)
            self.filter_params['radius'].set('30000')
            for key in ['min_area', 'min_side', 'min_intersections']:
                self.filter_params[key + '_lbl'].configure(fg=THEME['fg'])
                self.filter_params[key + '_note'].pack_forget()

    def _browse_region(self):
        d = filedialog.askdirectory(title="选择 world_nether/region 目录")
        if d:
            self.region_path.set(d)

    def _start_search(self):
        """启动搜索 (在新线程中)"""
        self.cancelled = False
        self.search_btn.set_state('disabled')
        self.cancel_btn.set_state('normal')
        self.status_var.set("正在搜索...")
        self.results = []
        for row in self.tree.get_children():
            self.tree.delete(row)

        threading.Thread(target=self._do_search, daemon=True).start()

    def _cancel_search(self):
        self.cancelled = True
        self.status_var.set("搜索已取消")

    def _do_search(self):
        """执行搜索（后台线程）"""
        try:
            seed_str = self.seed_entry.get().strip()
            seed = int(seed_str) if seed_str else 0
        except ValueError:
            self.root.after(0, lambda: self._search_done("错误：种子必须为整数"))
            return

        try:
            ox = int(self.ox_entry.get().strip() or '0')
            oz = int(self.oz_entry.get().strip() or '0')
        except ValueError:
            self.root.after(0, lambda: self._search_done("错误：坐标必须为整数"))
            return

        try:
            radius = int(self.filter_params['radius'].get())
            # 种子模式下：面积、边长、交叉口不可计算，不用于过滤
            mode = self.mode_var.get()
            if mode == 'seed':
                min_area, min_side, min_inters = 0, 0, 0
            else:
                min_area = int(self.filter_params['min_area'].get())
                min_side = int(self.filter_params['min_side'].get())
                min_inters = int(self.filter_params['min_intersections'].get())
        except ValueError:
            self.root.after(0, lambda: self._search_done("错误：过滤参数必须为整数"))
            return

        shape = self.shape_var.get()

        if mode == 'seed':
            results = self._search_by_seed(seed, ox, oz, radius, min_area,
                                           min_side, min_inters, shape)
        else:
            results = self._scan_region(ox, oz, radius, min_area,
                                        min_side, min_inters, shape)

        if self.cancelled:
            self.root.after(0, lambda: self._search_done("已取消"))
            return

        self.results = results
        self.root.after(0, lambda: self._display_results(results))

    def _search_by_seed(self, seed, ox, oz, radius, min_area, min_side,
                        min_inters, shape):
        """种子模式：仅计算位置，无尺寸/群系/交叉口信息。"""
        self.root.after(0, lambda: self.status_var.set(
            f"种子 {seed}: 计算半径 {radius} 内的要塞位置... "
            "(种子模式只能获取坐标)"))

        if not LOCATOR_AVAILABLE:
            self.root.after(0, lambda: self._search_done("错误: fortress_locator 不可用"))
            return []

        positions = get_fortress_blocks(seed, ox, oz, radius)
        results = []
        for i, (bx, bz, dist) in enumerate(positions):
            if self.cancelled:
                return results[:1]  # signal for cancel check
            if i % 20 == 0:
                self.root.after(0, lambda i=i, t=len(positions): self.status_var.set(
                    f"计算中... {i}/{t} 个要塞"))
            # 种子模式没有生物群系和交叉口信息，标注不可用
            results.append({
                'x': bx, 'z': bz, 'distance': dist,
                'area': None, 'span_x': None, 'span_z': None,
                'intersection_count': None,
                'total_pieces': None,
                'biome': '（种子模式不可知）',
                'source': '种子计算',
                'seed': seed,
                'bounding_box': {},
            })

        # 种子模式: 按距离排序
        results.sort(key=lambda r: r['distance'])
        return results[:50]  # 最多50个

    def _scan_region(self, ox, oz, radius, min_area, min_side,
                     min_inters, shape):
        """Region 扫描模式"""
        rdir = self.region_path.get().strip()
        if not rdir or not os.path.isdir(rdir):
            msg = f"Region 目录不存在: {rdir}"
            self.root.after(0, lambda: self._search_done(msg))
            return []

        self.root.after(0, lambda: self.status_var.set(
            f"扫描 {rdir} 中的 .mca 文件..."))

        if not SEEKER_AVAILABLE:
            self.root.after(0, lambda: self._search_done("错误: fortress_seeker 不可用"))
            return []

        candidates = scan_regions_for_fortresses(rdir, self.version_combo.get())
        if self.cancelled:
            return []  # signal

        # 过滤
        filtered = []
        for c in candidates:
            if c.get('area', 0) < min_area:
                continue
            bb = c.get('bounding_box', {})
            sx = abs(bb.get('maxX', 0) - bb.get('minX', 0))
            sz = abs(bb.get('maxZ', 0) - bb.get('minZ', 0))
            if sx < min_side or sz < min_side:
                continue
            if c.get('intersection_count', 0) < min_inters:
                continue

            c['distance'] = haversine_dx_dz(ox, oz, c['x'], c['z'])
            filtered.append(c)

        filtered.sort(key=lambda x: x['distance'])
        return filtered[:100]  # 最多100个

    def _display_results(self, results: List[Dict[str, Any]]):
        """在表格中显示结果"""
        for row in self.tree.get_children():
            self.tree.delete(row)

        if not results:
            self._search_done("未找到符合条件的要塞")
            return

        mode = self.mode_var.get()
        is_seed = (mode == 'seed')

        for i, r in enumerate(results):
            bb = r.get('bounding_box', {})

            if is_seed:
                # 种子模式：面积、尺寸、交叉口、群系不可知
                area_str = '-'
                size_str = '-'
                inter_str = '-'
            else:
                area_val = r.get('area')
                area_str = str(area_val) if area_val else '-'
                sx = abs(bb.get('maxX', 0) - bb.get('minX', 0))
                sz = abs(bb.get('maxZ', 0) - bb.get('minZ', 0))
                size_str = f"{sx}×{sz}" if (sx and sz) else '-'
                inter_val = r.get('intersection_count')
                inter_str = str(inter_val) if inter_val is not None else '-'

            biome = r.get('biome', '?')
            if biome.startswith('minecraft:'):
                biome = biome[10:]

            tags = (
                i + 1,
                r.get('x', '?'),
                r.get('z', '?'),
                f"{r.get('distance', 0):.0f}",
                area_str,
                size_str,
                inter_str,
                biome,
                r.get('source', r.get('region_file', 'region')),
            )

            self.tree.insert('', 'end', values=tags)

        msg = f"找到 {len(results)} 个要塞"
        if is_seed:
            msg += "（种子模式：坐标均已列出，面积/尺寸/交叉口需在游戏中实地查看）"
        self._search_done(msg)

    def _search_done(self, message: str):
        self.search_btn.set_state('normal')
        self.cancel_btn.set_state('disabled')
        self.status_var.set(message)

    def _on_select(self, event):
        """选中行时显示详情"""
        sel = self.tree.selection()
        if not sel or not self.results:
            return

        idx = self.tree.index(sel[0])
        if idx >= len(self.results):
            return

        r = self.results[idx]
        is_seed = (self.mode_var.get() == 'seed')
        self.detail_text.configure(state='normal')
        self.detail_text.delete('1.0', tk.END)

        def v(val, unit=''):
            """显示值，None 显示 '-'"""
            if val is None:
                return '-'
            return f"{val}{unit}"

        lines = [
            f"📍 坐标: ({v(r.get('x'))}, {v(r.get('z'))})",
            f"📏 距离原点: {r.get('distance', 0):.0f} m",
        ]

        if is_seed:
            lines.append("━━━━━━━━━━━━━━━━━━━━━━━")
            lines.append("⚠️  种子模式仅能获取要塞坐标")
            lines.append("面积、群系、交叉口数量等详细信息")
            lines.append("需要 .mca 文件进行 Region 扫描。")
            lines.append("━━━━━━━━━━━━━━━━━━━━━━━")
            lines.append(f"📐 面积: -")
            lines.append(f"🔀 桥面交叉口(nebcr): -")
            lines.append(f"🏔️ 生物群系: -")
        else:
            lines.append(f"📐 面积: {v(r.get('area'))} 方块²")
            bb = r.get('bounding_box', {})
            if bb and bb.get('minX') is not None:
                sx = abs(bb.get('maxX', 0) - bb.get('minX', 0))
                sz = abs(bb.get('maxZ', 0) - bb.get('minZ', 0))
                lines.append(
                    f"📦 包围盒: X[{bb['minX']}..{bb['maxX']}] "
                    f"Z[{bb['minZ']}..{bb['maxZ']}]")
                lines.append(f"    尺寸: {sx} × {sz}")
            lines.append(
                f"🔀 桥面交叉口(nebcr): {v(r.get('intersection_count'))}")
            lines.append(f"🏔️ 生物群系: {r.get('biome', '?')}")

        lines.append(f"📄 来源: {r.get('source', r.get('region_file', 'region'))}")

        if not is_seed:
            # Region 模式：显示交叉口详情
            intersections = r.get('intersections', [])
            if intersections:
                lines.append(f"\n--- 交叉口详情 ---")
                for i, inter in enumerate(intersections[:10]):
                    bb2 = inter.get('BB', [])
                    if len(bb2) >= 6:
                        cx = (bb2[0] + bb2[3]) / 2
                        cz = (bb2[2] + bb2[5]) / 2
                        lines.append(f"  #{i+1}: {inter['type']} 中心=({cx:.0f},{cz:.0f})")
                    else:
                        lines.append(f"  #{i+1}: {inter['type']}")
                if len(intersections) > 10:
                    lines.append(f"  ... 还有 {len(intersections)-10} 个")

            # 交叉口布局分析
            if len(intersections) >= 2:
                pts = []
                for inter in intersections:
                    bb2 = inter.get('BB', [])
                    if len(bb2) >= 6:
                        pts.append(((bb2[0] + bb2[3]) / 2, (bb2[2] + bb2[5]) / 2))
                if pts:
                    xs = [p[0] for p in pts]
                    zs = [p[1] for p in pts]
                    lines.append(f"\n--- 空间布局 ---")
                    lines.append(f"  横跨: X {min(xs):.0f}..{max(xs):.0f} "
                                f"(跨度{max(xs)-min(xs):.0f})")
                    lines.append(f"  纵跨: Z {min(zs):.0f}..{max(zs):.0f} "
                                f"(跨度{max(zs)-min(zs):.0f})")

        # 种子模式提示
        if is_seed:
            seed = r.get('seed', self.seed_entry.get().strip())
            lines.append(f"\n💡 在游戏中使用:")
            lines.append(f"   /locate structure minecraft:fortress")
            lines.append(f"   或在种子 {seed} 的世界中前往此坐标")
            lines.append(f"\n💡 使用 Region 扫描模式可获得要塞详情")

        self.detail_text.insert('1.0', '\n'.join(lines))
        self.detail_text.configure(state='disabled')


def main():
    root = tk.Tk()
    try:
        # 尝试设置高 DPI 支持
        try:
            from ctypes import windll
            windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass
    except Exception:
        pass
    app = FortressGUI(root)
    root.mainloop()


if __name__ == '__main__':
    main()
