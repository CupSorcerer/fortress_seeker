"""快速查询符合条件的要塞（仅 nebcr 桥面四向交叉口识别为交叉口）"""
import json
from fortress_seeker import scan_regions_for_fortresses, _normalize_biome, haversine_dx_dz

candidates = scan_regions_for_fortresses('nether_region_copy', '1.21')

target = 'soul_sand_valley'
min_area = 40000
min_side = 180
min_intersections = 2  # 至少2个nebcr交叉口才适合做刷怪塔

filtered = []
for c in candidates:
    b = _normalize_biome(c.get('biome', ''))
    if b != target:
        continue
    if c['area'] < min_area:
        continue
    if c.get('intersection_count', 0) < min_intersections:
        continue
    bb = c.get('bounding_box', {})
    sx = abs(bb.get('maxX', 0) - bb.get('minX', 0))
    sz = abs(bb.get('maxZ', 0) - bb.get('minZ', 0))
    if sx < min_side or sz < min_side:
        continue
    c['dist'] = haversine_dx_dz(0, 0, c['x'], c['z'])
    filtered.append(c)

filtered.sort(key=lambda x: x['dist'])

print(f'条件: 灵魂沙峡谷 | 面积>={min_area} | 边长>={min_side} | nebcr交叉口>={min_intersections}')
print(f'结果: {len(filtered)} 个匹配\n')

for i, c in enumerate(filtered[:20]):
    bb = c['bounding_box']
    inter_detail = c.get('intersections', [])
    nebcr_count = len([x for x in inter_detail if 'nebcr' in str(x.get('type',''))])
    print(f'#{i+1}: 坐标({c["x"]}, {c["z"]})  距离原点={c["dist"]:.0f}m')
    print(f'    面积={c["area"]} ({c["span_x"]}x{c["span_z"]})  nebcr交叉口={nebcr_count}  总构件={c["total_pieces"]}')
    print(f'    BB: ({bb["minX"]}, {bb["minZ"]}) -> ({bb["maxX"]}, {bb["maxZ"]})')
    print(f'    region: {c["region_file"]}')
    print()

# 灵魂沙峡谷要塞按 nebcr 数量排序
print('=== 灵魂沙峡谷要塞按 nebcr 交叉口排序 ===')
ssv = [c for c in candidates if _normalize_biome(c.get('biome','')) == 'soul_sand_valley']
ssv.sort(key=lambda x: x['intersection_count'], reverse=True)

for i, c in enumerate(ssv[:10]):
    bb = c['bounding_box']
    inter_detail = c.get('intersections', [])
    nebcr_count = len([x for x in inter_detail if 'nebcr' in str(x.get('type',''))])
    sx = abs(bb.get('maxX',0)-bb.get('minX',0))
    sz = abs(bb.get('maxZ',0)-bb.get('minZ',0))
    print(f'  #{i+1}: ({c["x"]}, {c["z"]})  nebcr={nebcr_count}  面积={c["area"]} ({sx}x{sz})')

