"""
fortress_locator.py — Minecraft 种子->下界要塞位置计算

不依赖 .mca 文件，从种子和游戏版本直接计算要塞生成位置。
实现了 Java 的 Random（LCG）算法以保证与游戏内结果一致。
"""

import math
from typing import List, Tuple

# ── Java Random LCG 实现 ────────────────────────────────────────────
_MULTIPLIER = 0x5DEECE66D
_ADDEND = 0xB
_MASK = (1 << 48) - 1


class JavaRandom:
    """模拟 java.util.Random 的确定性伪随机数生成器。"""

    def __init__(self, seed: int):
        self._seed = (seed ^ _MULTIPLIER) & _MASK

    def _next(self, bits: int) -> int:
        self._seed = (self._seed * _MULTIPLIER + _ADDEND) & _MASK
        return self._seed >> (48 - bits)

    def next_int(self, bound: int) -> int:
        """等价于 java.util.Random.nextInt(int bound)。"""
        if bound <= 0:
            raise ValueError("bound must be positive")
        # 如果 bound 是 2 的幂, 使用快速路径
        if (bound & -bound) == bound:
            return (bound * self._next(31)) >> 31
        bits = self._next(31)
        val = bits % bound
        while bits - val + (bound - 1) < 0:
            bits = self._next(31)
            val = bits % bound
        return val


# ── Minecraft 结构生成参数 ──────────────────────────────────────────
# 从 Minecraft 反编译的 StructureFeature 配置 (1.16+)
# Nether Fortress (fortress / nether_bridge)
FORTRESS_SPACING = 27       # chunk 间距
FORTRESS_SEPARATION = 4     # chunk 最小间隔
FORTRESS_SALT = 30084232

# Java LCG 常量 (用于结构种子计算)
STRUCTURE_LARGE_X = 341873128712
STRUCTURE_LARGE_Z = 132897987541

# 支持的游戏版本
SUPPORTED_VERSIONS = ['1.16', '1.17', '1.18', '1.19', '1.20', '1.21']


def get_fortress_chunks(seed: int, origin_chunk_x: int, origin_chunk_z: int,
                        radius_chunks: int = 320) -> List[Tuple[int, int, float]]:
    """计算从 (origin_chunk_x, origin_chunk_z) 出发,
    半径 radius_chunks 范围内所有下界要塞的区块坐标。

    返回: [(chunkX, chunkZ, distance_in_blocks), ...] 按距离排序
    """
    min_grid_x = (origin_chunk_x - radius_chunks) // FORTRESS_SPACING
    max_grid_x = (origin_chunk_x + radius_chunks) // FORTRESS_SPACING + 1
    min_grid_z = (origin_chunk_z - radius_chunks) // FORTRESS_SPACING
    max_grid_z = (origin_chunk_z + radius_chunks) // FORTRESS_SPACING + 1

    results: List[Tuple[int, int, float]] = []

    for rx in range(min_grid_x, max_grid_x + 1):
        for rz in range(min_grid_z, max_grid_z + 1):
            # Java: Random(seed + rx*341873128712L + rz*132897987541L + salt)
            rng = JavaRandom(seed + rx * STRUCTURE_LARGE_X + rz * STRUCTURE_LARGE_Z + FORTRESS_SALT)

            # 格子内的偏移 chunk
            offset_x = rng.next_int(FORTRESS_SPACING - FORTRESS_SEPARATION)  # 0..22
            offset_z = rng.next_int(FORTRESS_SPACING - FORTRESS_SEPARATION)

            # 实际要塞起始区块坐标
            chunk_x = rx * FORTRESS_SPACING + offset_x
            chunk_z = rz * FORTRESS_SPACING + offset_z

            # 1/4 概率生成要塞 (Minecraft 1.16+)
            if rng.next_int(4) != 0:
                continue

            # 计算距离（方块坐标 = chunk坐标 * 16 + 8）
            block_x = chunk_x * 16 + 8
            block_z = chunk_z * 16 + 8
            origin_x = origin_chunk_x * 16 + 8
            origin_z = origin_chunk_z * 16 + 8
            dist = math.hypot(block_x - origin_x, block_z - origin_z)

            if dist <= radius_chunks * 16:
                results.append((chunk_x, chunk_z, dist))

    results.sort(key=lambda r: r[2])
    return results


def get_fortress_blocks(seed: int, origin_x: int = 0, origin_z: int = 0,
                        radius_blocks: int = 5000) -> List[Tuple[int, int, float]]:
    """以方块坐标计算要塞位置。"""
    origin_cx = origin_x // 16
    origin_cz = origin_z // 16
    radius_chunks = radius_blocks // 16 + 1
    chunks = get_fortress_chunks(seed, origin_cx, origin_cz, radius_chunks)
    return [(cx * 16 + 8, cz * 16 + 8, dist) for cx, cz, dist in chunks]


# ── 快速测试 ──
if __name__ == '__main__':
    import sys
    seed = int(sys.argv[1]) if len(sys.argv) > 1 else 20241029
    radius = int(sys.argv[2]) if len(sys.argv) > 2 else 5000

    results = get_fortress_blocks(seed, 0, 0, radius)
    print(f"种子 {seed} 半径 {radius} 内的下界要塞:")
    print(f"共 {len(results)} 个\n")

    for i, (x, z, dist) in enumerate(results[:30]):
        print(f"#{i+1:3d}: ({x:7d}, {z:7d})  距离={dist:8.0f}m  "
              f"区块=({x//16:5d},{z//16:5d})")

    if len(results) > 30:
        print(f"... 还有 {len(results)-30} 个（仅显示前30）")
