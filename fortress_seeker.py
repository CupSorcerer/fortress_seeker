#!/usr/bin/env python3
"""
fortress_seeker.py — Minecraft 下界要塞寻找器

直接解析 world_nether/region/*.mca 文件，查找符合条件的下界要塞。
支持 1.18+ 区块格式（DataVersion 2860+），从 NBT 数据中提取要塞结构、
包围盒、交叉口数量及所在群系。

用法：
  python fortress_seeker.py --version 1.21 --seed 20241029 \\
      --origin-x 0 --origin-z 0 --region-dir nether_region_copy \\
      --min-side 250 --required-intersections 3 --intersection-shape 2x3
"""

import argparse
import io
import json
import math
import os
import struct
import sys
import zlib
from typing import List, Dict, Any, Optional, Tuple

import nbtlib


def parse_args():
    p = argparse.ArgumentParser(
        description='Minecraft 下界要塞寻找器 — 从 world_nether/region/*.mca 扫描要塞')
    p.add_argument('--version', default='1.21', help='Minecraft version (e.g. 1.21)')
    p.add_argument('--seed', default='0', help='World seed (for reference only when using --region-dir)')
    p.add_argument('--origin-x', type=int, default=0, help='Origin X coordinate')
    p.add_argument('--origin-z', type=int, default=0, help='Origin Z coordinate')
    p.add_argument('--target-biome', type=str, default='soul_sand_valley',
                   help='Target biome to filter fortresses')
    p.add_argument('--search-radius', type=int, default=5000)
    p.add_argument('--min-area', type=int, default=250 * 250)
    p.add_argument('--min-side', type=int, default=0,
                   help='Minimum side length of bounding box')
    p.add_argument('--required-intersections', type=int, default=2,
                   help='Number of intersections required')
    p.add_argument('--intersection-shape', choices=['2x2', '2x3', 'auto'], default='2x2',
                   help='Required spatial arrangement of intersections')
    p.add_argument('--simulate', action='store_true')
    p.add_argument('--finder-cmd', default='java -jar structure-finder.jar')
    p.add_argument('--region-dir', default=None,
                   help='Path to world_nether/region directory containing .mca files to scan')
    return p.parse_args()


def haversine_dx_dz(x1: int, z1: int, x2: int, z2: int) -> float:
    return math.hypot(x2-x1, z2-z1)


def simulate_search(args) -> List[Dict[str, Any]]:
    """返回模拟要塞候选（用于测试过滤逻辑）"""
    sample = [
        {'x': 120, 'z': -340, 'area': 300 * 300, 'biome': args.target_biome,
         'pieces': [{'type': 'intersection', 'connections': [1, 2, 3]}, {'type': 'corridor'}],
         'bounding_box': {'minX': -30, 'maxX': 270, 'minZ': -190, 'maxZ': 110}},
        {'x': 5000, 'z': 200, 'area': 260 * 260, 'biome': 'nether_wastes',
         'pieces': [{'type': 'corridor'}],
         'bounding_box': {'minX': 4800, 'maxX': 5060, 'minZ': 120, 'maxZ': 380}},
        {'x': -240, 'z': 260, 'area': 260 * 260, 'biome': args.target_biome,
         'pieces': [{'type': 'intersection'}, {'type': 'intersection'}, {'type': 'corridor'}],
         'bounding_box': {'minX': -380, 'maxX': -120, 'minZ': 140, 'maxZ': 380}},
    ]
    return sample


# ── Minecraft 1.18+ Nether Fortress piece IDs ──────────────────────────
# 凋零骷髅仅在桥面四向交叉口生成:
#   minecraft:nebcr  — Nether Bridge Cross Road
#   只有 nebcr 类型的交叉口会生成凋零骷髅（做刷怪塔用）
#   其他交叉口类型 (nescrt/neccs) 不产生凋零骷髅，不计入
INTERSECTION_PIECE_IDS = {'minecraft:nebcr'}

# 要塞结构 key 名称（跨版本兼容）
FORTRESS_START_KEYS = {'minecraft:fortress', 'Fortress', 'fortress'}

# 目标群系名称映射（支持简写）
BIOME_ALIASES = {
    'soul_sand_valley': 'minecraft:soul_sand_valley',
    'crimson_forest': 'minecraft:crimson_forest',
    'warped_forest': 'minecraft:warped_forest',
    'nether_wastes': 'minecraft:nether_wastes',
    'basalt_deltas': 'minecraft:basalt_deltas',
}


def _read_chunk_nbt(region_data: bytes, cx: int, cz: int) -> Optional[Any]:
    """从 Anvil region 原始二进制数据中读取指定区块的 NBT。
    
    Anvil 格式：
      4KB 位置表 (每 chunk 4 字节: 3 字节 offset + 1 字节 sector 数)
      4KB 时间戳表
      数据区: 每个 chunk: 4 字节长度 + 1 字节压缩类型 + zlib 压缩的 NBT
    """
    offset_bytes = region_data[cx * 4 + cz * 128 : cx * 4 + cz * 128 + 4]
    if len(offset_bytes) < 4:
        return None
    sector_offset = (offset_bytes[0] << 16) | (offset_bytes[1] << 8) | offset_bytes[2]
    sector_count = offset_bytes[3]
    if sector_offset == 0 or sector_count == 0:
        return None

    chunk_start = sector_offset * 4096
    if chunk_start + 4 > len(region_data):
        return None
    chunk_len = struct.unpack('>I', region_data[chunk_start:chunk_start + 4])[0]
    if chunk_start + 4 + chunk_len > len(region_data):
        return None
    compressed = region_data[chunk_start + 5 : chunk_start + 4 + chunk_len]

    try:
        decompressed = zlib.decompress(compressed)
        return nbtlib.File.parse(io.BytesIO(decompressed), byteorder='big')
    except Exception:
        return None


def _get_chunk_all_biomes(nbt) -> set:
    """获取区块中所有 section 的生物群系名称集合。

    1.18+ 格式: sections[].biomes 是包含 palette 列表的 Compound。
    """
    biomes = set()
    if 'sections' not in nbt:
        return biomes
    for sec in nbt['sections']:
        if 'biomes' not in sec:
            continue
        palette = sec['biomes'].get('palette', [])
        for b in palette:
            bs = str(b)
            if bs and 'void' not in bs.lower():
                biomes.add(bs)
    return biomes


def _get_fortress_dominant_biome(nbt, bb_min_y: int, bb_max_y: int) -> str:
    """获取要塞所在区块的主导群系。

    策略：统计要塞 BB 覆盖的 Y 区间内各 section 的 palette 条目，
    返回出现次数最多的群系名称。
    """
    from collections import Counter
    biome_counts = Counter()
    section_y_start = bb_min_y >> 4
    section_y_end = bb_max_y >> 4

    if 'sections' not in nbt:
        return 'unknown'

    for sec in nbt['sections']:
        sec_y = int(sec.get('Y', -99))
        if sec_y < section_y_start or sec_y > section_y_end:
            continue
        if 'biomes' not in sec:
            continue
        palette = sec['biomes'].get('palette', [])
        for b in palette:
            bs = str(b)
            if bs and 'void' not in bs.lower():
                biome_counts[bs] += 1

    if biome_counts:
        return biome_counts.most_common(1)[0][0]
    # 回退：遍历所有 section
    for sec in nbt['sections']:
        if 'biomes' not in sec:
            continue
        palette = sec['biomes'].get('palette', [])
        for b in palette:
            bs = str(b)
            if bs and 'void' not in bs.lower():
                return bs
    return 'unknown'


def scan_regions_for_fortresses(region_dir: str, version: str = '1.21') -> List[Dict[str, Any]]:
    """扫描 region 目录下所有 .mca 文件, 提取下界要塞候选。

    返回每个要塞的:
      - x, z: 起始区块世界坐标 (chunk坐标*16 的中心)
      - area: 包围盒投影面积 (XZ 平面)
      - biome: 要塞主导生物群系
      - pieces: 子结构列表 (type, BB, GD)
      - bounding_box: 总体包围盒 {minX, maxX, minZ, maxZ}
      - intersection_count: 交叉口数量
      - intersections: 交叉口详细信息列表
    """
    candidates: List[Dict[str, Any]] = []

    if not os.path.isdir(region_dir):
        print(f'错误: region 目录不存在: {region_dir}')
        return candidates

    mca_files = [f for f in os.listdir(region_dir) if f.endswith('.mca')]
    print(f'扫描 {len(mca_files)} 个 region 文件...')

    for fi, fn in enumerate(mca_files):
        fpath = os.path.join(region_dir, fn)
        with open(fpath, 'rb') as f:
            region_data = f.read()

        for cx in range(32):
            for cz in range(32):
                nbt = _read_chunk_nbt(region_data, cx, cz)
                if nbt is None:
                    continue

                # 检查是否包含要塞起始结构
                structures = nbt.get('structures')
                if structures is None:
                    continue
                starts = structures.get('starts')
                if starts is None:
                    continue

                for skey in starts:
                    if str(skey).strip('"') not in FORTRESS_START_KEYS:
                        continue

                    start_data = starts[skey]
                    children = list(start_data.get('Children', []))
                    if not children:
                        continue

                    # ── 解析所有子结构 ──
                    pieces = []
                    intersections = []
                    min_x = min_z = float('inf')
                    max_x = max_z = float('-inf')
                    min_y = float('inf')
                    max_y = float('-inf')

                    for ch in children:
                        cid = str(ch.get('id', ''))
                        bb = ch.get('BB', [])
                        gd = int(ch.get('GD', 0))

                        if len(bb) >= 6:
                            bx_min, by_min, bz_min, bx_max, by_max, bz_max = [
                                int(v) for v in bb[:6]]
                            min_x = min(min_x, bx_min)
                            max_x = max(max_x, bx_max)
                            min_z = min(min_z, bz_min)
                            max_z = max(max_z, bz_max)
                            min_y = min(min_y, by_min)
                            max_y = max(max_y, by_max)

                        piece = {
                            'type': cid,
                            'BB': [int(v) for v in bb[:6]] if len(bb) >= 6 else [],
                            'GD': gd,
                        }
                        pieces.append(piece)

                        if cid in INTERSECTION_PIECE_IDS:
                            intersections.append(piece)

                    # ── 计算面积与中心坐标 ──
                    if min_x == float('inf'):
                        continue  # 没有有效 BB

                    span_x = max_x - min_x + 1
                    span_z = max_z - min_z + 1
                    area = span_x * span_z
                    center_x = (min_x + max_x) // 2
                    center_z = (min_z + max_z) // 2

                    # ── 判定生物群系 ──
                    chunk_x = int(nbt.get('xPos', 0))
                    chunk_z = int(nbt.get('zPos', 0))
                    biome = _get_fortress_dominant_biome(nbt, int(min_y), int(max_y))

                    candidates.append({
                        'x': center_x,
                        'z': center_z,
                        'chunk_x': chunk_x,
                        'chunk_z': chunk_z,
                        'area': area,
                        'span_x': span_x,
                        'span_z': span_z,
                        'biome': biome,
                        'biome_raw': biome,
                        'pieces': pieces,
                        'bounding_box': {
                            'minX': min_x, 'maxX': max_x,
                            'minZ': min_z, 'maxZ': max_z,
                        },
                        'intersection_count': len(intersections),
                        'intersections': intersections,
                        'total_pieces': len(pieces),
                        'region_file': fn,
                    })

        # 进度指示
        if (fi + 1) % 50 == 0:
            print(f'  已处理 {fi + 1}/{len(mca_files)} 个文件, 找到 {len(candidates)} 个要塞...')

    print(f'扫描完成: {len(mca_files)} 个文件, {len(candidates)} 个要塞候选')
    return candidates


def _normalize_biome(biome: str) -> str:
    """将群系名标准化：去掉 minecraft: 前缀，转小写。"""
    b = biome.lower()
    if b.startswith('minecraft:'):
        b = b[10:]
    return b


def filter_and_choose(origin: Tuple[int, int], candidates: List[Dict[str, Any]],
                      min_area: int, target_biome: str) -> Optional[Dict[str, Any]]:
    """过滤出目标群系 & 面积达标 & 交叉口达标的要塞, 返回距原点最近的一个。"""
    target = _normalize_biome(target_biome)
    filtered = []
    for c in candidates:
        c_biome = _normalize_biome(c.get('biome', ''))
        if c.get('area', 0) < min_area:
            continue
        if target and c_biome != target:
            continue
        filtered.append(c)

    if not filtered:
        return None

    fx, fz = origin
    best = min(filtered, key=lambda c: haversine_dx_dz(fx, fz, c['x'], c['z']))
    dist = haversine_dx_dz(fx, fz, best['x'], best['z'])
    best['distance'] = dist
    return best


def bbox_side_ok(bbox: Dict[str, int], min_side: int) -> bool:
    """检查包围盒每边是否 >= min_side。"""
    try:
        sx = abs(bbox['maxX'] - bbox['minX'])
        sz = abs(bbox['maxZ'] - bbox['minZ'])
        return sx >= min_side and sz >= min_side
    except Exception:
        return False


def detect_intersections(structure: Dict[str, Any], required: int,
                         shape: str = '2x2') -> bool:
    """检测要塞是否包含足够数量的交叉口并满足空间布局要求。

    对从 NBT 读取的真实要塞：
      - intersections 列表已由 scan_regions_for_fortresses 预先填充
      - 直接检查数量，然后验证空间布局 (2x2 / 2x3)
    对模拟/外部数据：
      - 使用原有的 piece type 启发式检测
    """
    # 优先使用 NBT 预提取的交叉口
    intersections = structure.get('intersections', [])
    if intersections:
        count = len(intersections)
        if count < required:
            return False

        # 提取交叉口中心坐标
        pts = []
        for inter in intersections:
            bb = inter.get('BB', [])
            if len(bb) >= 6:
                cx = (bb[0] + bb[3]) / 2
                cz = (bb[2] + bb[5]) / 2
                pts.append((cx, cz))

        if len(pts) < required:
            return False

        # 选取最佳的 required 个交叉口组合, 检查连通性和空间布局
        import itertools
        for subset in itertools.combinations(pts, required):
            xs = [p[0] for p in subset]
            zs = [p[1] for p in subset]
            span_x = max(xs) - min(xs)
            span_z = max(zs) - min(zs)

            # 连通性: 曼哈顿距离 <= 32 (要塞交叉口间距通常 ~19 方块)
            def manh(a, b):
                return abs(a[0] - b[0]) + abs(a[1] - b[1])

            adj = {i: [] for i in range(required)}
            for i in range(required):
                for j in range(i + 1, required):
                    if manh(subset[i], subset[j]) <= 32:
                        adj[i].append(j)
                        adj[j].append(i)

            visited = set()
            stack = [0]
            while stack:
                v = stack.pop()
                if v in visited:
                    continue
                visited.add(v)
                for nb in adj[v]:
                    if nb not in visited:
                        stack.append(nb)
            if len(visited) != required:
                continue

            # 空间布局检查
            if shape == '2x2':
                if span_x <= 32 and span_z <= 32:
                    return True
            elif shape == '2x3':
                if (span_x <= 32 and span_z <= 51) or (span_x <= 51 and span_z <= 32):
                    return True
            else:  # auto
                if (span_x <= 32 and span_z <= 32) or \
                   (span_x <= 32 and span_z <= 51) or \
                   (span_x <= 51 and span_z <= 32):
                    return True
        return False

    # ── 回退：基于 pieces type 的启发式检测 ──
    pieces = structure.get('pieces') or []
    candidates = []
    for p in pieces:
        t = str(p.get('type', '')).lower()
        # 只认 nebcr 类型的桥面四向交叉口
        if 'nebcr' in t:
            bb = p.get('bbox') or p.get('BB') or p.get('BoundingBox') or {}
            cx = cz = None
            try:
                if isinstance(bb, dict) and 'minX' in bb:
                    cx = (int(bb['minX']) + int(bb['maxX'])) / 2
                    cz = (int(bb['minZ']) + int(bb['maxZ'])) / 2
                elif isinstance(bb, (list, tuple)) and len(bb) >= 6:
                    cx = (int(bb[0]) + int(bb[3])) / 2
                    cz = (int(bb[2]) + int(bb[5])) / 2
            except Exception:
                pass
            candidates.append({'cx': cx or 0, 'cz': cz or 0, 'piece': p})

    if len(candidates) < required:
        return False

    for c in candidates:
        if c['cx'] is None:
            c['cx'] = 0
        if c['cz'] is None:
            c['cz'] = 0

    import itertools
    for subset in itertools.combinations(candidates, required):
        xs = [s['cx'] for s in subset]
        zs = [s['cz'] for s in subset]
        span_x = max(xs) - min(xs)
        span_z = max(zs) - min(zs)

        def manh(a, b):
            return abs(a['cx'] - b['cx']) + abs(a['cz'] - b['cz'])

        adj = {i: [] for i in range(required)}
        for i in range(required):
            for j in range(i + 1, required):
                if manh(subset[i], subset[j]) <= 32:
                    adj[i].append(j)
                    adj[j].append(i)
        visited = set()
        stack = [0]
        while stack:
            v = stack.pop()
            if v in visited:
                continue
            visited.add(v)
            for nb in adj[v]:
                if nb not in visited:
                    stack.append(nb)
        if len(visited) != required:
            continue

        if shape == '2x2' and span_x <= 32 and span_z <= 32:
            return True
        if shape == '2x3' and ((span_x <= 32 and span_z <= 51) or (span_x <= 51 and span_z <= 32)):
            return True
        if shape == 'auto' and ((span_x <= 32 and span_z <= 32) or
                                (span_x <= 32 and span_z <= 51) or
                                (span_x <= 51 and span_z <= 32)):
            return True
    return False


def main():
    args = parse_args()
    origin = (args.origin_x, args.origin_z)

    if args.simulate:
        candidates = simulate_search(args)
    elif args.region_dir:
        candidates = scan_regions_for_fortresses(args.region_dir, args.version)
    else:
        print('错误: 请指定 --region-dir 或使用 --simulate 模式')
        print('示例: python fortress_seeker.py --version 1.21 --seed 20241029 '
              '--origin-x 0 --origin-z 0 --region-dir nether_region_copy '
              '--min-side 250 --required-intersections 3')
        sys.exit(1)

    if not candidates:
        print(json.dumps({'found': False, 'reason': 'no_candidates',
                          'message': '未找到任何要塞结构。请确认 region 文件来自已生成的下界世界。'},
                         indent=2, ensure_ascii=False))
        sys.exit(0)

    # ── 依次过滤 ──
    # 1) 按面积和群系过滤
    target = _normalize_biome(args.target_biome)
    base = [c for c in candidates
            if c.get('area', 0) >= args.min_area
            and (not target or _normalize_biome(c.get('biome', '')) == target)]

    print(f'\n过滤: {len(candidates)} 候选 → '
          f'面积>={args.min_area} & 群系={args.target_biome} → {len(base)} 个')

    # 2) 按包围盒边长过滤
    side_ok = []
    for c in base:
        bbox = c.get('bounding_box') or c.get('bbox') or {}
        if args.min_side > 0 and not bbox_side_ok(bbox, args.min_side):
            continue
        side_ok.append(c)
    if args.min_side > 0:
        print(f'  包围盒边长>={args.min_side} → {len(side_ok)} 个')
    else:
        side_ok = base

    # 3) 按交叉口数量和空间布局过滤
    enhanced = []
    for c in side_ok:
        if not detect_intersections(c, args.required_intersections, args.intersection_shape):
            continue
        enhanced.append(c)
    print(f'  交叉口>={args.required_intersections} ({args.intersection_shape}) → {len(enhanced)} 个')

    # 4) 按距离排序，找最近的
    result = filter_and_choose(origin, enhanced, args.min_area, args.target_biome)

    if not result:
        print(json.dumps({'found': False, 'reason': 'no_match',
                          'message': f'未找到满足全部条件的要塞。'
                                     f' (面积>={args.min_area}, 群系={args.target_biome}, '
                                     f'边长>={args.min_side}, 交叉口>={args.required_intersections})',
                          'candidates_scanned': len(candidates),
                          'after_biome_area_filter': len(base),
                          'after_side_filter': len(side_ok),
                          'after_intersection_filter': len(enhanced)},
                         indent=2, ensure_ascii=False))
        sys.exit(0)

    # ── 打印所有符合条件的要塞（按距离排序） ──
    fx, fz = origin
    enhanced_sorted = sorted(enhanced, key=lambda c: haversine_dx_dz(fx, fz, c['x'], c['z']))

    output = {
        'found': True,
        'parameters': {
            'version': args.version,
            'seed': args.seed,
            'origin': [args.origin_x, args.origin_z],
            'target_biome': args.target_biome,
            'min_area': args.min_area,
            'min_side': args.min_side,
            'required_intersections': args.required_intersections,
            'intersection_shape': args.intersection_shape,
        },
        'total_candidates': len(candidates),
        'matching_fortresses': len(enhanced),
        'best': result,
        'all_matches': [],
    }

    for c in enhanced_sorted[:20]:  # 最多显示前20个
        dist = haversine_dx_dz(fx, fz, c['x'], c['z'])
        output['all_matches'].append({
            'x': c['x'],
            'z': c['z'],
            'chunk_x': c.get('chunk_x'),
            'chunk_z': c.get('chunk_z'),
            'distance': round(dist, 1),
            'area': c['area'],
            'span_x': c.get('span_x'),
            'span_z': c.get('span_z'),
            'biome': c.get('biome'),
            'intersection_count': c.get('intersection_count', 0),
            'total_pieces': c.get('total_pieces', 0),
            'region_file': c.get('region_file'),
            'bounding_box': c.get('bounding_box'),
        })

    print(json.dumps(output, indent=2, ensure_ascii=False))


if __name__ == '__main__':
    main()
