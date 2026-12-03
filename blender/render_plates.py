# 離線底圖：由 build_street.py 在 MODE=plates 時於幾何建好之後 exec（共用它的全域：P、MATS、WILLOW、pack、lin…）
# 同一份幾何，改用掃描的 PBR 材質（ambientCG，CC0）＋ Cycles 完整算圖：體積霧、景深、真的反射水面。
# 用法：MODE=plates DEVICE=desk|m390 STATIONS=hero,t0,... RES=1920x1200 RSPP=160 python3 blender/build_street.py
from render_revision import scene_revision

SCENE_REVISION = scene_revision(os.environ)
TEX = os.environ.get('TEX_DIR') or os.path.join(ROOT, 'blender', 'textures', 'cache', 'tex')   # 先跑 blender/textures/fetch.py
DEVICE = os.environ.get('DEVICE', 'desk'); PORT = 1.0 if DEVICE != 'desk' else 0.0
RW, RH = [int(v) for v in os.environ.get('RES', '960x600' if not PORT else '540x1170').split('x')]
RSPP = int(os.environ.get('RSPP', 48)); WANT = os.environ.get('STATIONS', 'hero').split(',')
EA = int(os.environ.get('EATLAS', 4096)); ATLAS = EA
POUT = os.environ.get('PLATE_DIR') or os.path.join(ROOT, 'assets', 'plates'); os.makedirs(POUT, exist_ok=True)
KCAM = float(os.environ.get('KCAM', 0.25)); KLIT = float(os.environ.get('KLIT', 3.2)); FOGD = float(os.environ.get('FOG', 0.011))
RP = random.Random(909)

# ---------------------------------------------------------------- 0. 只在完整算圖時做的場景調整
PLANTS = []
def _drop(p):
    a = np.array(p['pts'], dtype=float); c = a.mean(0)
    if c[2] < -69.0: return True                                   # 運河盡頭那道擋牆：拿掉，水路消失在霧裡
    if p['mat'] == 'stone_block' and p['w'] <= 0.16 and p['h'] <= 0.16 and 0.68 < c[1] < 0.8 and CANAL - 0.2 < abs(c[0]) < CANAL + 0.02: return True   # 牆面上看不出是什麼的排水口石塊
    if p['mat'] == 'bark' and p['nu'] == 8 and p['nv'] == 5: return True   # 樹幹上的瘤：近看像黏上去的球
    if p['mat'] == 'stone_front': return True                      # 橋的拱肩改用掃描石牆真的推出凹凸（見 bridge_faces）
    if p['mat'] == 'plant': PLANTS.append((c, float((a.max(0) - a.min(0)).max()) / 2)); return True   # 盆栽的葉團改成一片片葉子（見 foliage）
    return False
# 護岸改用整面掃描的石牆（真的位移），原本一塊塊拼的石頭拿掉；樹換成掃描的整棵樹，自製的樹幹也拿掉
SPANS = []
for p in P:
    if p['mat'] == 'stone_joint':
        a_ = np.array(p['pts'], dtype=float); SPANS.append((1 if a_[:, 0].mean() > 0 else -1, float(a_[:, 2].max()), float(a_[:, 2].min())))
MODELS_ON = os.environ.get('MODELS', '1') == '1'
P[:] = [p for p in P if not _drop(p) and not (MODELS_ON and p['mat'] in ('stone_block', 'bark'))]
# Across the bend, two real machiya present different faces to the camera.
# Model each using the existing facade, window, eave and tile proportions.
def bend_house(cx, cz, width, yaw, seed):
    original_states = [source.getstate() for source in (R, RX, RC)]
    old_atlas, old_zone, old_set, old_variation, old_tone = ATL[0], ZONE[0], SET[0], VAR[0], CUR['tone']
    ATL[0], ZONE[0] = 1, 0.35
    ca, sa = math.cos(yaw), math.sin(yaw)
    def local(x,y,z):
        return (cx + ca*x + sa*z, y, cz - sa*x + ca*z)
    def world(pt):
        return local(pt[0]-FX,pt[1],pt[2]+54)
    p0, g0, l0, h0 = len(P), len(GLOWS), len(LAMPS), len(HOUSES)
    for i, source in enumerate((R, RX, RC)):
        source.seed(seed+37*i)
    house(1, -54, width, True)
    for patch in P[p0:]:
        patch['pts']=[world(v) for v in patch['pts']]
    for i in range(g0,len(GLOWS)):
        old=GLOWS[i]
        GLOWS[i]=[*world(old[:3]),*old[3:]]
    for i in range(l0,len(LAMPS)):
        pt, size, power = LAMPS[i]
        LAMPS[i]=(world(pt),size,power)
    del HOUSES[h0:]
    # Front quay face, its wet return and a walkable top. The open slot between
    # the two foundations lets the sightline continue around the corner.
    a,b=-width/2-.14,width/2+.14
    front, rear = -.64, 3.7
    # Build a battered quay with a clipped corner on the inside of the bend.
    ends=[(a,.54),(a+.23,.18),(a+.56,0),(b-.60,0),(b-.26,.16),(b,.50)]
    def rim(z,inset,h):
        return local(front+inset-(Y0-h)*.20,h,z)
    for (z0,i0),(z1,i1) in zip(ends,ends[1:]):
        t0,t1=rim(z0,i0,Y0),rim(z1,i1,Y0)
        quad(rim(z0,i0,-.18),rim(z1,i1,-.18),t1,t0,'stone_cope',mark=dict(kind='quay'))
        quad(t0,t1,local(rear,Y0,z1),local(rear,Y0,z0),'stone_pave')
        bar(t0,t1,.15,.08,'stone_cope')
    for z,inset in (ends[0],ends[-1]):
        quad(rim(z,inset,-.18),local(rear,-.18,z),local(rear,Y0,z),rim(z,inset,Y0),'stone_cope')
    for generator, state in zip((R, RX, RC), original_states):
        generator.setstate(state)
    ATL[0], ZONE[0], SET[0], VAR[0], CUR['tone'] = old_atlas, old_zone, old_set, old_variation, old_tone

bend_house(-3.85,-54.8,5.3,2.58,912)
bend_house(2.68,-58.9,5.6,.57,270)
QUAYS = [([q['pts'][i] for i in (0, 1, 3, 2)], q['mark'].get('toward')) for q in P if (q.get('mark') or {}).get('kind') == 'quay']   # 面片的點序是 [下起, 下迄, 上起, 上迄]
P[:] = [q for q in P if (q.get('mark') or {}).get('kind') != 'quay']

MATS['stone_quartz'] = MATS['stone_lichen'] = MATS['stone_block']
MATS['stone_canal'] = MATS['stone_block']; MATS['stone_plinth'] = MATS['stone_block']
# 門前的雜物：酒樽、梯子、水甕、木箱、竹帚、收起的傘、落水管——每戶不一樣，街面才不像同一個模組複製出來的
def street_props():
    rq = random.Random(515); occ = {-1: [], 1: []}
    for p in P:
        c = np.array(p['pts'], dtype=float).mean(0); sd = 1 if c[0] > 0 else -1
        if CANAL + 0.25 < abs(c[0]) < FX + 0.05 and Y0 - 0.05 < c[1] < Y0 + 1.1 and p['mat'] in ('felt', 'pot', 'glow_lantern', 'door', 'noren_indigo', 'noren_peach', 'noren_mauve', 'noren_cream', 'bark', 'stone_cope'): occ[sd].append(c[2])
    def free(sd, z, r=0.75):
        if sd > 0 and NZ0 - 1.2 < z < NZ1 + 1.2: return False
        if -32.5 < z < -27.5: return False
        return all(abs(z - o) > r for o in occ[sd])
    def disc(c, r, mat): cyl(c, (c[0], c[1] + 0.012, c[2]), r, mat, n=12, r1=0.002, dens=0.7)
    def barrel(x, y, z, r=0.27, h=0.5):   # 菰樽：稻草蓆包著、兩道繩
        piece('straw'); cyl((x, y, z), (x, y + h, z), r * 0.94, 'straw', n=14, r1=r); disc((x, y + h, z), r, 'straw'); piece_end()
        for hh in (0.12, 0.38): cyl((x, y + h * hh / 0.5, z), (x, y + h * hh / 0.5 + 0.022, z), r * 1.0 + 0.008, 'rope', n=14, dens=0.6)
    def barrels(sd, z):
        x = sd * (FX - 0.36)
        barrel(x, Y0, z - 0.29); barrel(x, Y0, z + 0.29)
        if rq.random() < 0.7: barrel(x, Y0 + 0.5, z + rq.uniform(-0.05, 0.05), 0.26, 0.48)
    def ladder(sd, z):
        L_ = rq.uniform(2.4, 3.1); lean = 0.5
        for dz in (-0.2, 0.2): bar((sd * (FX - 0.12 - lean), Y0, z + dz), (sd * (FX - 0.12), Y0 + L_, z + dz), 0.035, 0.06, 'wood_h', dens=0.7)
        n_ = int(L_ / 0.3)
        for i in range(1, n_):
            t = i / n_; bar((sd * (FX - 0.12 - lean * (1 - t)), Y0 + L_ * t, z - 0.2), (sd * (FX - 0.12 - lean * (1 - t)), Y0 + L_ * t, z + 0.2), 0.03, 0.03, 'wood_h', caps='', dens=0.6)
    def jar(sd, z):
        x = sd * (FX - 0.34); r = rq.uniform(0.2, 0.26)
        ellipsoid((x, Y0 + r * 1.15, z), r, r * 1.15, 'pot', nu=12, nv=7, trunc=1.15)
        cyl((x, Y0 + r * 2.2, z), (x, Y0 + r * 2.2 + 0.04, z), r * 0.5, 'pot', n=12, r1=r * 0.56, dens=0.6)
        if rq.random() < 0.6: disc((x, Y0 + r * 2.2 + 0.04, z), r * 0.62, 'wood_h')
    def crates(sd, z):
        x = sd * (FX - 0.34); y = Y0
        for i in range(rq.randint(2, 3)):
            w_, h_, d_ = rq.uniform(0.42, 0.52), rq.uniform(0.24, 0.3), rq.uniform(0.32, 0.4)
            piece('wood_under', 0.2); box((x + rq.uniform(-0.03, 0.03), y + h_ / 2, z + rq.uniform(-0.04, 0.04)), (d_, h_, w_), 'wood_under', ry=rq.uniform(-0.12, 0.12)); piece_end(); y += h_ + 0.004
    def broom(sd, z):
        x0_, x1_ = sd * (FX - 0.42), sd * (FX - 0.1)
        cyl((x0_, Y0 + 0.28, z), (x1_, Y0 + 1.5, z + 0.05), 0.012, 'bamboo', n=5, dens=0.6)
        cyl((x0_ - sd * 0.06, Y0 + 0.0, z - 0.01), (x0_, Y0 + 0.3, z), 0.1, 'straw', n=8, r1=0.02, dens=0.7)
    def umbrellas(sd, z):
        x = sd * (FX - 0.3)
        piece('wood_h'); cyl((x, Y0, z), (x, Y0 + 0.42, z), 0.13, 'wood_h', n=10, r1=0.15); piece_end()
        for i in range(rq.randint(2, 3)):
            a_ = rq.uniform(0, 6.28); k_ = rq.uniform(0.05, 0.11); m_ = rq.choice(('noren_mauve', 'felt', 'noren_indigo', 'noren_cream'))
            b_ = (x + math.cos(a_) * 0.04, Y0 + 0.06, z + math.sin(a_) * 0.04); t_ = (x + math.cos(a_) * (0.04 + k_ * 2), Y0 + 0.95, z + math.sin(a_) * (0.04 + k_ * 2))
            cyl(b_, t_, 0.022, m_, n=6, r1=0.045, dens=0.6); cyl(t_, (t_[0] + (t_[0] - b_[0]) * 0.14, t_[1] + 0.13, t_[2] + (t_[2] - b_[2]) * 0.14), 0.008, 'bamboo', n=4, dens=0.5)
    def pipe(sd, z):
        x = sd * (FX - 0.05); top = Y0 + rq.uniform(4.6, 5.3)
        cyl((x, Y0, z), (x, top, z), 0.034, 'copper', n=7, dens=0.5)
        for yy in (Y0 + 0.5, Y0 + 2.4, top - 0.4): box((x + sd * 0.02, yy, z), (0.05, 0.035, 0.1), 'iron', dens=0.5)
    kinds = [barrels, ladder, jar, crates, broom, umbrellas, jar, crates]
    for sd in (-1, 1):
        z = 5.2 - rq.uniform(0, 1.5); last = None
        while z > -27.0:
            if free(sd, z):
                k = rq.choice([q for q in kinds if q is not last]); k(sd, z); last = k; occ[sd].append(z)
            z -= rq.uniform(2.3, 4.6)
        z = 4.0
        while z > -27.0:
            if not (sd > 0 and NZ0 - 0.5 < z < NZ1 + 0.5) and not (-32.5 < z < -28.0): pipe(sd, z + rq.uniform(-0.4, 0.4))
            z -= rq.uniform(4.5, 7.5)
if os.environ.get('MODELS', '1') != '1': street_props()   # 有掃描模型時由 dress.py 擺真的東西
def lamp_state(p):   # 每盞燈、每扇窗各自的亮度與色溫；約三成沒點（清晨五點不會家家都亮著）
    c = np.array(p['pts'], dtype=float).mean(0); rr = random.Random(int(round(c[0] / 0.4)) * 7919 + int(round(c[1] / 0.6)) * 104729 + int(round(c[2] / 0.4)) * 1299709 + 17)
    kind = p['emis'].get('kind', ''); g = rr.uniform(0.7, 1.3); wm_ = rr.random(); q = rr.random()
    off = q < (0.3 if kind in ('shoji', 'bars') else 0.24 if kind in ('chochin', 'chochin_cream', 'andon') else 0.0)
    if p['obj'] in ('boat', 'prow') or p['mat'] == 'glow_room': off = False
    if off: g = 0.012
    return [g, g * (0.84 + 0.16 * wm_), g * (0.66 + 0.34 * wm_), 1.0]

# ---------------------------------------------------------------- 1. 發光與有字的面片：單獨一張高密度貼圖
_src = open(os.path.join(ROOT, 'blender', 'build_street.py'), encoding='utf-8').read()
exec(compile(_src[_src.index("RAMPS = {"):_src.index("for p in P:\n    if p['emis']: paint(p)")], 'paint_section', 'exec'), globals())
for p in P:
    p['atlas'] = 0 if (p['emis'] or p.get('mark')) else 9; p['rect'] = (1, 1, 0, 0)
D = 3200.0
while not pack(D, 0): D *= 0.93
DENS = [D, D, D]; print('emissive atlas texel/m', round(D, 1), 'patches', sum(1 for p in P if p['atlas'] == 0))
PX = [np.zeros((EA, EA, 3), dtype=np.float32)]
for p in P:
    if p['emis']: paint(p)
EM = PX[0]
PX = [np.ones((EA, EA, 3), dtype=np.float32)]
for p in P:
    if p.get('mark') and not p['emis'] and p['rect'][2] >= 6 and p['rect'][3] >= 6: decal(p)
    em = p.get('emis') or {}
    if em.get('kind') == 'chochin_washi' and not em.get('flat'):
        x, y, w, h = p['rect']
        u, v = np.meshgrid((np.arange(w)+.5)/w, (np.arange(h)+.5)/h)
        PX[0][y:y+h,x:x+w] = washi_absorption(u, v)
DC = PX[0]; del PX
def np_image(name, arr):
    im = bpy.data.images.new(name, EA, EA, alpha=False, float_buffer=True, is_data=True)
    buf = np.ones((EA, EA, 4), dtype=np.float32); buf[:, :, :3] = arr; im.pixels.foreach_set(buf.ravel()); im.update(); return im
IM_EM = np_image('emission', EM); IM_DC = np_image('decal', DC); del EM, DC

# ---------------------------------------------------------------- 2. 掃描材質
# name: (資產, 一張貼圖鋪幾公尺, 木紋轉 90°, 色調, 粗糙度倍率, 法線強度, 濕水線, 彩度)
PBR = {
    'wood_v': ('weathered_planks', 2.0, 0, (1.0, 0.97, 0.94), 1.0, 1.0, 0, 0.9), 'wood_v2': ('old_planks_02', 2.0, 0, (0.95, 0.92, 0.9), 1.0, 1.0, 0, 0.9),
    'door': ('black_painted_planks', 1.8, 0, (1.6, 1.5, 1.4), 1.0, 1.0, 0, 1.0),
    'stone_quartz': ('Rock002', 1.1, 0, (.82,.85,.87), 1., .74, 1, .7),
    'stone_lichen': ('Rock020', .81, 0, (.88,.84,.78), 1., .86, 1, .72),
    'stone_canal': (os.environ.get('WALL_UP', 'japanese_stone_wall'), float(os.environ.get('WALL_SZ', 1.7)), 0, tuple(float(os.environ.get('WALL_TINT', 0.78)) * k for k in (1.0, 1.0, 1.026)), 1.0, 1.0, 1, 0.85),
    'stone_plinth': (os.environ.get('WALL_LO', 'mossy_stone_wall'), float(os.environ.get('WALL_SZ_LO', 1.5)), 0, (0.8, 0.84, 0.76), 1.0, 0.6, 1, 1.0),
    'wood_post': ('Planks027B', 0.7, 1, (0.5, 0.46, 0.42), 1.0, 1.0, 1, 0.7), 'wood_h': ('weathered_brown_planks', 1.6, 1, (0.9, 0.86, 0.82), 1.1, 0.8, 0, 0.9),
    'wood_under': ('Planks024A', 1.4, 1, (0.9, 0.86, 0.8), 1.0, 0.8, 0, 1.0), 'signboard': ('Wood016', 0.6, 1, (0.9, 0.84, 0.76), 1.0, 0.6, 0, 0.8),
    'interior': ('PaintedPlaster011', 1.6, 0, (1.0, 0.92, 0.8), 1.0, 0.5, 0, 0.25),
    'plaster': ('PaintedPlaster011', 1.8, 0, (1.0, 0.98, 0.95), 1.0, 0.8, 0, 0.25), 'ochre': ('PaintedPlaster012', 1.8, 0, (0.95, 0.8, 0.6), 1.0, 0.8, 0, 0.6),
    'paper_dim': ('PaintedPlaster017', 1.2, 0, (0.5, 0.47, 0.42), 1.0, 0.3, 0, 0.4), 'lantern_off': ('PaintedPlaster017', 0.5, 0, (0.75, 0.7, 0.62), 1.0, 0.3, 0, 0.4),
    'smoked_clay': ('RoofingTiles013A', 2.5, 0, (.32,.32,.31), 1.45, .16, 0, .50),
    'tile': ('RoofingTiles013A', 1.5, 0, (0.54, 0.56, 0.58), 1.22, .6, 0, .8),
    'stone_block': ('Rock032', 1.3, 0, (0.78, 0.78, 0.8), 1.0, 1.2, 1, 1.0), 'stone_joint': ('Rock031', 1.0, 0, (0.4, 0.44, 0.34), 1.0, 0.5, 1, 1.0),
    'stone_wall': ('japanese_stone_wall', 2.4, 0, (0.82, 0.82, 0.84), 1.0, 1.0, 1, 0.9), 'stone_front': ('stone_wall_04', 2.0, 0, (1.0, 1.0, 1.0), 1.0, 1.0, 1, 0.9),
    'stone_base': ('mossy_cobblestone', 1.6, 0, (0.75, 0.75, 0.75), 1.0, 1.0, 0, 0.8), 'stone_cope': ('Rock002', 0.9, 0, (0.9, 0.9, 0.92), 1.0, 1.0, 0, 1.0),
    'stone_vous': ('Rock032', 1.0, 0, (1.12, 1.1, 1.06), 1.0, 1.0, 1, 0.8), 'stone_soffit': ('Rock020', 1.6, 0, (0.6, 0.62, 0.6), 1.0, 1.0, 1, 0.8),
    'stone_pave': ('PavingStones002', 1.6, 0, (0.72, 0.72, 0.74), 0.9, 1.0, 0, 0.8), 'stone_bridge': ('Rock032', 1.4, 0, (0.8, 0.8, 0.82), 1.0, 1.0, 0, 1.0),
    'bark': ('Bark001', 0.22, 0, (0.5, 0.47, 0.44), 1.0, 1.2, 0, 0.6), 'pot': ('Rock002', 0.4, 0, (0.4, 0.33, 0.3), 0.8, 0.6, 0, 1.0),
    'boat_hull': ('wood_planks_dirt', 1.6, 0, (0.8, 0.78, 0.76), 0.9, 1.0, 2, 0.9), 'boat_in': ('Planks024A', 1.1, 1, (0.95, 0.9, 0.84), 1.0, 1.0, 0, 1.0),
    'boat_deck': ('Planks027B', 0.9, 1, (0.72, 0.66, 0.58), 1.0, 1.0, 0, 0.8), 'boat_rail': ('Wood016', 0.8, 1, (0.6, 0.54, 0.48), 1.0, 0.8, 0, 0.8),
    'boat_cap': ('Wood016', 0.8, 1, (0.7, 0.65, 0.6), 1.0, 0.8, 0, 0.8), 'boat_roof': ('japanese_cedar_bark', 1.0, 1, (0.8, 0.78, 0.76), 1.0, 1.2, 0, 0.7),
    'straw': ('Planks027B', 0.45, 1, (0.62, 0.52, 0.34), 1.0, 1.2, 0, 0.7),
    'boat_roof_under': ('Planks024A', 1.0, 1, (1.0, 0.94, 0.86), 1.0, 0.8, 0, 1.0), 'oar': ('Wood016', 0.8, 1, (0.6, 0.54, 0.46), 1.0, 0.6, 0, 0.8),
}
FLAT = {  # 沒有掃描材質可配的小東西：單色
    'plant': ((0.035, 0.06, 0.03), 0.6), 'straw': ((0.42, 0.34, 0.18), 0.8), 'bamboo_node': ((0.14, 0.12, 0.07), 0.5), 'bamboo': ((0.2, 0.17, 0.1), 0.5),
    'bamboo_pole': ((0.16, 0.14, 0.09), 0.55), 'sudare': ((0.2, 0.16, 0.09), 0.8), 'copper': ((0.035, 0.05, 0.04), float(os.environ.get('GUTTER_R', 0.88))), 'rope': ((0.2, 0.17, 0.12), 0.95),
    'rope_pale': ((0.27, 0.23, 0.16), 0.95), 'tatami': ((0.4, 0.38, 0.2), 0.8), 'tatami_heri': ((0.012, 0.016, 0.04), 0.7), 'iron': ((0.012, 0.012, 0.014), 0.5),
    'noren_indigo': ((0.02, 0.03, 0.09), 0.9), 'noren_peach': ((0.46, 0.26, 0.2), 0.9), 'noren_mauve': ((0.33, 0.25, 0.3), 0.9), 'noren_cream': ((0.42, 0.38, 0.31), 0.9),
    'felt': ((0.075, 0.02, 0.018), 0.95),
}
LITMUL = {'glow_prow': float(os.environ.get('PROW_LIT', 8.0)), 'glow_room': 0.3, 'glow_ember': 0.6}
_IMG = {}
def tex_img(asset, kind, srgb=False):
    key = asset + kind
    if key not in _IMG:
        im = bpy.data.images.load(os.path.join(TEX, asset, '%s_%s.jpg' % (asset, kind))); im.colorspace_settings.name = 'sRGB' if srgb else 'Non-Color'; _IMG[key] = im
    return _IMG[key]
def outlet_stain(N, L, s2, g2, col, rough, times):
    """出水口下方的濕漬：管口往下越淌越寬，一直到水面；邊緣被往下的水痕切碎。濕的地方深、帶綠褐、比較滑。"""
    def m(op, a_, b_=None, c_=None, clamp=False):
        n_ = N.new('ShaderNodeMath'); n_.operation = op; n_.use_clamp = clamp
        for i, v in enumerate((a_, b_, c_)):
            if v is None: continue
            if isinstance(v, (int, float)): n_.inputs[i].default_value = v
            else: L.new(v, n_.inputs[i])
        return n_.outputs[0]
    X, Yb, Z = s2.outputs['X'], s2.outputs['Y'], s2.outputs['Z']
    mp_ = N.new('ShaderNodeMapping'); mp_.inputs['Scale'].default_value = (3.0, 9.0, 0.7); L.new(g2.outputs['Position'], mp_.inputs[0])
    rn = N.new('ShaderNodeTexNoise'); rn.inputs['Scale'].default_value = 1.0; rn.inputs['Detail'].default_value = 3.0; L.new(mp_.outputs[0], rn.inputs['Vector'])
    total = None
    for s_, z_, y_, r_ in QUAY_OUTLETS:
        side = m('GREATER_THAN', m('MULTIPLY', X, float(s_)), 1.5)
        drop = m('SUBTRACT', y_, Z)                                   # 管口以下幾公尺
        width = m('MULTIPLY_ADD', m('MAXIMUM', drop, 0.0), 0.16, r_ + 0.03)
        across = m('ABSOLUTE', m('ADD', Yb, z_))                       # Blender y = −z
        jag = m('MULTIPLY_ADD', rn.outputs[0], 0.12, -0.06)
        core = m('SUBTRACT', 1.0, m('DIVIDE', m('ADD', across, jag), width), clamp=True)
        below = m('MULTIPLY', m('GREATER_THAN', drop, -r_ * 0.6), m('LESS_THAN', drop, y_ + 0.08))
        v_ = m('MULTIPLY', m('MULTIPLY', m('POWER', core, 0.6), below), side)
        total = v_ if total is None else m('MAXIMUM', total, v_)
    stain = m('MULTIPLY', total, float(os.environ.get('OUTLET_STAIN', 0.85)), clamp=True)
    dark = N.new('ShaderNodeMix'); dark.data_type = 'RGBA'; dark.blend_type = 'MULTIPLY'; dark.inputs[7].default_value = (0.42, 0.45, 0.36, 1)
    L.new(stain, dark.inputs[0]); L.new(col, dark.inputs[6])
    wr = N.new('ShaderNodeMix'); wr.data_type = 'FLOAT'; wr.inputs[3].default_value = 0.3; L.new(stain, wr.inputs[0]); L.new(rough, wr.inputs[2])
    return dark.outputs[2], wr.outputs[0]

def make_pbr():
    out = {}
    for name, (c1, c2, sc, bump, kind, ex) in MATS.items():
        m = bpy.data.materials.new(name); bs = principled(m); nt = m.node_tree; N = nt.nodes; L = nt.links
        uvd = N.new('ShaderNodeUVMap'); uvd.uv_map = 'det'; uva = N.new('ShaderNodeUVMap'); uva.uv_map = 'UVMap'
        dc = N.new('ShaderNodeTexImage'); dc.image = IM_DC; dc.interpolation = 'Linear'; L.new(uva.outputs[0], dc.inputs[0])
        tone = N.new('ShaderNodeAttribute'); tone.attribute_name = 'tone'
        def times(a_sock, b_sock=None, b_val=None):
            mx = N.new('ShaderNodeMix'); mx.data_type = 'RGBA'; mx.blend_type = 'MULTIPLY'; mx.inputs[0].default_value = 1.0
            L.new(a_sock, mx.inputs[6])
            if b_sock is not None: L.new(b_sock, mx.inputs[7])
            else: mx.inputs[7].default_value = tuple(b_val) + (1,)
            return mx.outputs[2]
        if kind == 'emit':   # 窗紙與提燈：鏡頭看到的是畫好的紙面（不過曝），照亮周圍用的是另一個強度
            em = N.new('ShaderNodeTexImage'); em.image = IM_EM; L.new(uva.outputs[0], em.inputs[0])
            lp = N.new('ShaderNodeLightPath'); mxs = N.new('ShaderNodeMix'); mxs.data_type = 'FLOAT'
            mxs.inputs[2].default_value = ex['strength'] * KLIT * LITMUL.get(name, 1.0); mxs.inputs[3].default_value = KCAM * (float(os.environ.get('PROW_KCAM', 0.71)) if name=='glow_prow' else 1.0)
            vis = N.new('ShaderNodeMath'); vis.operation = 'MAXIMUM'; L.new(lp.outputs['Is Camera Ray'], vis.inputs[0]); L.new(lp.outputs['Is Glossy Ray'], vis.inputs[1]); L.new(vis.outputs[0], mxs.inputs[0])   # 水裡的倒影也算「看到的」
            bs.inputs['Base Color'].default_value = (0.5, 0.42, 0.3, 1); bs.inputs['Roughness'].default_value = 0.8
            gm = N.new('ShaderNodeGamma'); gm.inputs['Gamma'].default_value = float(os.environ.get('EGAMMA', 2.2)); L.new(em.outputs[0], gm.inputs['Color'])
            mxc = N.new('ShaderNodeMix'); mxc.data_type = 'RGBA'; L.new(vis.outputs[0], mxc.inputs[0]); L.new(em.outputs[0], mxc.inputs[6]); L.new(gm.outputs[0], mxc.inputs[7])
            paper = mxc.outputs[2]
            if name == 'glow_prow':
                paper = times(paper, b_sock=dc.outputs['Color'])
                L.new(times(dc.outputs['Color'], b_val=(.50,.42,.30)), bs.inputs['Base Color'])
            L.new(times(paper, b_sock=tone.outputs['Color']), bs.inputs['Emission Color'])
            L.new(mxs.outputs[0], bs.inputs['Emission Strength'])
        elif name in PBR:
            asset, size, rot, tint, rmul, nstr, wet, sat = PBR[name]
            mp = N.new('ShaderNodeMapping'); mp.inputs['Scale'].default_value = (1 / size, 1 / size, 1); mp.inputs['Rotation'].default_value = (0, 0, math.pi / 2 if rot else 0)
            L.new(uvd.outputs[0], mp.inputs[0])
            tc = N.new('ShaderNodeTexImage'); tc.image = tex_img(asset, 'Color', True); L.new(mp.outputs[0], tc.inputs[0])
            tr = N.new('ShaderNodeTexImage'); tr.image = tex_img(asset, 'Roughness'); L.new(mp.outputs[0], tr.inputs[0])
            tn = N.new('ShaderNodeTexImage'); tn.image = tex_img(asset, 'NormalGL'); L.new(mp.outputs[0], tn.inputs[0])
            nm = N.new('ShaderNodeNormalMap'); nm.uv_map = 'det'; nm.inputs['Strength'].default_value = nstr; L.new(tn.outputs[0], nm.inputs['Color'])
            hs = N.new('ShaderNodeHueSaturation'); hs.inputs['Saturation'].default_value = sat; L.new(tc.outputs[0], hs.inputs['Color'])
            col = times(times(times(hs.outputs[0], b_val=tint), b_sock=dc.outputs[0]), b_sock=tone.outputs['Color'])
            rgh = N.new('ShaderNodeMath'); rgh.operation = 'MULTIPLY'; rgh.inputs[1].default_value = rmul; rgh.use_clamp = True; L.new(tr.outputs[0], rgh.inputs[0]); rough = rgh.outputs[0]
            if name == 'stone_canal' and asset == 'stone_wall_04' and float(os.environ.get('JOINTS', 1)) > 0:
                # Recessed lime pointing survives in some joints of the upper courses.
                height = N.new('ShaderNodeTexImage')
                height.image = tex_img(asset, 'Displacement')
                L.new(mp.outputs[0], height.inputs['Vector'])
                joints = N.new('ShaderNodeMapRange')
                joints.interpolation_type = 'SMOOTHERSTEP'
                for key_, val in [('From Min', .52), ('From Max', .655), ('To Min', .9), ('To Max', 0.)]:
                    joints.inputs[key_].default_value = val
                L.new(height.outputs['Color'], joints.inputs['Value'])
                grain = N.new('ShaderNodeTexNoise')
                grain.inputs['Scale'].default_value = 51.
                grain.inputs['Detail'].default_value = 3.
                L.new(uvd.outputs[0], grain.inputs['Vector'])
                grit = N.new('ShaderNodeMixRGB')
                grit.inputs[1].default_value = (.074,.071,.061,1.)
                grit.inputs[2].default_value = (.24,.216,.164,1.)
                L.new(grain.outputs['Fac'], grit.inputs[0])
                face = N.new('ShaderNodeMixRGB')
                L.new(joints.outputs['Result'], face.inputs[0])
                L.new(col, face.inputs[1])
                L.new(grit.outputs['Color'], face.inputs[2])
                col = face.outputs['Color']
            if name == 'smoked_clay':
                floor_rough = N.new('ShaderNodeMath'); floor_rough.operation = 'MAXIMUM'
                L.new(rough, floor_rough.inputs[0]); floor_rough.inputs[1].default_value = .7
                rough = floor_rough.outputs[0]
            if name == 'boat_hull':
                # A water film covers the lower planks. The timber beneath it
                # retains its scanned grain and responds to the actual lights.
                geometry = N.new('ShaderNodeNewGeometry')
                world = N.new('ShaderNodeSeparateXYZ')
                L.new(geometry.outputs['Position'], world.inputs[0])
                wash = N.new('ShaderNodeTexNoise')
                wash.inputs['Scale'].default_value = 3.6
                wash.inputs['Detail'].default_value = 2.2
                L.new(geometry.outputs['Position'], wash.inputs['Vector'])
                wet_height = N.new('ShaderNodeMath')
                wet_height.operation = 'MULTIPLY_ADD'
                wet_height.inputs[1].default_value = -0.10
                L.new(wash.outputs['Fac'], wet_height.inputs[0])
                L.new(world.outputs['Z'], wet_height.inputs[2])
                moisture = N.new('ShaderNodeMapRange')
                moisture.interpolation_type = 'SMOOTHERSTEP'
                for key, value in [('From Min', 0.0), ('From Max', 0.15), ('To Min', 1.0), ('To Max', 0.0)]:
                    moisture.inputs[key].default_value = value
                L.new(wet_height.outputs[0], moisture.inputs['Value'])
                stain = N.new('ShaderNodeMix')
                stain.data_type = 'RGBA'
                stain.blend_type = 'MULTIPLY'
                stain.inputs[7].default_value = (0.61, 0.58, 0.54, 1)
                L.new(moisture.outputs['Result'], stain.inputs[0])
                L.new(col, stain.inputs[6])
                col = stain.outputs[2]

                # Less water remains on the raised, rougher parts of the wood.
                pooling = N.new('ShaderNodeMath')
                pooling.operation = 'MULTIPLY_ADD'
                pooling.inputs[1].default_value = -0.55
                pooling.inputs[2].default_value = 0.94
                L.new(tr.outputs['Color'], pooling.inputs[0])
                film = N.new('ShaderNodeMath')
                film.operation = 'MULTIPLY'
                L.new(moisture.outputs['Result'], film.inputs[0])
                L.new(pooling.outputs[0], film.inputs[1])
                L.new(film.outputs[0], bs.inputs['Coat Weight'])
                bs.inputs['Coat IOR'].default_value = 1.333
                bs.inputs['Coat Roughness'].default_value = 0.095
            elif wet:   # 水線：貼水一截是濕的——顏色深、帶綠、表面光滑；邊緣不齊
                geo = N.new('ShaderNodeNewGeometry'); sp = N.new('ShaderNodeSeparateXYZ'); L.new(geo.outputs['Position'], sp.inputs[0])
                nz = N.new('ShaderNodeTexNoise'); nz.inputs['Scale'].default_value = 1.7; nz.inputs['Detail'].default_value = 6.0; L.new(geo.outputs['Position'], nz.inputs['Vector'])
                ma = N.new('ShaderNodeMath'); ma.operation = 'MULTIPLY_ADD'; ma.inputs[1].default_value = -0.36; L.new(nz.outputs[0], ma.inputs[0]); L.new(sp.outputs['Z'], ma.inputs[2])
                if wet == 1:   # 濕線不是一條等高線：石縫和水痕把濕氣往上帶出一條條舌頭，有的地方高、有的地方幾乎貼水
                    mpv = N.new('ShaderNodeMapping'); mpv.inputs['Scale'].default_value = (11.0, 11.0, 0.8); L.new(geo.outputs['Position'], mpv.inputs[0])
                    nzv = N.new('ShaderNodeTexNoise'); nzv.inputs['Scale'].default_value = 1.0; nzv.inputs['Detail'].default_value = 2.0; L.new(mpv.outputs[0], nzv.inputs['Vector'])
                    ma2 = N.new('ShaderNodeMath'); ma2.operation = 'MULTIPLY_ADD'; ma2.inputs[1].default_value = -float(os.environ.get('WET_TONGUE', 0.2)); L.new(nzv.outputs[0], ma2.inputs[0]); L.new(ma.outputs[0], ma2.inputs[2]); ma = ma2
                swell = float(os.environ.get('WET_SWELL', 0.5)) if wet == 1 else 0
                if swell > 0:   # R8: 濕線高低也隨牆面大段起伏（排水口、滲水處高，風口低），不是沿岸等高的一條
                    mps_ = N.new('ShaderNodeMapping'); mps_.inputs['Scale'].default_value = (0.42, 0.42, 0.06); L.new(geo.outputs['Position'], mps_.inputs[0])
                    nsw = N.new('ShaderNodeTexNoise'); nsw.inputs['Scale'].default_value = 1.0; nsw.inputs['Detail'].default_value = 1.5; L.new(mps_.outputs[0], nsw.inputs['Vector'])
                    sw2 = N.new('ShaderNodeMath'); sw2.operation = 'MULTIPLY_ADD'; sw2.inputs[1].default_value = -swell; L.new(nsw.outputs[0], sw2.inputs[0]); L.new(ma.outputs[0], sw2.inputs[2])
                    sw3 = N.new('ShaderNodeMath'); sw3.operation = 'ADD'; sw3.inputs[1].default_value = 0.5 * swell; L.new(sw2.outputs[0], sw3.inputs[0]); ma = sw3
                top = float(os.environ.get('WET_TOP', 0.36)) if wet == 1 else 0.16
                mr = N.new('ShaderNodeMapRange'); mr.inputs['From Min'].default_value = top - 0.11; mr.inputs['From Max'].default_value = top; L.new(ma.outputs[0], mr.inputs['Value'])   # 0 濕 → 1 乾
                mg = N.new('ShaderNodeMapRange'); mg.inputs['From Min'].default_value = top - 0.3; mg.inputs['From Max'].default_value = top - 0.12; L.new(ma.outputs[0], mg.inputs['Value'])   # 0 青苔 → 1 無
                wm = N.new('ShaderNodeMix'); wm.data_type = 'RGBA'; wm.blend_type = 'MULTIPLY'; wm.inputs[7].default_value = (0.36, 0.38, 0.33, 1) if wet == 1 else (0.47, 0.48, 0.43, 1)
                inv = N.new('ShaderNodeMath'); inv.operation = 'SUBTRACT'; inv.inputs[0].default_value = 1.0; L.new(mr.outputs[0], inv.inputs[1]); L.new(inv.outputs[0], wm.inputs[0]); L.new(col, wm.inputs[6])
                am = N.new('ShaderNodeMix'); am.data_type = 'RGBA'; L.new(times(wm.outputs[2], b_val=(0.56, 0.8, 0.36)), am.inputs[6]); L.new(mg.outputs[0], am.inputs[0]); L.new(wm.outputs[2], am.inputs[7]); col = am.outputs[2]   # 青苔：石頭自己的紋理還在，只是染綠
                rw_ = N.new('ShaderNodeMix'); rw_.data_type = 'FLOAT'; rw_.inputs[2].default_value = float(os.environ.get('WETROUGH', 0.52)); L.new(mr.outputs[0], rw_.inputs[0]); L.new(rough, rw_.inputs[3]); rough = rw_.outputs[0]
                if wet == 1:   # 貼水那幾公分：一層暗綠、滑溜的藻膜，上緣不齊
                    sz_ = N.new('ShaderNodeMath'); sz_.operation = 'MULTIPLY_ADD'; sz_.inputs[1].default_value = -0.05; L.new(nz.outputs[0], sz_.inputs[0]); L.new(sp.outputs['Z'], sz_.inputs[2])
                    if swell > 0:   # 藻膜上緣跟著同一段起伏走，幅度小一些
                        sz2 = N.new('ShaderNodeMath'); sz2.operation = 'MULTIPLY_ADD'; sz2.inputs[1].default_value = -0.3 * swell; L.new(nsw.outputs[0], sz2.inputs[0]); L.new(sz_.outputs[0], sz2.inputs[2])
                        sz_ = N.new('ShaderNodeMath'); sz_.operation = 'ADD'; sz_.inputs[1].default_value = 0.15 * swell; L.new(sz2.outputs[0], sz_.inputs[0])
                    sl_ = N.new('ShaderNodeMapRange'); sl_.inputs['From Min'].default_value = -0.01; sl_.inputs['From Max'].default_value = 0.05; L.new(sz_.outputs[0], sl_.inputs['Value'])   # 0 藻膜 → 1 無
                    si_ = N.new('ShaderNodeMath'); si_.operation = 'SUBTRACT'; si_.inputs[0].default_value = 1.0; L.new(sl_.outputs[0], si_.inputs[1])
                    sm_ = N.new('ShaderNodeMix'); sm_.data_type = 'RGBA'; sm_.blend_type = 'MULTIPLY'; sm_.inputs[7].default_value = (0.42, 0.5, 0.32, 1); L.new(si_.outputs[0], sm_.inputs[0]); L.new(col, sm_.inputs[6]); col = sm_.outputs[2]
                    sr_ = N.new('ShaderNodeMix'); sr_.data_type = 'FLOAT'; sr_.inputs[2].default_value = 0.2; L.new(sl_.outputs[0], sr_.inputs[0]); L.new(rough, sr_.inputs[3]); rough = sr_.outputs[0]
            if name.startswith('stone'):   # 石面：往下流的水痕、濕線上緣一道泛白的鹽漬；兩岸的石色略有不同
                g2 = N.new('ShaderNodeNewGeometry'); s2 = N.new('ShaderNodeSeparateXYZ'); L.new(g2.outputs['Position'], s2.inputs[0])
                if name in ('stone_canal', 'stone_plinth', 'stone_joint') and os.environ.get('OUTLETS', '1') == '1':
                    col, rough = outlet_stain(N, L, s2, g2, col, rough, times)
                mps = N.new('ShaderNodeMapping'); mps.inputs['Scale'].default_value = (7.0, 7.0, 0.45); L.new(g2.outputs['Position'], mps.inputs[0])
                nzs = N.new('ShaderNodeTexNoise'); nzs.inputs['Scale'].default_value = 1.0; nzs.inputs['Detail'].default_value = 3.0; L.new(mps.outputs[0], nzs.inputs['Vector'])
                st1 = N.new('ShaderNodeMapRange'); st1.inputs['From Min'].default_value = 0.52; st1.inputs['From Max'].default_value = 0.72; st1.inputs['To Min'].default_value = 1.0; st1.inputs['To Max'].default_value = 0.58; L.new(nzs.outputs[0], st1.inputs['Value'])
                col = times(col, b_sock=st1.outputs[0])
                bk = N.new('ShaderNodeMapRange'); bk.inputs['From Min'].default_value = -0.5; bk.inputs['From Max'].default_value = 0.5; L.new(s2.outputs['X'], bk.inputs['Value'])
                bt = N.new('ShaderNodeMix'); bt.data_type = 'RGBA'; bt.inputs[6].default_value = (0.9, 0.95, 1.02, 1); bt.inputs[7].default_value = (1.06, 0.99, 0.9, 1); L.new(bk.outputs[0], bt.inputs[0])
                col = times(col, b_sock=bt.outputs[2])
                if wet == 1 and float(os.environ.get('DAMP', 0.3)) > 0:   # 護岸越靠水越潮：水線往上將近一公尺是一片深淺不齊的濕色，不是只有貼水那一條
                    nzd = N.new('ShaderNodeTexNoise'); nzd.inputs['Scale'].default_value = 0.9; nzd.inputs['Detail'].default_value = 4.0; nzd.inputs['Roughness'].default_value = 0.6; L.new(mps.outputs[0], nzd.inputs['Vector'])
                    md_ = N.new('ShaderNodeMath'); md_.operation = 'MULTIPLY_ADD'; md_.inputs[1].default_value = -0.75; L.new(nzd.outputs[0], md_.inputs[0]); L.new(s2.outputs['Z'], md_.inputs[2])
                    dg = N.new('ShaderNodeMapRange'); dg.interpolation_type = 'SMOOTHERSTEP'; dg.inputs['From Min'].default_value = -0.25; dg.inputs['From Max'].default_value = 0.62
                    dg.inputs['To Min'].default_value = 1.0 - float(os.environ.get('DAMP', 0.3)); dg.inputs['To Max'].default_value = 1.0; L.new(md_.outputs[0], dg.inputs['Value'])
                    col = times(col, b_sock=dg.outputs[0])
                if wet == 1:
                    nze = N.new('ShaderNodeTexNoise'); nze.inputs['Scale'].default_value = 2.2; nze.inputs['Detail'].default_value = 5.0; L.new(g2.outputs['Position'], nze.inputs['Vector'])
                    me_ = N.new('ShaderNodeMath'); me_.operation = 'MULTIPLY_ADD'; me_.inputs[1].default_value = -0.3; L.new(nze.outputs[0], me_.inputs[0]); L.new(s2.outputs['Z'], me_.inputs[2])
                    e1 = N.new('ShaderNodeMapRange'); e1.inputs['From Min'].default_value = 0.2; e1.inputs['From Max'].default_value = 0.27; L.new(me_.outputs[0], e1.inputs['Value'])
                    e2 = N.new('ShaderNodeMapRange'); e2.inputs['From Min'].default_value = 0.27; e2.inputs['From Max'].default_value = 0.44; e2.inputs['To Min'].default_value = 1.0; e2.inputs['To Max'].default_value = 0.0; L.new(me_.outputs[0], e2.inputs['Value'])
                    ee_ = N.new('ShaderNodeMath'); ee_.operation = 'MULTIPLY'; L.new(e1.outputs[0], ee_.inputs[0]); L.new(e2.outputs[0], ee_.inputs[1])
                    ef = N.new('ShaderNodeMath'); ef.operation = 'MULTIPLY'; ef.inputs[1].default_value = float(os.environ.get('SALT', 0.06)); L.new(ee_.outputs[0], ef.inputs[0])
                    em_ = N.new('ShaderNodeMix'); em_.data_type = 'RGBA'; em_.inputs[7].default_value = (0.5, 0.5, 0.47, 1); L.new(ef.outputs[0], em_.inputs[0]); L.new(col, em_.inputs[6]); col = em_.outputs[2]
            if name.startswith(('boat', 'wood')):   # 木頭用久了：大片的深淺、靠下緣比較髒，不是每一塊都同一個顏色
                gw = N.new('ShaderNodeNewGeometry'); nzw = N.new('ShaderNodeTexNoise'); nzw.inputs['Scale'].default_value = 1.3; nzw.inputs['Detail'].default_value = 5.0; nzw.inputs['Roughness'].default_value = 0.62; L.new(gw.outputs['Position'], nzw.inputs['Vector'])
                grime = N.new('ShaderNodeMapRange'); grime.inputs['From Min'].default_value = 0.35; grime.inputs['From Max'].default_value = 0.7; grime.inputs['To Min'].default_value = 0.68; grime.inputs['To Max'].default_value = 1.06; L.new(nzw.outputs[0], grime.inputs['Value'])
                col = times(col, b_sock=grime.outputs[0])
            nrm_out = nm.outputs[0]
            if name == 'tile':   # 本瓦：一壟一壟的圓脊與一排排的搭接
                su = N.new('ShaderNodeSeparateXYZ'); L.new(uvd.outputs[0], su.inputs[0])
                def wave(sock, freq, pw_):
                    a_ = N.new('ShaderNodeMath'); a_.operation = 'MULTIPLY'; a_.inputs[1].default_value = freq; L.new(sock, a_.inputs[0])
                    b_ = N.new('ShaderNodeMath'); b_.operation = 'SINE'; L.new(a_.outputs[0], b_.inputs[0])
                    c_ = N.new('ShaderNodeMath'); c_.operation = 'ABSOLUTE'; L.new(b_.outputs[0], c_.inputs[0])
                    d_ = N.new('ShaderNodeMath'); d_.operation = 'POWER'; d_.inputs[1].default_value = pw_; L.new(c_.outputs[0], d_.inputs[0]); return d_.outputs[0]
                hsum = N.new('ShaderNodeMath'); hsum.operation = 'MULTIPLY_ADD'; hsum.inputs[1].default_value = 0.25; L.new(wave(su.outputs['Y'], math.pi / 0.3, 8.0), hsum.inputs[0]); L.new(wave(su.outputs['X'], math.pi / 0.25, 0.6), hsum.inputs[2])
                tb = N.new('ShaderNodeBump'); tb.inputs['Strength'].default_value = 0.9; tb.inputs['Distance'].default_value = 0.03; L.new(hsum.outputs[0], tb.inputs['Height']); L.new(nm.outputs[0], tb.inputs['Normal']); nrm_out = tb.outputs[0]

            if name == 'stone_plinth':
                # Dull mineral deposits break up low-angle skylight on the bottom course.
                # Keep pockets of slick algae and the original wet stone above the splash zone.
                toe = N.new('ShaderNodeMapRange')
                toe.interpolation_type = 'SMOOTHERSTEP'
                toe.inputs['From Min'].default_value = 0.025
                toe.inputs['From Max'].default_value = 0.17
                toe.inputs['To Min'].default_value = 1.0
                toe.inputs['To Max'].default_value = 0.0
                L.new(s2.outputs['Z'], toe.inputs['Value'])
                mottling = N.new('ShaderNodeTexNoise')
                mottling.inputs['Scale'].default_value = 1.35
                mottling.inputs['Detail'].default_value = 2.0
                L.new(g2.outputs['Position'], mottling.inputs['Vector'])
                cover = N.new('ShaderNodeMapRange')
                cover.interpolation_type = 'SMOOTHERSTEP'
                cover.inputs['From Min'].default_value = 0.27
                cover.inputs['From Max'].default_value = 0.54
                cover.inputs['To Min'].default_value = 0.12
                cover.inputs['To Max'].default_value = 0.96
                L.new(mottling.outputs['Fac'], cover.inputs['Value'])
                deposit = N.new('ShaderNodeMath')
                deposit.operation = 'MULTIPLY'
                L.new(toe.outputs['Result'], deposit.inputs[0])
                L.new(cover.outputs['Result'], deposit.inputs[1])
                worn = N.new('ShaderNodeMix')
                worn.data_type = 'FLOAT'
                L.new(deposit.outputs[0], worn.inputs[0])
                L.new(rough, worn.inputs[2])
                worn.inputs[3].default_value = 0.8
                rough = worn.outputs[0]
            L.new(col, bs.inputs['Base Color']); L.new(rough, bs.inputs['Roughness']); L.new(nrm_out, bs.inputs['Normal'])
        else:
            c, r = FLAT.get(name, ((0.2, 0.2, 0.2), 0.8)); nzf = N.new('ShaderNodeTexNoise'); nzf.inputs['Scale'].default_value = 60.0; nzf.inputs['Detail'].default_value = 5.0
            L.new(uvd.outputs[0], nzf.inputs['Vector'])
            mr = N.new('ShaderNodeMapRange'); mr.inputs['To Min'].default_value = 0.7; mr.inputs['To Max'].default_value = 1.15; L.new(nzf.outputs[0], mr.inputs['Value'])
            col = times(times(times(mr.outputs[0], b_val=c), b_sock=dc.outputs[0]), b_sock=tone.outputs['Color']); L.new(col, bs.inputs['Base Color']); bs.inputs['Roughness'].default_value = r
            bp = N.new('ShaderNodeBump'); bp.inputs['Strength'].default_value = 0.25; bp.inputs['Distance'].default_value = 0.004; L.new(nzf.outputs[0], bp.inputs['Height']); L.new(bp.outputs[0], bs.inputs['Normal'])
        out[name] = m
    return out
FORCE_V = FORCE_V | {'tile'}
mats = make_pbr()
OBN = ('street0', 'street5', 'boat', 'prow', 'street3', 'street4', 'street1', 'street6', 'street2', 'street7')
OB = {n: build_object(n, mats, origin=BOAT_POS if n == 'boat' else PROW_POS if n == 'prow' else (0, 0, 0)) for n in OBN}
def add_det(name, origin):   # 公尺為單位、順著木紋方向的 UV，每片有自己的隨機位移（每塊石頭、每片木板取到貼圖的不同位置）
    uv = []; tn_ = []
    for p in P:
        if p['obj'] != name: continue
        k_ = 0.05 if p['mat'].startswith('stone') or p['mat'] in ('tile', 'bark') else 0.03
        tc_ = [p['tone'] * (1 + RP.uniform(-k_, k_)) for _ in range(3)] + [1.0]
        if p['mat'] in ('wood_v', 'wood_v2', 'door', 'wood_post', 'wood_h', 'wood_under'):   # 木料：新舊深淺不一，有的偏灰、有的偏紅
            v_ = RP.uniform(0.8, 1.22); g_ = RP.uniform(-1, 1)
            c_ = np.array(p['pts'], dtype=float).mean(0)   # 同一戶的木料是同一批：整戶偏深或偏淺、偏灰或偏紅，戶與戶之間才看得出差別
            for hi_, (hs_, hz_, hw_) in enumerate(HOUSES):
                if (c_[0] > 0) == (hs_ > 0) and abs(c_[2] - hz_) <= hw_ / 2 and abs(c_[0]) > FX - 0.7:
                    hr_ = random.Random(hi_ * 7919 + 3); v_ *= hr_.choice((0.5, 0.62, 0.78, 0.95, 1.12)); g_ = 0.6 * g_ + 1.3 * hr_.uniform(-1, 1); break
            tc_ = [p['tone'] * v_ * (1 + 0.07 * g_), p['tone'] * v_, p['tone'] * v_ * (1 - 0.09 * g_), 1.0]
        if p['emis']: tc_ = lamp_state(p)
        tn_ += [tc_] * ((p['nu'] + 1) * (p['nv'] + 1))
        nu, nv = p['nu'], p['nv']; swap = p['mat'] not in FORCE_V and p['w'] > p['h']; ox, oy = RP.random() * 7, RP.random() * 7
        for j in range(nv + 1):
            for i in range(nu + 1):
                x, y, z = p['pts'][j * (nu + 1) + i]; um, vm = i / nu * p['w'], j / nv * p['h']
                if p['planar']: uv.append((x - origin[0] + 8, z - origin[2] + 16))
                else: uv.append((vm + ox, um + oy) if swap else (um + ox, vm + oy))
    me = OB[name].data; l = me.uv_layers.new(name='det')
    vi = np.zeros(len(me.loops), dtype=np.int32); me.loops.foreach_get('vertex_index', vi)
    l.data.foreach_set('uv', np.array(uv, dtype=np.float32)[vi].ravel())
    ca = me.color_attributes.new(name='tone', type='FLOAT_COLOR', domain='POINT'); ca.data.foreach_set('color', np.array(tn_, dtype=np.float32).ravel())
for n in OBN: add_det(n, BOAT_POS if n == 'boat' else PROW_POS if n == 'prow' else (0, 0, 0))
# A damp gunwale beads light on its rounded top. The cleat dries above the spray;
# retain its scanned roughness, with a lighter oil coat where the line runs.
applied_finish = set()
for slot in OB['prow'].material_slots:
    if slot.material is None or slot.material.name not in ('boat_cap','boat_rail'):
        continue
    applied_finish.add(slot.material.name)
    rail = slot.material.name == 'boat_cap'
    original=slot.material
    material=original.copy();material.name='rider_'+original.name
    slot.material=material
    nodes=material.node_tree.nodes;links=material.node_tree.links
    bs=next(n for n in nodes if n.type=='BSDF_PRINCIPLED')
    coord=nodes.new('ShaderNodeTexCoord')
    axes=nodes.new('ShaderNodeVectorMath');axes.operation='MULTIPLY'
    axes.inputs[1].default_value=(9.,2.8,4.);links.new(coord.outputs['Generated'],axes.inputs[0])
    texture=nodes.new('ShaderNodeTexNoise');texture.inputs['Scale'].default_value=2.5;texture.inputs['Detail'].default_value=2.8
    links.new(axes.outputs[0],texture.inputs['Vector'])
    wet=nodes.new('ShaderNodeMapRange');wet.interpolation_type='SMOOTHERSTEP'
    wet.inputs['From Min'].default_value=.32;wet.inputs['From Max'].default_value=.66
    wet.inputs['To Min'].default_value=.16 if rail else .04
    wet.inputs['To Max'].default_value=.92 if rail else .49
    links.new(texture.outputs[0],wet.inputs['Value']);links.new(wet.outputs[0],bs.inputs['Coat Weight'])
    bs.inputs['Coat Roughness'].default_value=.13 if rail else .21
    bs.inputs['Coat IOR'].default_value=1.335
assert applied_finish == {'boat_cap','boat_rail'}, applied_finish
# 兩艘船的木料都舊化：一塊塊濕的地方顏色深、帶一層水光；乾的地方有踩舊磨淡的深淺；
# 船殼貼水那一圈是深色帶綠的水垢，上緣不齊，再上面一道乾掉的淺痕——船是泡在水裡的，不是擺在鏡子上。
def weather(owner, kinds, tag):
    for slot in owner.material_slots:
        if slot.material is None or slot.material.name not in kinds: continue
        kind_ = slot.material.name; material = slot.material.copy(); material.name = tag + kind_; slot.material = material
        nodes = material.node_tree.nodes; links = material.node_tree.links
        bs = next(n for n in nodes if n.type == 'BSDF_PRINCIPLED'); src = bs.inputs['Base Color'].links[0].from_socket
        coord = nodes.new('ShaderNodeTexCoord')
        damp = nodes.new('ShaderNodeTexNoise'); damp.inputs['Scale'].default_value = 2.1; damp.inputs['Detail'].default_value = 3.0; damp.inputs['Roughness'].default_value = 0.55
        links.new(coord.outputs['Object'], damp.inputs['Vector'])
        wet = nodes.new('ShaderNodeMapRange'); wet.interpolation_type = 'SMOOTHERSTEP'
        wet.inputs['From Min'].default_value = 0.47; wet.inputs['From Max'].default_value = 0.66; wet.inputs['To Min'].default_value = 0.0
        wet.inputs['To Max'].default_value = dict(boat_deck=0.9, boat_in=0.6, oar=0.5, boat_hull=0.35, boat_roof=0.32, boat_roof_under=0.15, boat_rail=0.45, boat_cap=0.55).get(kind_, 0.4)
        links.new(damp.outputs['Fac'], wet.inputs['Value'])
        worn = nodes.new('ShaderNodeTexNoise'); worn.inputs['Scale'].default_value = 11.0; worn.inputs['Detail'].default_value = 2.0
        stretch = nodes.new('ShaderNodeVectorMath'); stretch.operation = 'MULTIPLY'; stretch.inputs[1].default_value = (1.0, 0.25, 1.0)
        links.new(coord.outputs['Object'], stretch.inputs[0]); links.new(stretch.outputs[0], worn.inputs['Vector'])
        shade = nodes.new('ShaderNodeMapRange'); shade.inputs['From Min'].default_value = 0.3; shade.inputs['From Max'].default_value = 0.75
        shade.inputs['To Min'].default_value = 0.72; shade.inputs['To Max'].default_value = 1.22; links.new(worn.outputs['Fac'], shade.inputs['Value'])
        tone_ = nodes.new('ShaderNodeMix'); tone_.data_type = 'RGBA'; tone_.blend_type = 'MULTIPLY'; tone_.inputs[0].default_value = 1.0
        grey = nodes.new('ShaderNodeCombineColor'); [links.new(shade.outputs[0], grey.inputs[i]) for i in range(3)]
        links.new(src, tone_.inputs[6]); links.new(grey.outputs[0], tone_.inputs[7])
        soak = nodes.new('ShaderNodeMix'); soak.data_type = 'RGBA'; soak.blend_type = 'MULTIPLY'; soak.inputs[7].default_value = (0.5, 0.47, 0.43, 1)
        links.new(wet.outputs[0], soak.inputs[0]); links.new(tone_.outputs[2], soak.inputs[6]); out = soak.outputs[2]
        coat = wet.outputs[0]
        if kind_ == 'boat_hull':
            geo = nodes.new('ShaderNodeNewGeometry'); xyz = nodes.new('ShaderNodeSeparateXYZ'); links.new(geo.outputs['Position'], xyz.inputs[0])
            edge = nodes.new('ShaderNodeTexNoise'); edge.inputs['Scale'].default_value = 5.5; edge.inputs['Detail'].default_value = 4.0; links.new(geo.outputs['Position'], edge.inputs['Vector'])
            lift = nodes.new('ShaderNodeMath'); lift.operation = 'MULTIPLY_ADD'; lift.inputs[1].default_value = -0.09; links.new(edge.outputs['Fac'], lift.inputs[0]); links.new(xyz.outputs['Z'], lift.inputs[2])
            slime = nodes.new('ShaderNodeMapRange'); slime.interpolation_type = 'SMOOTHERSTEP'; slime.inputs['From Min'].default_value = 0.035; slime.inputs['From Max'].default_value = 0.075; slime.inputs['To Min'].default_value = 1.0; slime.inputs['To Max'].default_value = 0.0
            links.new(lift.outputs[0], slime.inputs['Value'])     # 水線以上七八公分內是水垢
            mark = nodes.new('ShaderNodeMix'); mark.data_type = 'RGBA'; mark.blend_type = 'MULTIPLY'; mark.inputs[7].default_value = (0.3, 0.36, 0.27, 1)
            links.new(slime.outputs[0], mark.inputs[0]); links.new(out, mark.inputs[6])
            dry0 = nodes.new('ShaderNodeMapRange'); dry0.inputs['From Min'].default_value = 0.075; dry0.inputs['From Max'].default_value = 0.095; links.new(lift.outputs[0], dry0.inputs['Value'])
            dry1 = nodes.new('ShaderNodeMapRange'); dry1.inputs['From Min'].default_value = 0.095; dry1.inputs['From Max'].default_value = 0.17; dry1.inputs['To Min'].default_value = 1.0; dry1.inputs['To Max'].default_value = 0.0; links.new(lift.outputs[0], dry1.inputs['Value'])
            line_ = nodes.new('ShaderNodeMath'); line_.operation = 'MULTIPLY'; links.new(dry0.outputs[0], line_.inputs[0]); links.new(dry1.outputs[0], line_.inputs[1])
            pale = nodes.new('ShaderNodeMath'); pale.operation = 'MULTIPLY'; pale.inputs[1].default_value = 0.22; links.new(line_.outputs[0], pale.inputs[0])
            salt = nodes.new('ShaderNodeMix'); salt.data_type = 'RGBA'; salt.inputs[7].default_value = (0.42, 0.4, 0.36, 1); links.new(pale.outputs[0], salt.inputs[0]); links.new(mark.outputs[2], salt.inputs[6]); out = salt.outputs[2]
            both = nodes.new('ShaderNodeMath'); both.operation = 'MAXIMUM'; links.new(wet.outputs[0], both.inputs[0]); links.new(slime.outputs[0], both.inputs[1]); coat = both.outputs[0]
        links.new(out, bs.inputs['Base Color'])
        if not bs.inputs['Coat Weight'].links: links.new(coat, bs.inputs['Coat Weight']); bs.inputs['Coat Roughness'].default_value = 0.12; bs.inputs['Coat IOR'].default_value = 1.335
weather(OB['prow'], ('boat_deck', 'boat_in', 'oar', 'boat_hull'), 'rider_')
weather(OB['boat'], ('boat_deck', 'boat_in', 'oar', 'boat_hull', 'boat_roof', 'boat_roof_under', 'boat_rail', 'boat_cap'), 'moored_')


# ---------------------------------------------------------------- 3. 柳葉：真的葉片卡（LeafSet013），一枝一枝掛下來
def willow_leaves():
    op = np.asarray(__import__('PIL.Image', fromlist=['Image']).open(os.path.join(TEX, 'LeafSet013', 'LeafSet013_Opacity.jpg')).convert('L').resize((512, 256))) > 100
    # 找出貼圖裡每片葉子的範圍（連通區塊的外框）
    lab = np.zeros(op.shape, int); boxes = []; cur = 0
    for y0 in range(0, 256, 2):
        for x0 in range(0, 512, 2):
            if op[y0, x0] and not lab[y0, x0]:
                cur += 1; st_ = [(y0, x0)]; lab[y0, x0] = cur; ys, xs = [y0], [x0]
                while st_:
                    y, x = st_.pop()
                    for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                        yy, xx = y + dy, x + dx
                        if 0 <= yy < 256 and 0 <= xx < 512 and op[yy, xx] and not lab[yy, xx]: lab[yy, xx] = cur; st_.append((yy, xx)); ys.append(yy); xs.append(xx)
                if len(ys) > 400: boxes.append((min(xs) / 512, 1 - (max(ys) + 1) / 256, (max(xs) + 1) / 512, 1 - min(ys) / 256))
    print('leaf boxes', len(boxes))
    V, F, UV, TW = [], [], [], []
    rl = random.Random(31)
    def leaf(px, py, pz, ll, lw, yaw, droop):
        dx, dz, dy = math.cos(yaw) * math.cos(droop), math.sin(yaw) * math.cos(droop), -math.sin(droop)
        sx, sz = -math.sin(yaw), math.cos(yaw); b = len(V); bx = boxes[rl.randrange(len(boxes))]
        V.extend([(px - sx * lw, py, pz - sz * lw), (px + sx * lw, py, pz + sz * lw), (px + dx * ll + sx * lw, py + dy * ll, pz + dz * ll + sz * lw), (px + dx * ll - sx * lw, py + dy * ll, pz + dz * ll - sz * lw)])
        F.append((b, b + 1, b + 2, b + 3)); UV.extend([(bx[0], bx[1]), (bx[2], bx[1]), (bx[2], bx[3]), (bx[0], bx[3])])   # 葉柄在貼圖下緣、葉尖在上
    for (ax, ay, az, ln) in ([] if MODELS_ON else WILLOW):   # 有掃描的樹時不再掛自製的柳條
        if rl.random() < 0.14: continue                      # 有些掛點是空的：一叢一叢，中間看得到天
        for _ in range(rl.choice((3, 5, 6, 8))):
            x, y, z = ax + rl.uniform(-0.18, 0.18), ay - rl.uniform(0, 0.15), az + rl.uniform(-0.18, 0.18)
            L_ = ln * (0.3 + 0.75 * rl.random() ** 0.6); out_a = rl.uniform(0, 6.28); out_k = rl.uniform(0.05, 0.25) * min(L_, 2.0); bend = rl.uniform(-0.1, 0.1)
            n = max(4, int(L_ / 0.024)); prev = None; ph = rl.uniform(0, 6.28); gp = rl.uniform(0.3, 0.75)
            for i in range(n + 1):
                t = i / n; e = 1 - math.exp(-3.5 * t)
                px, py, pz = x + math.cos(out_a) * out_k * e + bend * t * t, y - L_ * t, z + math.sin(out_a) * out_k * e
                if prev is not None and i % 3 == 0:   # 細枝（每三節一段）
                    w = 0.0021 * (1.25 - 0.6 * t)
                    for wx, wz in ((w, 0.0), (0.0, w)):   # 兩片交叉：從哪一側看都有粗細
                        b = len(V); V.extend([(prev[0] - wx, prev[1], prev[2] - wz), (prev[0] + wx, prev[1], prev[2] + wz), (px + wx, py, pz + wz), (px - wx, py, pz - wz)]); TW.append(len(F)); F.append((b, b + 1, b + 2, b + 3)); UV.extend([(0.002, 0.002)] * 4)
                if i % 3 == 0: prev = (px, py, pz)
                if i == 0 or math.sin(i * 0.31 + ph) > gp: continue      # 枝條上一段有葉、一段稀
                ll = rl.uniform(0.045, 0.075); leaf(px, py, pz, ll, ll * rl.uniform(0.075, 0.1), rl.uniform(0, 6.28), rl.uniform(0.9, 1.45))
    for c, r in PLANTS:   # 盆栽：從中心往上往外長的一片片葉子
        for _ in range(int(70 * max(r, 0.04) / 0.08)):
            a_, e_ = rl.uniform(0, 6.28), rl.uniform(-1.25, 0.25); q = rl.uniform(0, 0.55) * r
            ll = rl.uniform(0.05, 0.085) * max(0.7, r / 0.09)
            leaf(c[0] + math.cos(a_) * q, c[1] - r * 0.5 + rl.uniform(0, r), c[2] + math.sin(a_) * q, ll, ll * rl.uniform(0.16, 0.24), a_ + rl.uniform(-0.6, 0.6), e_)
    # 水面上的落葉：貼著石岸與船邊聚成幾小群，水路中間零星幾片
    def afloat(x, z):
        ll = rl.uniform(0.05, 0.08); leaf(x, 0.006 + rl.uniform(0, 0.003), z, ll, ll * rl.uniform(0.09, 0.14), rl.uniform(0, 6.28), rl.uniform(-0.03, 0.03))
    for _ in range(26):
        sd = rl.choice((-1, 1)); zc = rl.uniform(-27, 5.5); xc = sd * (CANAL - rl.uniform(0.05, 0.3))
        if sd > 0 and NZ0 - 0.6 < zc < NZ1 + 0.6: continue
        for _k in range(rl.randint(3, 11)): afloat(xc - sd * abs(rl.gauss(0, 0.16)), zc + rl.gauss(0, 0.45))
    for _ in range(40): afloat(rl.uniform(-CANAL + 0.4, CANAL - 0.4), rl.uniform(-27, 5.5))
    me = bpy.data.meshes.new('willow'); me.from_pydata([(v[0], -v[2], v[1]) for v in V], [], F); me.update()
    l = me.uv_layers.new(name='UVMap'); vi = np.zeros(len(me.loops), dtype=np.int32); me.loops.foreach_get('vertex_index', vi); l.data.foreach_set('uv', np.array(UV, dtype=np.float32)[vi].ravel())
    m = bpy.data.materials.new('leaf'); bs = principled(m); nt = m.node_tree; N = nt.nodes; L = nt.links
    tc = N.new('ShaderNodeTexImage'); tc.image = tex_img('LeafSet013', 'Color', True); to = N.new('ShaderNodeTexImage'); to.image = tex_img('LeafSet013', 'Opacity')
    hs = N.new('ShaderNodeHueSaturation'); hs.inputs['Saturation'].default_value = 0.6; hs.inputs['Value'].default_value = 0.3; L.new(tc.outputs[0], hs.inputs['Color'])
    L.new(hs.outputs[0], bs.inputs['Base Color']); L.new(to.outputs[0], bs.inputs['Alpha']); bs.inputs['Roughness'].default_value = 0.5
    try: bs.inputs['Transmission Weight'].default_value = 0.0; bs.inputs['Subsurface Weight'].default_value = 0.0
    except Exception: pass
    # 葉片透光：背面被燈照到時，正面也亮一點
    out_ = next(n for n in N if n.type == 'OUTPUT_MATERIAL'); tl = N.new('ShaderNodeBsdfTranslucent'); L.new(hs.outputs[0], tl.inputs['Color'])
    tp = N.new('ShaderNodeBsdfTransparent'); add = N.new('ShaderNodeMixShader'); add.inputs[0].default_value = 0.22; L.new(bs.outputs[0], add.inputs[1]); L.new(tl.outputs[0], add.inputs[2])
    mxa = N.new('ShaderNodeMixShader'); L.new(to.outputs[0], mxa.inputs[0]); L.new(tp.outputs[0], mxa.inputs[1]); L.new(add.outputs[0], mxa.inputs[2]); L.new(mxa.outputs[0], out_.inputs['Surface'])
    me.materials.append(m)
    tm_ = bpy.data.materials.new('twig'); tb_ = principled(tm_); tb_.inputs['Base Color'].default_value = (0.035, 0.03, 0.022, 1); tb_.inputs['Roughness'].default_value = 0.7; me.materials.append(tm_)
    mi_ = np.zeros(len(F), dtype=np.int32); mi_[TW] = 1; me.polygons.foreach_set('material_index', mi_)
    ob = bpy.data.objects.new('willow', me); bpy.context.collection.objects.link(ob); print('willow leaves quads', len(F)); return ob, V, F
WIL, LEAF_V, LEAF_F = willow_leaves()

# ---------------------------------------------------------------- 3b. 掃描的石牆與模型（Poly Haven，CC0）
from mathutils import Matrix, Vector, Euler
import glob as _glob
MODELS = os.environ.get('MODEL_DIR') or os.path.join(ROOT, 'blender', 'models', 'cache')   # 先跑 blender/models/fetch.py
WALL_UP, WALL_LO = os.environ.get('WALL_UP', 'japanese_stone_wall'), os.environ.get('WALL_LO', 'mossy_stone_wall')
WALL_SZ, WALL_SZ_LO = float(os.environ.get('WALL_SZ', 1.7)), float(os.environ.get('WALL_SZ_LO', 1.5))
def relief(asset):   # 掃描的位移圖讀成陣列，自己在網格頂點上取樣（兩種石頭要在同一面牆上接起來）
    im = tex_img(asset, 'Displacement'); w_, h_ = im.size; a_ = np.empty(w_ * h_ * 4, dtype=np.float32); im.pixels.foreach_get(a_); a_ = a_.reshape(h_, w_, 4)[..., 0]
    def at(u, v):
        x = (u % 1.0) * w_ - 0.5; y = (v % 1.0) * h_ - 0.5; x0 = np.floor(x).astype(int); y0 = np.floor(y).astype(int); fx = x - x0; fy = y - y0
        g = lambda i, j: a_[j % h_, i % w_]
        return (g(x0, y0) * (1 - fx) + g(x0 + 1, y0) * fx) * (1 - fy) + (g(x0, y0 + 1) * (1 - fx) + g(x0 + 1, y0 + 1) * fx) * fy
    return at
FIT_TONE = float(os.environ.get('FIT_TONE', 1.35))
FITTED = os.environ.get('QUAY', 'scan') == 'fitted'   # 上段：掃描的花崗石牆整面位移（預設）／逐塊砌的多邊形石
def fitted_quay(name, X, Z, Y, nx, nz):
    """Fit individual quarried stones above the older, wetter foundation."""
    x0, z0 = X[0, 0], Z[0, 0]
    dx, dz = X[0, -1] - x0, Z[0, -1] - z0
    length = math.hypot(dx, dz)
    if length < .20:
        return
    tx, tz = dx / length, dz / length
    top = float(np.max(Y)) - .005
    base = .36
    if top < base + .10:
        return
    rng = random.Random(715 + sum((i+1)*ord(c) for i,c in enumerate(name)))
    width = .47
    height = .27
    across, rows = max(1, round(length/width)), max(1, round((top-base)/height))
    sites = {}
    for row in range(rows):
        for col in range(across):
            sites[row,col] = (col+.5+(.16 if row%2 else -.16)+rng.uniform(-.23,.23),
                              row+.5+rng.uniform(-.24,.24))
    def clip(poly, a, b, offset):
        result = []
        for p, q in zip(poly,poly[1:]+poly[:1]):
            fp, fq = a*p[0]+b*p[1]-offset, a*q[0]+b*q[1]-offset
            if fp <= 0:
                result.append(p)
            if (fp <= 0) != (fq <= 0):
                t = fp/(fp-fq)
                result.append((p[0]+t*(q[0]-p[0]),p[1]+t*(q[1]-p[1])))
        return result
    verts, uvs, faces, tones, indices = [], [], [], [], []
    for (row,col),(sx,sy) in sites.items():
        poly = [(max(0,col-2),max(0,row-2)),(min(across,col+3),max(0,row-2)),
                (min(across,col+3),min(rows,row+3)),(max(0,col-2),min(rows,row+3))]
        for rr in range(max(0,row-2),min(rows,row+3)):
            for cc in range(max(0,col-2),min(across,col+3)):
                if (rr,cc) == (row,col):
                    continue
                ax,ay = sites[rr,cc]
                poly = clip(poly,ax-sx,ay-sy,(ax*ax+ay*ay-sx*sx-sy*sy)/2)
        # All cells share their polygon boundaries. Cutting each corner leaves small
        # pockets of pointing while most of the joints stay tight.
        poly = [(x*length/across, base+y*(top-base)/rows) for x,y in poly]
        if len(poly)<3:
            continue
        cx=sum(x for x,y in poly)/len(poly); cy=sum(y for x,y in poly)/len(poly)
        edge=[]
        for j,(x,y) in enumerate(poly):
            for near in (poly[j-1],poly[(j+1)%len(poly)]):
                ax,ay=near; dist=max(1e-6,math.hypot(ax-x,ay-y))
                cut=min(.22,rng.uniform(.006,.027)/dist)
                edge.append((x+(ax-x)*cut,y+(ay-y)*cut))
        spread=rng.uniform(.025,.070); tilt_x,tilt_y=rng.uniform(-.08,.08),rng.uniform(-.055,.055)
        tone=rng.uniform(.80,1.20)*FIT_TONE; warmth=rng.uniform(.94,1.05)
        angle=rng.uniform(-1.2,1.2); uoff=rng.uniform(0,8); voff=rng.uniform(0,8)
        def vertex(x,y,relief):
            undulate=.023*math.sin((z0+tz*x)*.8+nx)*max(0,1-(y-base)/.25)
            Y_=y+undulate
            verts.append((x0+tx*x+nx*relief,-(z0+tz*x+nz*relief),Y_))
            uvs.append((uoff+x*math.cos(angle)-y*math.sin(angle),voff+x*math.sin(angle)+y*math.cos(angle)))
            tones.append((tone*warmth,tone,tone/warmth,1))
            return len(verts)-1
        rings=[]
        for shrink,off in [(0.,-.026),(.007,spread-.015),(.022,spread)]:
            vs=[]
            for x,y in edge:
                dist=max(.045,math.hypot(x-cx,y-cy))
                f=min(.48,shrink/dist)
                vs.append(vertex(x+(cx-x)*f,y+(cy-y)*f,off+tilt_x*(x-cx)+tilt_y*(y-cy)+rng.uniform(-.006,.006)))
            rings.append(vs)
        center=vertex(cx,cy,spread+rng.uniform(.006,.018))
        mat=rng.choices((0,1,2),weights=(.58,.25,.17))[0]
        for j in range(len(edge)):
            k=(j+1)%len(edge)
            for a,b in zip(rings,rings[1:]):
                faces.append((a[j],a[k],b[k],b[j]));indices.append(mat)
            faces.append((rings[-1][j],rings[-1][k],center));indices.append(mat)
    if not faces:
        return
    if nx*tz-nz*tx > 0:
        faces=[q[::-1] for q in faces]
    mesh=bpy.data.meshes.new(name+'_stones');mesh.from_pydata(verts,[],faces);mesh.update()
    for mname in ('stone_block','stone_quartz','stone_lichen'):
        mesh.materials.append(mats[mname])
    mesh.polygons.foreach_set('material_index',np.asarray(indices,dtype=np.int32))
    lv=np.empty(len(mesh.loops),dtype=np.int32);mesh.loops.foreach_get('vertex_index',lv)
    blank=mesh.uv_layers.new(name='UVMap');blank.data.foreach_set('uv',np.full(len(lv)*2,1./EA,dtype=np.float32))
    uv=mesh.uv_layers.new(name='det');uv.data.foreach_set('uv',np.asarray(uvs,dtype=np.float32)[lv].ravel())
    bc=mesh.color_attributes.new(name='tone',type='FLOAT_COLOR',domain='POINT')
    bc.data.foreach_set('color',np.asarray(tones,dtype=np.float32).ravel())
    ob=bpy.data.objects.new(mesh.name,mesh);bpy.context.collection.objects.link(ob)
def relief_sheet(name, X, Z, Y, nx, nz, u, v, flip):
    """一面掃描石牆：X、Z、Y 是還沒推出去的網格（three.js 座標），(nx, nz) 是朝水面的法線，u、v 是公尺。
    貼水往上約四十公分是一圈略微凸出的根石（長青苔的小塊石、縫很深），上面是亂積的花崗石；頂點照各自的位移圖真的推出去。"""
    du, dl = float(os.environ.get('WALLD', 0.085)), float(os.environ.get('WALLD_LO', 0.05))
    line = 0.39 + 0.03 * np.sin(Z * 0.83 + 1.7 * nx) + 0.018 * np.sin(Z * 2.9 + X * 1.3 + 0.6)   # 根石頂的高度沿著水路略有起伏
    UPR = RELIEF_UP(u / WALL_SZ, v / WALL_SZ)
    if WALL_UP == 'stone_wall_04' and float(os.environ.get('JOINTS', 1)) > 0: UPR = np.maximum(UPR, .53 + .035 * np.sin(.85 * Z + .6 * nx) * np.cos(2.3 * Y))
    m = np.clip((Y - line + 0.03) / 0.06, 0, 1); m = m * m * (3 - 2 * m)   # 0 根石 → 1 上段
    d = (dl * (RELIEF_LO(u / WALL_SZ_LO, v / WALL_SZ_LO) - 0.5) + float(os.environ.get('PLINTH_OUT', 0.03))) * (1 - m) + du * (UPR - 0.5 + 0.16 * np.sin(1.9 * u + 2.3 * np.sin(1.3 * v + .4 * nx)) * np.sin(2.6 * v + 1.1 * np.sin(.7 * u))) * m
    if FITTED:
        fitted_quay(name, X, Z, Y, nx, nz)
        d = d * (1 - m) - .012 * m
    co = np.stack([X + nx * d, -(Z + nz * d), Y], -1).reshape(-1, 3).astype(np.float32)
    nv, nu = X.shape[0] - 1, X.shape[1] - 1
    idx = (np.arange(nv)[:, None] * (nu + 1) + np.arange(nu)[None, :]).ravel()
    quads = np.stack([idx, idx + 1, idx + nu + 2, idx + nu + 1], 1).astype(np.int32)
    if flip: quads = quads[:, ::-1].copy()
    me = bpy.data.meshes.new(name); me.vertices.add(len(co)); me.vertices.foreach_set('co', co.ravel())
    me.loops.add(quads.size); me.loops.foreach_set('vertex_index', quads.ravel()); me.polygons.add(len(quads))
    me.polygons.foreach_set('loop_start', np.arange(0, quads.size, 4, dtype=np.int32)); me.polygons.foreach_set('loop_total', np.full(len(quads), 4, dtype=np.int32))
    me.polygons.foreach_set('use_smooth', np.ones(len(quads), dtype=bool))
    me.materials.append(mats['stone_joint' if FITTED else 'stone_canal']); me.materials.append(mats['stone_plinth'])
    me.polygons.foreach_set('material_index', (m.ravel()[quads].mean(1) < 0.5).astype(np.int32)); me.update(calc_edges=True)
    lv = quads.ravel(); det = np.stack([u.ravel(), v.ravel()], -1).astype(np.float32)
    l0 = me.uv_layers.new(name='UVMap'); l0.data.foreach_set('uv', np.full(len(lv) * 2, 1.0 / EA, dtype=np.float32))
    l1 = me.uv_layers.new(name='det'); l1.data.foreach_set('uv', det[lv].ravel())
    ca = me.color_attributes.new(name='tone', type='FLOAT_COLOR', domain='POINT'); ca.data.foreach_set('color', np.ones(len(co) * 4, dtype=np.float32))
    ob = bpy.data.objects.new(name, me); bpy.context.collection.objects.link(ob); return ob
def canal_walls():
    """護岸：網格細到 2 cm（遠處放粗），石塊凸出來、灰縫凹進去——縫是影子，不是畫上去的黑線。橋後一直到彎道都是同一種石頭、同一個尺度。"""
    global RELIEF_UP, RELIEF_LO
    RELIEF_UP, RELIEF_LO = relief(WALL_UP), relief(WALL_LO)
    for k, (s_, za, zb) in enumerate(SPANS):
        res = 0.02 if za > -18 else 0.04 if za > -40 else 0.08; yb, yt = -0.45, Y0 - 0.005
        nu = max(2, int((za - zb) / res)); nv = max(2, int((yt - yb) / res)); off = RP.random() * 5
        U, Vv = np.meshgrid(np.linspace(0, 1, nu + 1), np.linspace(0, 1, nv + 1))
        z = za - U * (za - zb); y = yb + Vv * (yt - yb)
        along = U * (za - zb); u = along + off; v = y - yb + 0.37
        u = u + 0.34 * np.sin(0.41 * u + 1.7 * k) + 0.12 * np.sin(1.13 * u + 0.9 * k)   # 同一張掃描沿牆拉寬擠窄一成多：每一輪石頭寬窄不同，看不出每 1.7 公尺重複
        if s_ == -1 and abs(za - 3.0) < 0.02:   # 修補過的一段：同一種石頭、砌得比較密
            u = off + along * 1.13; v = v * 1.20 + 0.91 + 0.024 * along
        relief_sheet('cwall%d' % k, np.full_like(z, s_ * (CANAL - 0.012)), z, y, -float(s_), 0.0, u, v, s_ > 0)
        b = len(LEAF_V); xw = s_ * (CANAL - 0.012); LEAF_V.extend([(xw, yb, za), (xw, yb, zb), (xw, yt, zb), (xw, yt, za)]); LEAF_F.append((b, b + 1, b + 2, b + 3))
    for k, ((A, B, C, D), toward) in enumerate(QUAYS):   # 彎道那兩戶腳下的護岸：斜的、不順著水路，一樣用掃描石牆推出凹凸
        A, B, C, D = (np.array(q, dtype=float) for q in (A, B, C, D)); L = float(np.linalg.norm(B - A)); H = float(D[1] - A[1])
        rs_ = 0.02 if A[2] > -18 else 0.05; nu = max(2, int(L / rs_)); nv = max(2, int(H / rs_)); U, Vv = np.meshgrid(np.linspace(0, 1, nu + 1), np.linspace(0, 1, nv + 1))
        Pt = (A[None, None] * (1 - U[..., None]) + B[None, None] * U[..., None]) * (1 - Vv[..., None]) + (D[None, None] * (1 - U[..., None]) + C[None, None] * U[..., None]) * Vv[..., None]
        n = np.cross(B - A, D - A); n[1] = 0; n /= np.linalg.norm(n); mid = (A + B) / 2
        aim = np.array((toward[0] - mid[0], 0, toward[1] - mid[2])) if toward else np.array((0, 0, 1.0))   # 朝水的那一側（彎道的護岸朝橋）
        if n @ aim < 0: n = -n
        relief_sheet('quay%d' % k, Pt[..., 0], Pt[..., 2], Pt[..., 1], float(n[0]), float(n[2]), U * L + 3.1 * k, Pt[..., 1] + 0.82, False)
    print('canal walls', len(SPANS), 'bend quays', len(QUAYS))
def bridge_faces():   # 橋的兩個立面：和護岸同一種石頭、同樣照位移圖推出凹凸，拱洞挖掉
    SZ = WALL_SZ; dt = bpy.data.textures.new('walldisp', 'IMAGE'); dt.image = tex_img(WALL_UP, 'Displacement'); dt.extension = 'REPEAT'; r = 2.3; res = 0.02
    deck = lambda x: 2.2 + (1 - (x / 4.6) ** 2) * 0.75
    for k, (zf, facing) in enumerate(((-29.0, 1), (-31.4, -1))):
        nu, nv = int(9.2 / res), int(3.2 / res)
        U, Vv = np.meshgrid(np.linspace(-4.6, 4.6, nu + 1), np.linspace(-0.25, 2.95, nv + 1))
        top = deck(U) - 0.02; y = np.minimum(Vv, top)
        co = np.stack([U, np.full_like(U, -zf), y], -1).reshape(-1, 3).astype(np.float32)
        idx = (np.arange(nv)[:, None] * (nu + 1) + np.arange(nu)[None, :]).ravel()
        quads = np.stack([idx, idx + 1, idx + nu + 2, idx + nu + 1], 1).astype(np.int32)
        cx = co[quads][:, :, 0].mean(1); cy = co[quads][:, :, 2].mean(1); flat = (co[quads][:, :, 2].max(1) - co[quads][:, :, 2].min(1)) < 1e-4
        keep = (np.hypot(cx, cy) > r + 0.02) & ~flat          # 拱洞裡的、被橋面削平的都不要
        quads = quads[keep]
        if facing < 0: quads = quads[:, ::-1].copy()
        me = bpy.data.meshes.new('bface%d' % k); me.vertices.add(len(co)); me.vertices.foreach_set('co', co.ravel())
        me.loops.add(quads.size); me.loops.foreach_set('vertex_index', quads.ravel()); me.polygons.add(len(quads))
        me.polygons.foreach_set('loop_start', np.arange(0, quads.size, 4, dtype=np.int32)); me.polygons.foreach_set('loop_total', np.full(len(quads), 4, dtype=np.int32))
        me.polygons.foreach_set('use_smooth', np.ones(len(quads), dtype=bool)); me.update(calc_edges=True)
        det = np.stack([(U + 7.3 + 3.1 * k).ravel(), (y + 0.9).ravel()], -1).astype(np.float32); lv = quads.ravel()
        l0 = me.uv_layers.new(name='UVMap'); l0.data.foreach_set('uv', np.full(len(lv) * 2, 1.0 / EA, dtype=np.float32))
        l1 = me.uv_layers.new(name='det'); l1.data.foreach_set('uv', det[lv].ravel())
        l2 = me.uv_layers.new(name='disp'); l2.data.foreach_set('uv', (det[lv] / SZ).ravel())
        ca = me.color_attributes.new(name='tone', type='FLOAT_COLOR', domain='POINT'); ca.data.foreach_set('color', np.ones(len(co) * 4, dtype=np.float32))
        me.materials.append(mats['stone_canal']); ob = bpy.data.objects.new('bface%d' % k, me); bpy.context.collection.objects.link(ob)
        md = ob.modifiers.new('relief', 'DISPLACE'); md.texture = dt; md.texture_coords = 'UV'; md.uv_layer = 'disp'; md.direction = 'Y'; md.strength = -facing * float(os.environ.get('WALLD', 0.085)); md.mid_level = 0.5
    print('bridge faces')
_MC, _BASE, EXTRA = {}, {}, []
def load_model(name):   # 匯入一次，之後每次擺放都是同一份網格的分身（不佔額外記憶體）
    if name not in _MC:
        before = set(bpy.data.objects); bpy.ops.import_scene.gltf(filepath=_glob.glob(os.path.join(MODELS, name, '*.gltf'))[0])
        new = [o for o in bpy.data.objects if o not in before]; bpy.context.view_layer.update(); parts = {}
        for o in new:
            if o.type == 'MESH': o.data.transform(o.matrix_world); parts[o.name] = o.data
        for o in new: bpy.data.objects.remove(o, do_unlink=True)
        _MC[name] = parts
    return _MC[name]
def put(name, pos, yaw=0.0, scale=1.0, parts=None, origin='bbox', tilt=(0.0, 0.0), solid=False):
    """把模型放到世界座標 pos（y 朝上）。parts：只用其中幾件（植物、石頭那種一組多株的資產）。origin='bbox' 以外框底面中心為準，'model' 用模型自己的原點"""
    M_ = load_model(name); names = list(parts) if parts else sorted(M_); key = (name, tuple(names), origin)
    if key not in _BASE:
        if origin == 'model': _BASE[key] = (0.0, 0.0, 0.0)
        else:
            lo = np.full(3, 1e9); hi = np.full(3, -1e9)
            for n_ in names:
                a_ = np.empty(len(M_[n_].vertices) * 3, dtype=np.float32); M_[n_].vertices.foreach_get('co', a_); a_ = a_.reshape(-1, 3); lo = np.minimum(lo, a_.min(0)); hi = np.maximum(hi, a_.max(0))
            _BASE[key] = (float(lo[0] + hi[0]) / 2, float(lo[1] + hi[1]) / 2, float(lo[2]))
    bx_, by_, bz_ = _BASE[key]
    M = Matrix.Translation((pos[0], -pos[2], pos[1])) @ Euler((tilt[0], tilt[1], yaw)).to_matrix().to_4x4() @ Matrix.Scale(scale, 4) @ Matrix.Translation((-bx_, -by_, -bz_))
    out = []
    for n_ in names:
        ob = bpy.data.objects.new(n_, M_[n_]); ob.matrix_world = M; bpy.context.collection.objects.link(ob); out.append(ob)
        if solid: EXTRA.append((ob, scale))
    return out
if MODELS_ON:
    canal_walls(); bridge_faces()
    exec(compile(open(os.path.join(ROOT, 'blender', 'dress.py'), encoding='utf-8').read(), 'dress.py', 'exec'))

# ---------------------------------------------------------------- 4. 場景：水面、霧、天光
for s in (-1, 1):
    helper_box('block%d' % s, (s * (FX + 6.45), 2.5, -30), (10, 7.5, 90), (0.02, 0.02, 0.02, 1))
    if s < 0: helper_box('bank%d' % s, (s * (CANAL + 5.02), Y0 / 2 - 0.06, -30), (10, Y0, 90), (0.1, 0.1, 0.1, 1))
    else:   # 右岸有下水石階的凹口：遮擋塊要讓開
        helper_box('bankA', (CANAL + 5.02, Y0 / 2 - 0.06, (NZ0 - 75) / 2), (10, Y0, NZ0 + 75 - 0.04), (0.1, 0.1, 0.1, 1))
        helper_box('bankB', (CANAL + 5.02, Y0 / 2 - 0.06, (NZ1 + 15) / 2), (10, Y0, 15 - NZ1 - 0.04), (0.1, 0.1, 0.1, 1))
        helper_box('bankC', (NX + 5.02, Y0 / 2 - 0.06, (NZ0 + NZ1) / 2), (10, Y0, NZ1 - NZ0 + 0.2), (0.1, 0.1, 0.1, 1))
helper_box('bed', (0, -0.6, -30), (CANAL * 2 + 2, 0.1, 96), (0.01, 0.012, 0.012, 1))
# 運河盡頭：霧裡一排高低不一的屋頂剪影把視線收住（沒有它，拱洞裡看出去是一片發白的天）
_rs = random.Random(77); _x = -15.0
while _x < 15.0:
    _w = _rs.uniform(3.2, 6.0); _h = _rs.uniform(3.6, 4.8);   # 不高過石橋的欄杆：只在拱洞裡看得到
    _z = -72.0 - _rs.uniform(0, 5.0); _d = 7.0
    helper_box('far%d' % int(_x * 10), (_x + _w / 2, _h / 2 - 0.3, _z), (_w + 0.5, _h + 0.6, _d), (0.02, 0.02, 0.022, 1))
    # 屋頂：屋脊順著街走的切妻（從運河看過去是一道平的屋脊線，不是尖錐）
    _e = _h + 0.3; _rh = _rs.uniform(0.9, 1.3); _xa, _xb, _ya, _yb = _x - 0.5, _x + _w + 0.5, -_z - _d / 2 - 0.5, -_z + _d / 2 + 0.5
    _m = bpy.data.meshes.new('roof'); _m.from_pydata([(_xa, _ya, _e), (_xb, _ya, _e), (_xb, _yb, _e), (_xa, _yb, _e), (_xa, -_z, _e + _rh), (_xb, -_z, _e + _rh)], [], [(0, 1, 5, 4), (2, 3, 4, 5), (1, 2, 5), (3, 0, 4), (3, 2, 1, 0)]); _m.update()
    _m.materials.append(bpy.data.materials['far%d' % int(_x * 10)]); bpy.context.collection.objects.link(bpy.data.objects.new('roof', _m))
    _x += _w
bpy.ops.mesh.primitive_plane_add(size=1, location=(0.42, 30, 0.0)); wat = bpy.context.active_object; wat.name = 'water'; wat.scale = (CANAL * 2 + 0.86, 96, 1)   # 靜止的鏡面水：漣漪由網頁端即時扭曲
wm_ = bpy.data.materials.new('water'); wb = principled(wm_); wb.inputs['Base Color'].default_value = (0.012, 0.016, 0.014, 1); wb.inputs['Roughness'].default_value = float(os.environ.get('WROUGH', 0.03))
try: wb.inputs['IOR'].default_value = 1.33; wb.inputs['Specular IOR Level'].default_value = 0.5
except Exception: pass
WN = wm_.node_tree.nodes; WL = wm_.node_tree.links; wg = WN.new('ShaderNodeNewGeometry'); wmp = WN.new('ShaderNodeMapping'); wmp.inputs['Scale'].default_value = (1.0, 0.55, 1.0); WL.new(wg.outputs['Position'], wmp.inputs[0])
wn1 = WN.new('ShaderNodeTexNoise'); wn1.inputs['Scale'].default_value = 5.0; wn1.inputs['Detail'].default_value = 3.0; wn1.inputs['Roughness'].default_value = 0.55; WL.new(wmp.outputs[0], wn1.inputs['Vector'])
# 兩層：慢的大起伏＋細碎的小波；小波只佔一小部分（太多會把倒影打成一格一格的鏡片）
wmp2 = WN.new('ShaderNodeMapping'); wmp2.inputs['Scale'].default_value = (1.0, 0.4, 1.0); WL.new(wg.outputs['Position'], wmp2.inputs[0])
wn0 = WN.new('ShaderNodeTexNoise'); wn0.inputs['Scale'].default_value = 1.6; wn0.inputs['Detail'].default_value = 2.0; WL.new(wmp2.outputs[0], wn0.inputs['Vector'])
wn2 = WN.new('ShaderNodeTexNoise'); wn2.inputs['Scale'].default_value = 19.0; wn2.inputs['Detail'].default_value = 2.0; WL.new(wmp.outputs[0], wn2.inputs['Vector'])
# R8: the cm-scale ripples resolve only near the lens. Further out they fall under a pixel and the
# denoiser leaves them as grain on a grey sheet, so they fade with the camera distance (WFAR m, 0 = off).
WFAR = float(os.environ.get('WFAR', 9))
def fine_amp(k):
    if WFAR <= 0: return k
    cd_ = WN.new('ShaderNodeCameraData'); fr_ = WN.new('ShaderNodeMapRange'); fr_.interpolation_type = 'SMOOTHSTEP'
    fr_.inputs['From Min'].default_value = WFAR * 0.35; fr_.inputs['From Max'].default_value = WFAR
    fr_.inputs['To Min'].default_value = k; fr_.inputs['To Max'].default_value = k * float(os.environ.get('WFAR_MIN', 0.15))
    WL.new(cd_.outputs['View Distance'], fr_.inputs['Value']); return fr_.outputs['Result']
def madd(node, k):
    v_ = fine_amp(k)
    if isinstance(v_, float): node.inputs[1].default_value = v_
    else: WL.new(v_, node.inputs[1])
wa1 = WN.new('ShaderNodeMath'); wa1.operation = 'MULTIPLY_ADD'; wa1.inputs[1].default_value = float(os.environ.get('WLOW', 1.2)); WL.new(wn0.outputs[0], wa1.inputs[0]); WL.new(wn1.outputs[0], wa1.inputs[2])
wa2 = WN.new('ShaderNodeMath'); wa2.operation = 'MULTIPLY_ADD'; madd(wa2, float(os.environ.get('WFINE', 0.5))); WL.new(wn2.outputs[0], wa2.inputs[0]); WL.new(wa1.outputs[0], wa2.inputs[2])
if float(os.environ.get('WFINE2', 0.25)) > 0:   # 再細一層的小波（幾公分）：燈的倒影被它拉成一道碎光，天光倒影的邊不再是一整塊
    wmp3 = WN.new('ShaderNodeMapping'); wmp3.inputs['Scale'].default_value = (1.0, 0.45, 1.0); wmp3.inputs['Rotation'].default_value = (0, 0, 0.35); WL.new(wg.outputs['Position'], wmp3.inputs[0])
    wn3 = WN.new('ShaderNodeTexNoise'); wn3.inputs['Scale'].default_value = float(os.environ.get('WFINE2_SCALE', 52.0)); wn3.inputs['Detail'].default_value = 2.0; WL.new(wmp3.outputs[0], wn3.inputs['Vector'])
    wa3 = WN.new('ShaderNodeMath'); wa3.operation = 'MULTIPLY_ADD'; madd(wa3, float(os.environ.get('WFINE2', 0.25))); WL.new(wn3.outputs[0], wa3.inputs[0]); WL.new(wa2.outputs[0], wa3.inputs[2]); wa2 = wa3
wbp = WN.new('ShaderNodeBump'); wbp.inputs['Strength'].default_value = float(os.environ.get('WAVE', 0.09)); wbp.inputs['Distance'].default_value = 0.02; WL.new(wa2.outputs[0], wbp.inputs['Height']); WL.new(wbp.outputs[0], wb.inputs['Normal'])
# Sheltered water on either bank and in the foreground stays calm. A narrow
# breeze issues from the arch into the open channel; its footprint is in metres.
wind_center = WN.new('ShaderNodeVectorMath')
wind_center.operation = 'SUBTRACT'
wind_center.inputs[1].default_value = (-0.55, 26.2, 0.0)
WL.new(wg.outputs['Position'], wind_center.inputs[0])
wind_axes = WN.new('ShaderNodeVectorMath')
wind_axes.operation = 'MULTIPLY'
wind_axes.inputs[1].default_value = (1 / 1.6, 1 / 6.0, 0)
WL.new(wind_center.outputs[0], wind_axes.inputs[0])
radius = WN.new('ShaderNodeVectorMath')
radius.operation = 'LENGTH'
WL.new(wind_axes.outputs[0], radius.inputs[0])
reach = WN.new('ShaderNodeMapRange')
reach.interpolation_type = 'SMOOTHERSTEP'
reach.inputs['From Min'].default_value = 0.10
reach.inputs['From Max'].default_value = 1.10
reach.inputs['To Min'].default_value = 1.0
reach.inputs['To Max'].default_value = 0.0
WL.new(radius.outputs['Value'], reach.inputs['Value'])
rough_patch = WN.new('ShaderNodeTexNoise')
rough_patch.inputs['Scale'].default_value = 0.82
rough_patch.inputs['Detail'].default_value = 1.8
WL.new(wmp2.outputs[0], rough_patch.inputs['Vector'])
arch_reach = WN.new('ShaderNodeMath'); arch_reach.operation = 'MULTIPLY'; arch_reach.inputs[1].default_value = float(os.environ.get('WIND_ARCH', 0.35))
WL.new(reach.outputs[0], arch_reach.inputs[0])   # R8: the pool in front of the arch carries the bridge's mirror image
gust = WN.new('ShaderNodeMath')
gust.operation = 'MULTIPLY'
WL.new(arch_reach.outputs[0], gust.inputs[0])
WL.new(rough_patch.outputs['Fac'], gust.inputs[1])
rough = WN.new('ShaderNodeMath'); rough.operation = 'MULTIPLY_ADD'
rough.inputs[1].default_value = float(os.environ.get('WGUSTR', 0.03))
rough.inputs[2].default_value = wb.inputs['Roughness'].default_value
WL.new(gust.outputs[0], rough.inputs[0]); WL.new(rough.outputs[0], wb.inputs['Roughness'])
breeze = WN.new('ShaderNodeMath'); breeze.operation = 'MULTIPLY_ADD'
breeze.inputs[1].default_value = 0.34
breeze.inputs[2].default_value = wbp.inputs['Strength'].default_value
WL.new(gust.outputs[0], breeze.inputs[0]); WL.new(breeze.outputs[0], wbp.inputs['Strength'])
# The middle of the open reach catches a crosswind between the two banks.
# Small wind waves redistribute sky reflections while the sheltered bridge pool stays calm.
reach_scale = WN.new('ShaderNodeVectorMath')
reach_scale.operation = 'MULTIPLY'
reach_scale.inputs[1].default_value = (1 / 2.1, 1 / 6.0, 0)
WL.new(wg.outputs['Position'], reach_scale.inputs[0])
reach_distance = WN.new('ShaderNodeVectorMath')
reach_distance.operation = 'DISTANCE'
reach_distance.inputs[1].default_value = (0, 19.0 / 6.0, 0)
WL.new(reach_scale.outputs['Vector'], reach_distance.inputs[0])
reach_profile = WN.new('ShaderNodeMapRange')
reach_profile.interpolation_type = 'SMOOTHERSTEP'
reach_profile.inputs['From Min'].default_value = 0.15
reach_profile.inputs['From Max'].default_value = 1.05
reach_profile.inputs['To Min'].default_value = float(os.environ.get('REACH', 0.6))
reach_profile.inputs['To Max'].default_value = 0.0
WL.new(reach_distance.outputs['Value'], reach_profile.inputs['Value'])
# Directional, irregular ripples overlap in a short open stretch of the channel.
wave_axes = WN.new('ShaderNodeMapping')
wave_axes.inputs['Rotation'].default_value[2] = math.radians(14)
WL.new(wg.outputs['Position'], wave_axes.inputs['Vector'])
wave_axes.inputs['Scale'].default_value = (4.7, 5.6, 1.0)
surface_wave = WN.new('ShaderNodeTexNoise')
surface_wave.inputs['Scale'].default_value = 1.0
surface_wave.inputs['Distortion'].default_value = 1.1
surface_wave.inputs['Detail'].default_value = 1.6
surface_wave.inputs['Roughness'].default_value = 0.52
WL.new(wave_axes.outputs['Vector'], surface_wave.inputs['Vector'])
wave_cover = WN.new('ShaderNodeMath')
wave_cover.operation = 'MULTIPLY'
WL.new(reach_profile.outputs[0], wave_cover.inputs[0])
WL.new(rough_patch.outputs['Fac'], wave_cover.inputs[1])
surface_slope = WN.new('ShaderNodeBump')
surface_slope.inputs['Distance'].default_value = 0.008
WL.new(wave_cover.outputs[0], surface_slope.inputs['Strength'])
WL.new(surface_wave.outputs['Fac'], surface_slope.inputs['Height'])
WL.new(wbp.outputs['Normal'], surface_slope.inputs['Normal'])
WL.new(surface_slope.outputs['Normal'], wb.inputs['Normal'])
# 水和東西相接的地方：船身、樁、護岸腳。
# 先算一張俯視的「離最近物體幾公尺」的圖（1.5 cm 一格）：貼著物體的一圈水面被表面張力拉高（映出的是物體自己，所以是一道暗邊）、
# 船和樁周圍有幾圈往外淡掉的小波、牆腳和船邊聚著一層浮塵（那裡的水不那麼像鏡子）。
if os.environ.get('CONTACT', '1') == '1':
    CX0, CX1, CY0, CY1, CS = -CANAL - 0.2, NX + 0.3, -18.0, 78.0, 0.015
    cw_, ch_ = int((CX1 - CX0) / CS), int((CY1 - CY0) / CS)
    gx = CX0 + (np.arange(cw_) + 0.5) * CS; gy = CY0 + (np.arange(ch_) + 0.5) * CS   # Blender 的 x、y（y = −z）
    wall_l = gx[None, :] + (CANAL - 0.04); right_edge = np.where((-gy[:, None] > NZ0) & (-gy[:, None] < NZ1), NX - 0.04, CANAL - 0.04)
    d_all = np.minimum(wall_l, right_edge - gx[None, :]).astype(np.float32); d_all = np.maximum(d_all, 0)
    zz_ = -gy[:, None]; notch = np.minimum(np.abs(zz_ - NZ0), np.abs(zz_ - NZ1)) + 0 * gx[None, :]
    d_all = np.where(gx[None, :] > CANAL - 0.04, np.minimum(d_all, notch), d_all)   # 石階凹口的兩道端壁
    d_obj = np.full((ch_, cw_), 9.0, dtype=np.float32)
    def stamp(x0, x1, y0, y1, fn):   # 只在物體附近那一塊算距離
        i0, i1 = max(0, int((x0 - CX0) / CS)), min(cw_, int((x1 - CX0) / CS) + 1); j0, j1 = max(0, int((y0 - CY0) / CS)), min(ch_, int((y1 - CY0) / CS) + 1)
        if i1 > i0 and j1 > j0: d_obj[j0:j1, i0:i1] = np.minimum(d_obj[j0:j1, i0:i1], fn(gx[None, i0:i1], gy[j0:j1, None]))
    for post in MOORING_POSTS:
        stamp(post['x'] - 1.2, post['x'] + 1.2, -post['z'] - 1.2, -post['z'] + 1.2, lambda X, Y, q=post: np.maximum(np.hypot(X - q['x'], Y + q['z']) - q['radius'], 0).astype(np.float32))
    wl_ = np.array(waterline(), dtype=float); cyaw, syaw = math.cos(BOAT_YAW), math.sin(BOAT_YAW)
    def hull_distance(X, Y):   # 屋形船的水線外形（船身座標：z 沿船長、x 是半寬）
        dx, dz = X - BOAT_POS[0], -Y - BOAT_POS[2]; xl = dx * cyaw - dz * syaw; zl = dx * syaw + dz * cyaw
        half = np.interp(zl, wl_[:, 0], wl_[:, 1], left=0, right=0); inside = (np.abs(xl) < half) & (zl > wl_[0, 0]) & (zl < wl_[-1, 0]); best = np.full(np.broadcast(X, Y).shape, 9.0)
        for sgn in (-1, 1):
            for (za_, ha_), (zb_, hb_) in zip(wl_, wl_[1:]):
                ax, az, bx, bz = sgn * ha_, za_, sgn * hb_, zb_; ex, ez = bx - ax, bz - az; tt = np.clip(((xl - ax) * ex + (zl - az) * ez) / max(ex * ex + ez * ez, 1e-9), 0, 1)
                best = np.minimum(best, np.hypot(xl - ax - tt * ex, zl - az - tt * ez))
        return np.where(inside, 0, best).astype(np.float32)
    stamp(BOAT_POS[0] - 4.6, BOAT_POS[0] + 4.6, -BOAT_POS[2] - 4.6, -BOAT_POS[2] + 4.6, hull_distance)
    field = np.zeros((ch_, cw_, 4), dtype=np.float32); field[..., 0] = np.minimum(d_all, d_obj); field[..., 1] = d_obj; field[..., 3] = 1
    cim = bpy.data.images.new('water_contact', cw_, ch_, alpha=False, float_buffer=True, is_data=True); cim.pixels.foreach_set(field.ravel()); cim.update()
    cuv = WN.new('ShaderNodeMapping'); cuv.inputs['Location'].default_value = (-CX0 / (CX1 - CX0), -CY0 / (CY1 - CY0), 0); cuv.inputs['Scale'].default_value = (1 / (CX1 - CX0), 1 / (CY1 - CY0), 1)
    WL.new(wg.outputs['Position'], cuv.inputs['Vector'])
    ctex = WN.new('ShaderNodeTexImage'); ctex.image = cim; ctex.interpolation = 'Cubic'; ctex.extension = 'EXTEND'; WL.new(cuv.outputs['Vector'], ctex.inputs['Vector'])
    csep = WN.new('ShaderNodeSeparateColor'); WL.new(ctex.outputs['Color'], csep.inputs['Color'])
    def cmath(op, a_, b_=None, clamp=False):
        n_ = WN.new('ShaderNodeMath'); n_.operation = op; n_.use_clamp = clamp
        for i, v in enumerate((a_, b_)):
            if v is None: continue
            if isinstance(v, (int, float)): n_.inputs[i].default_value = v
            else: WL.new(v, n_.inputs[i])
        return n_.outputs[0]
    d_any, d_near = csep.outputs[0], csep.outputs[1]
    meniscus = cmath('POWER', math.exp(-1 / 0.022), d_any)                      # 貼著物體兩三公分內拉高
    if float(os.environ.get('MENISCUS', 0.35)) < 1:   # R8: along the quay the even meniscus mirrored the bright sky as one ruled line; it comes and goes with the stone
        mwob = WN.new('ShaderNodeTexNoise'); mwob.inputs['Scale'].default_value = 1.3; mwob.inputs['Detail'].default_value = 2.0; WL.new(wg.outputs['Position'], mwob.inputs['Vector'])
        mgate = WN.new('ShaderNodeMapRange'); mgate.interpolation_type = 'SMOOTHSTEP'; mgate.inputs['From Min'].default_value = 0.4; mgate.inputs['From Max'].default_value = 0.68
        mgate.inputs['To Min'].default_value = 0.0; mgate.inputs['To Max'].default_value = float(os.environ.get('MENISCUS', 0.35)); WL.new(mwob.outputs['Fac'], mgate.inputs['Value'])
        near_obj = WN.new('ShaderNodeMapRange'); near_obj.inputs['From Min'].default_value = 0.03; near_obj.inputs['From Max'].default_value = 0.12; near_obj.inputs['To Min'].default_value = 1.0; near_obj.inputs['To Max'].default_value = 0.0
        WL.new(d_near, near_obj.inputs['Value'])   # hull and posts keep their full meniscus
        meniscus = cmath('MULTIPLY', meniscus, cmath('MAXIMUM', mgate.outputs['Result'], near_obj.outputs['Result']))
    ring = cmath('MULTIPLY', cmath('SINE', cmath('MULTIPLY', d_near, math.tau / 0.085)), cmath('POWER', math.exp(-1 / 0.2), d_near))
    wob = WN.new('ShaderNodeTexNoise'); wob.inputs['Scale'].default_value = 2.6; wob.inputs['Detail'].default_value = 1.0; WL.new(wg.outputs['Position'], wob.inputs['Vector'])
    ring = cmath('MULTIPLY', ring, cmath('MULTIPLY', wob.outputs['Fac'], float(os.environ.get('RINGS', 0.5))))      # 幾圈不完整、深淺不一的小波
    cb = WN.new('ShaderNodeBump'); cb.inputs['Distance'].default_value = 0.006; cb.inputs['Strength'].default_value = 1.0
    WL.new(cmath('ADD', meniscus, ring), cb.inputs['Height']); WL.new(surface_slope.outputs['Normal'], cb.inputs['Normal']); WL.new(cb.outputs['Normal'], wb.inputs['Normal'])
    dust = WN.new('ShaderNodeTexNoise'); dust.inputs['Scale'].default_value = 7.0; dust.inputs['Detail'].default_value = 3.0; WL.new(wg.outputs['Position'], dust.inputs['Vector'])
    film = cmath('MULTIPLY', cmath('POWER', math.exp(-1 / 0.07), d_any), cmath('MULTIPLY', dust.outputs['Fac'], float(os.environ.get('SCUM', 0.5))), clamp=True)   # 牆腳、船邊的浮塵
    WL.new(cmath('ADD', film, rough.outputs[0]), wb.inputs['Roughness'])   # 浮塵加在風吹粗糙之上（之前直接加在常數上，把 gust 的連線蓋掉了）
    scum = WN.new('ShaderNodeMix'); scum.data_type = 'RGBA'; scum.inputs[6].default_value = wb.inputs['Base Color'].default_value; scum.inputs[7].default_value = (0.045, 0.05, 0.036, 1)
    WL.new(film, scum.inputs[0]); WL.new(scum.outputs[2], wb.inputs['Base Color'])
    print('water contact field', cw_, ch_, 'posts', len(MOORING_POSTS))
wat.data.materials.append(wm_)
bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 31, 4.94)); fog = bpy.context.active_object; fog.name = 'fog'; fog.scale = (CANAL * 2 + 12, 100, 10.12)
fm = bpy.data.materials.new('fog'); fm.use_nodes = True; FN = fm.node_tree.nodes; FL = fm.node_tree.links
for n in list(FN):
    if n.type != 'OUTPUT_MATERIAL': FN.remove(n)
fo = next(n for n in FN if n.type == 'OUTPUT_MATERIAL'); vs = FN.new('ShaderNodeVolumePrincipled'); vs.inputs['Color'].default_value = (0.82, 0.86, 1.0, 1); vs.inputs['Anisotropy'].default_value = 0.55
geo = FN.new('ShaderNodeNewGeometry'); sp = FN.new('ShaderNodeSeparateXYZ'); FL.new(geo.outputs['Position'], sp.inputs[0])
def fexp(k):
    a_ = FN.new('ShaderNodeMath'); a_.operation = 'MULTIPLY'; a_.inputs[1].default_value = -k; FL.new(sp.outputs['Z'], a_.inputs[0])
    b_ = FN.new('ShaderNodeMath'); b_.operation = 'EXPONENT'; FL.new(a_.outputs[0], b_.inputs[0]); return b_.outputs[0]
def fnoise(scale, lo, hi):
    n_ = FN.new('ShaderNodeTexNoise'); n_.inputs['Scale'].default_value = scale; n_.inputs['Detail'].default_value = 3.0; FL.new(geo.outputs['Position'], n_.inputs['Vector'])
    r_ = FN.new('ShaderNodeMapRange'); r_.inputs['From Min'].default_value = 0.3; r_.inputs['From Max'].default_value = 0.7; r_.inputs['To Min'].default_value = lo; r_.inputs['To Max'].default_value = hi; FL.new(n_.outputs[0], r_.inputs['Value']); return r_.outputs[0]
def fmul(a_sock, b_sock, k):
    m_ = FN.new('ShaderNodeMath'); m_.operation = 'MULTIPLY'; FL.new(a_sock, m_.inputs[0]); FL.new(b_sock, m_.inputs[1])
    s_ = FN.new('ShaderNodeMath'); s_.operation = 'MULTIPLY'; s_.inputs[1].default_value = k; FL.new(m_.outputs[0], s_.inputs[0]); return s_.outputs[0]
# 貼著水面半公尺是濃的、一團一團；往上是薄薄一層到處都有的霧（提燈在裡面才有光暈、遠處才退得掉）
lo_ = fmul(fexp(1 / 0.45), fnoise(0.35, 0.15, 1.9), FOGD * float(os.environ.get('FOGLOW', 5.0)))
if float(os.environ.get('FOG_GLOSSY', 0)) > 0:
    # R8: a mirror ray skims the water for its whole length, inside the half metre of dense mist that a
    # direct view of the bridge passes over. That buried the arch's reflection; the ground layer is thinner along it.
    lp_ = FN.new('ShaderNodeLightPath'); gk_ = FN.new('ShaderNodeMath'); gk_.operation = 'MULTIPLY_ADD'
    gk_.inputs[1].default_value = -float(os.environ['FOG_GLOSSY']); gk_.inputs[2].default_value = 1.0; FL.new(lp_.outputs['Is Glossy Ray'], gk_.inputs[0])
    lg_ = FN.new('ShaderNodeMath'); lg_.operation = 'MULTIPLY'; FL.new(lo_, lg_.inputs[0]); FL.new(gk_.outputs[0], lg_.inputs[1]); lo_ = lg_.outputs[0]
hi_ = fmul(fexp(1 / 4.0), fnoise(0.12, 0.6, 1.4), FOGD * 1.1)
dd = FN.new('ShaderNodeMath'); dd.operation = 'ADD'; FL.new(lo_, dd.inputs[0]); FL.new(hi_, dd.inputs[1])
dd2 = FN.new('ShaderNodeMath'); dd2.operation = 'ADD'; dd2.inputs[1].default_value = FOGD * 0.15; FL.new(dd.outputs[0], dd2.inputs[0]); dd = dd2
# A thinning bank of mist past the bridge separates the far towpath from the roofs.
depth = FN.new('ShaderNodeMapRange')
depth.interpolation_type = 'SMOOTHERSTEP'
depth.inputs['From Min'].default_value = 22.0
depth.inputs['From Max'].default_value = 43.0
depth.inputs['To Max'].default_value = 0.62
depth.inputs['To Min'].default_value = 1.0
FL.new(sp.outputs['Y'], depth.inputs['Value'])
layered = FN.new('ShaderNodeMath')
layered.operation = 'MULTIPLY'
FL.new(dd.outputs[0], layered.inputs[0])
FL.new(depth.outputs[0], layered.inputs[1])
def channel_fog(base_density):
    # Air mixed through the arch is drier than the sheltered towpaths. The
    # channel meanders with the bend and merges into the far bank of mist.
    position = geo.outputs['Position']
    along = sp.outputs['Y']
    def fade(socket, near, far, first, last):
        node = FN.new('ShaderNodeMapRange')
        node.interpolation_type = 'SMOOTHERSTEP'
        for name, value in [('From Min', near), ('From Max', far), ('To Min', first), ('To Max', last)]:
            node.inputs[name].default_value = value
        FL.new(socket, node.inputs['Value'])
        return node.outputs['Result']
    def math_value(operation, *values):
        node = FN.new('ShaderNodeMath')
        node.operation = operation
        for index, value in enumerate(values):
            if isinstance(value, (int, float)):
                node.inputs[index].default_value = value
            else:
                FL.new(value, node.inputs[index])
        return node.outputs[0]
    stretch = math_value('MULTIPLY', fade(along, 9, 19, 0, 1), fade(along, 55, 73, 1, 0))
    stretch = math_value('MULTIPLY', stretch, fade(sp.outputs['Z'], 1.15, 3.5, 1, 0))
    coords = FN.new('ShaderNodeVectorMath')
    coords.operation = 'MULTIPLY'
    coords.inputs[1].default_value = (.30, .095, .34)
    FL.new(position, coords.inputs[0])
    eddies = FN.new('ShaderNodeTexNoise')
    eddies.inputs['Scale'].default_value = 1
    eddies.inputs['Detail'].default_value = 1.7
    FL.new(coords.outputs[0], eddies.inputs['Vector'])
    offset = math_value('MULTIPLY', math_value('SUBTRACT', eddies.outputs['Fac'], .5), 2.65)
    turn = math_value('MULTIPLY', math_value('SINE', math_value('MULTIPLY', along, .135)), .67)
    across = math_value('SUBTRACT', sp.outputs['X'], math_value('ADD', offset, turn))
    middle = fade(math_value('ABSOLUTE', across), .55, 3.35, 1, 0)
    mixing = math_value('MULTIPLY', math_value('MULTIPLY', middle, stretch), .52)
    return math_value('MULTIPLY', base_density, math_value('SUBTRACT', 1, mixing))

FL.new(channel_fog(layered.outputs[0]), vs.inputs['Density'])
FL.new(vs.outputs[0], fo.inputs['Volume']); fog.data.materials.append(fm)

sc = bpy.context.scene
w = bpy.data.worlds.new('dawn'); sc.world = w; w.use_nodes = True
bg = next(n for n in w.node_tree.nodes if n.type == 'BACKGROUND'); NW = w.node_tree.nodes; LW = w.node_tree.links
# 天空：一張陰天的實拍全景（ambientCG，CC0）當雲的形狀，調成破曉前的藍；運河遠端低處留一塊暖的曙光
tcw = NW.new('ShaderNodeTexCoord'); spw = NW.new('ShaderNodeSeparateXYZ'); LW.new(tcw.outputs['Generated'], spw.inputs[0])
mpw = NW.new('ShaderNodeMapping'); mpw.inputs['Rotation'].default_value = (0, 0, math.radians(float(os.environ.get('SKYROT', 180)))); LW.new(tcw.outputs['Generated'], mpw.inputs[0])
env = NW.new('ShaderNodeTexEnvironment')
env.image = bpy.data.images.load(os.environ.get('HDRI', os.path.join(os.path.dirname(TEX), 'hdri', 'Day027.exr')))
# 取實拍全景稍高的雲層，避開橋後地平線原本拍到的看台。
sky_dir = NW.new('ShaderNodeVectorMath')
sky_dir.operation = 'ADD'
sky_dir.inputs[1].default_value = (0.0, 0.0, 0.32)
LW.new(mpw.outputs[0], sky_dir.inputs[0])
sky_unit = NW.new('ShaderNodeVectorMath')
sky_unit.operation = 'NORMALIZE'
LW.new(sky_dir.outputs[0], sky_unit.inputs[0])
LW.new(sky_unit.outputs[0], env.inputs[0])
mry = NW.new('ShaderNodeMapRange'); mry.inputs['From Min'].default_value = -0.2; mry.inputs['From Max'].default_value = 1.0; LW.new(spw.outputs['Y'], mry.inputs['Value'])
pwy = NW.new('ShaderNodeMath'); pwy.operation = 'POWER'; pwy.inputs[1].default_value = 2.5; LW.new(mry.outputs[0], pwy.inputs[0])
mrz = NW.new('ShaderNodeMapRange'); mrz.inputs['From Min'].default_value = 0.0; mrz.inputs['From Max'].default_value = 0.6; mrz.inputs['To Min'].default_value = 1.0; mrz.inputs['To Max'].default_value = 0.0; LW.new(spw.outputs['Z'], mrz.inputs['Value'])
gk = NW.new('ShaderNodeMath'); gk.operation = 'MULTIPLY'; LW.new(pwy.outputs[0], gk.inputs[0]); LW.new(mrz.outputs[0], gk.inputs[1])
tnt = NW.new('ShaderNodeMix'); tnt.data_type = 'RGBA'; tnt.inputs[6].default_value = (0.13, 0.19, 0.4, 1); tnt.inputs[7].default_value = (0.62, 0.46, 0.4, 1); LW.new(gk.outputs[0], tnt.inputs[0])
skm = NW.new('ShaderNodeMix'); skm.data_type = 'RGBA'; skm.blend_type = 'MULTIPLY'; skm.inputs[0].default_value = 1.0; LW.new(env.outputs[0], skm.inputs[6]); LW.new(tnt.outputs[2], skm.inputs[7])
# 貼近地平線的一圈壓暗：水路盡頭看出去是遠處還沒亮的屋舍與霧，不是一片發白的天
hzr = NW.new('ShaderNodeMapRange'); hzr.inputs['From Min'].default_value = 0.0; hzr.inputs['From Max'].default_value = 0.16; hzr.inputs['To Min'].default_value = float(os.environ.get('HORIZON', 0.3)); hzr.inputs['To Max'].default_value = 1.0; LW.new(spw.outputs['Z'], hzr.inputs['Value'])
hzm = NW.new('ShaderNodeMix'); hzm.data_type = 'RGBA'; hzm.blend_type = 'MULTIPLY'; hzm.inputs[0].default_value = 1.0; LW.new(skm.outputs[2], hzm.inputs[6]); LW.new(hzr.outputs[0], hzm.inputs[7])
LW.new(hzm.outputs[2], bg.inputs['Color']); bg.inputs['Strength'].default_value = float(os.environ.get('SKY', 0.4))
sun = bpy.data.lights.new('dawn', 'SUN'); sun.energy = float(os.environ.get('SUN', 0.22)); sun.color = (0.72, 0.8, 1.0); sun.angle = math.radians(40)
so = bpy.data.objects.new('dawn', sun); sc.collection.objects.link(so); so.rotation_euler = (math.radians(-74), 0, math.radians(8))

# ---------------------------------------------------------------- 5. 站點、鏡頭、算圖
lerp = lambda a, b, t: a + (b - a) * t
smooth_ = lambda t: t * t * (3 - 2 * t)
def pose(a_, b, c_, p=PORT):   # 與網頁端 computePose 同一組公式
    a, c = smooth_(a_), smooth_(c_)
    x0, y0, z0 = lerp(-0.95, 0.15, p), lerp(1.12, 1.35, p), lerp(5.3, 5.2, p)
    z = z0 - (z0 - 1.2) * a - 9.5 * b - (4.5 + 5.5 * p) * c
    cx = lerp(lerp(x0, -1.35, a), -0.55, c)
    pos = (cx, lerp(y0, 1.05, a) + 0.2 * c, z)
    tgt = (lerp(lerp(0.75, 1.05, p), cx + 0.85 - 0.35 * c, a), lerp(lerp(1.0, 1.05, p), 1.15 + 0.04 * p, a) + 0.3 * c * (1 - 0.9 * p), z - lerp(11, 14, a))
    fov = lerp(lerp(35, 51, p), lerp(40, 46, p), a)
    focus = lerp(lerp(9.0, 8.4, p), lerp(8.0, 12.0, smooth_(min(1, b * 2.2))) + 2.0 * c, a)
    return dict(pos=pos, tgt=tgt, fov=fov, focus=focus, a=a_, b=b, c=c_, pa=smooth_(min(1, max(0, a_ * 1.3 - 0.15))))
def view(pos, tgt, fov, focus): return dict(pos=tuple(pos), tgt=tuple(tgt), fov=fov, focus=focus, a=0, b=0, c=0, pa=0)
STN = dict(hero=pose(0, 0, 0), a1=pose(0.55, 0, 0))
# The near boat uncovers parts of the bank between hero and a1. Render the
# actual halfway viewpoint along the same camera path to supply those surfaces.
def approach_view(first, second):
    def halfway(key):
        return tuple((x + y) / 2 for x, y in zip(first[key], second[key]))
    return view(halfway('pos'), halfway('tgt'), (first['fov'] + second['fov']) / 2,
                (first['focus'] + second['focus']) / 2)

STN['a0'] = approach_view(STN['hero'], STN['a1'])
if any(n.removesuffix('-right12') == 'a00' for n in WANT):
    STN['a00'] = approach_view(STN['hero'], STN['a0'])
for i_, b_ in enumerate((0, 0.12, 0.29, 0.45, 0.62, 0.81, 1.0)): STN['b%d' % i_] = pose(1, b_, 0)
for i_, c_ in enumerate((0.3, 0.5, 0.7, 1.0) if PORT else (0.5, 1.0)): STN['c%d' % (i_ + 1)] = pose(1, 1, c_)
if PORT: STN['c34'] = dict(approach_view(STN['c3'], STN['c4']), a=1, b=1, c=0.85, pa=1.0)   # 橋下兩站的正中間多拍一張：兩站交叉淡化時提燈在水裡的倒影才不會變成兩個
STN['prow'] = pose(1, 0.45, 0)   # 鏡頭自己的船頭：單獨一張去背圖，網頁端貼在畫面下緣
if not PORT: STN.update(boat=view((-0.6, 1.15, 3.6), (1.0, 0.9, -3.2), 22, 7), left=view((-0.6, 1.15, 4.5), (-3.2, 1.5, -3), 28, 7), right=view((-0.9, 1.15, 5.0), (3.6, 2.4, -1), 28, 7.5), water=view((-0.9, 1.12, 5.3), (0.2, -0.3, -0.5), 28, 6))
OV = float(os.environ.get('OVERSCAN', 1.08))   # 底圖比畫面多算一圈：船身微晃、寬螢幕裁切時不露邊
# 每一站另存「每個方向看到多遠」：網頁端把底圖攤成有深度的面，站與站之間才有視差；水面存的是倒影裡那個東西的距離，倒影才會跟著岸上的東西走
from mathutils.bvhtree import BVHTree
def build_bvh():
    V, F = [], []
    for p in P:
        if p['obj'] == 'prow': continue
        b = len(V); nu, nv = p['nu'], p['nv']; V += [(float(q[0]), float(q[1]), float(q[2])) for q in p['pts']]
        for j in range(nv):
            for i in range(nu): a = b + j * (nu + 1) + i; F.append((a, a + 1, a + nu + 2, a + nu + 1))
    b = len(V); V += [(float(q[0]), float(q[1]), float(q[2])) for q in LEAF_V]; F += [tuple(b + i for i in f) for f in LEAF_F]
    return BVHTree.FromPolygons(V, F)
BVH = build_bvh(); FAR = 260.0
# 匯入的大件（樹）也要進距離圖與水面遮罩：各自一棵 BVH，射線換到它的座標裡去打
bpy.context.view_layer.update(); _dg = bpy.context.evaluated_depsgraph_get(); _XB = {}; XTRA = []
for ob_, sc_ in EXTRA:
    if ob_.data.name not in _XB: _XB[ob_.data.name] = BVHTree.FromObject(ob_, _dg)
    Mi_ = ob_.matrix_world.inverted(); XTRA.append((_XB[ob_.data.name], Mi_, Mi_.to_3x3(), sc_))
def xcast(o, d, lim):
    best = lim; ob_ = Vector((o[0], -o[2], o[1])); db_ = Vector((d[0], -d[2], d[1]))
    for B_, Mi_, R3_, sc_ in XTRA:
        ld = R3_ @ db_; ld.normalize(); h_ = B_.ray_cast(Mi_ @ ob_, ld, best / sc_)
        if h_[3] is not None and h_[3] * sc_ < best: best = h_[3] * sc_
    return best
def is_water(x, z): return (-CANAL - 0.02 < x < CANAL + 0.02) or (CANAL <= x < NX + 0.02 and NZ0 - 0.02 < z < NZ1 + 0.02)
def aux(s, name):
    from PIL import Image
    px, py, pz = s['pos']; fx, fy, fz = s['tgt'][0] - px, s['tgt'][1] - py, s['tgt'][2] - pz; n = math.sqrt(fx * fx + fy * fy + fz * fz); fx, fy, fz = fx / n, fy / n, fz / n
    rx, ry, rz = -fz, 0.0, fx; n = math.hypot(rx, rz); rx, rz = rx / n, rz / n          # right = f × up
    ux, uy, uz = ry * fz - rz * fy, rz * fx - rx * fz, rx * fy - ry * fx                  # up = r × f
    th = math.tan(math.radians(s['fov']) / 2) * OV; tw = th * RW / RH
    def cast(nx, ny, refl):
        D = np.full((ny, nx), FAR, dtype=np.float32); Wm = np.zeros((ny, nx), dtype=np.uint8); rc = BVH.ray_cast; o = (px, py, pz)
        for j in range(ny):
            b = (1 - 2 * j / (ny - 1)) * th
            for i in range(nx):
                a = (2 * i / (nx - 1) - 1) * tw
                dx, dy, dz = fx + rx * a + ux * b, fy + ry * a + uy * b, fz + rz * a + uz * b; n = math.sqrt(dx * dx + dy * dy + dz * dz); dx, dy, dz = dx / n, dy / n, dz / n
                h = rc(o, (dx, dy, dz)); ds = h[3] if h[3] is not None else FAR
                if refl and XTRA: ds = xcast(o, (dx, dy, dz), ds)
                if dy < -1e-4:
                    t = -py / dy
                    if t < ds and is_water(px + dx * t, pz + dz * t) and (refl or not XTRA or xcast(o, (dx, dy, dz), t) >= t):
                        Wm[j, i] = 255
                        if refl:
                            o2 = (px + dx * t, 0.002, pz + dz * t); h2 = rc(o2, (dx, -dy, dz)); d2 = h2[3] if h2[3] is not None else FAR
                            if XTRA: d2 = xcast(o2, (dx, -dy, dz), d2)
                            ds = t + d2
                        else: ds = t
                D[j, i] = min(ds, FAR)
        return D, Wm
    t_ = time.time(); GW = 240 if RW >= RH else 120; GH = max(2, round(GW * RH / RW))
    D, Wg = cast(GW + 1, GH + 1, True); q = np.clip(0.3 / D, 0, 1) * 65535.0 + 0.5; q = q.astype(np.uint16)
    Image.fromarray(np.dstack([(q >> 8).astype(np.uint8), (q & 255).astype(np.uint8), Wg])).save(os.path.join(POUT, '%s-%s-d.png' % (DEVICE, name)), optimize=True)
    _, Wm = cast(RW, RH, False); Image.fromarray(Wm).save(os.path.join(POUT, '%s-%s-m.png' % (DEVICE, name)), optimize=True)
    print('aux', name, GW, GH, round(time.time() - t_, 1), 's'); return GW, GH, th
# ---------------------------------------------------------------- 4b. 分層算光（light groups）
# 同一次算圖把光拆成四層各存一張：sky 天光（全景天空＋破曉前的冷色平行光）、sun 日出的第一道暖光、lan 提燈、win 紙窗。
# 四層都是線性的光量，網頁端各自乘上權重再相加、再過底片曲線——同一組底圖可以從深夜一路調到日出，不必重算
import bmesh
LG = ('sky', 'sun', 'lan', 'win')
LG_MATS = dict(lan=('glow_lantern', 'glow_lantern_lo', 'glow_boat', 'glow_ember', 'glow_prow'), win=('paper_glow', 'paper_glow_a', 'paper_glow_c', 'glow_room'))
# 自己那盞提燈照在岸上、水上、霧裡的光仍在各站的提燈層裡（跟著岸走、照水波打碎）；船身另存成「船層」（跟著船走）
LGX = LG
sc.render.engine = 'CYCLES'
_vl = sc.view_layers[0]
for g_ in LGX: _vl.lightgroups.add(name=g_)
PROW_PARTS = [OB['prow']]
def split_emit(ob):   # 光群組是掛在物件上的：把發光的面從大網格裡拆出來，各成一個物件
    me = ob.data; slots = [m.name if m else '' for m in me.materials]
    mi_ = np.empty(len(me.polygons), dtype=np.int32); me.polygons.foreach_get('material_index', mi_)
    gone = set()
    for g_, names in LG_MATS.items():
        idx = {i for i, n in enumerate(slots) if n in names}
        if not idx or not np.isin(mi_, list(idx)).any(): continue
        me2 = me.copy(); bm = bmesh.new(); bm.from_mesh(me2)
        bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.material_index not in idx], context='FACES'); bm.to_mesh(me2); bm.free()
        ob2 = ob.copy(); ob2.data = me2; ob2.name = '%s_%s' % (ob.name, g_); sc.collection.objects.link(ob2); ob2.lightgroup = g_; gone |= idx
        if ob is OB['prow']: PROW_PARTS.append(ob2)
    if gone:
        bm = bmesh.new(); bm.from_mesh(me)
        bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.material_index in gone], context='FACES'); bm.to_mesh(me); bm.free()
for n_ in OBN: split_emit(OB[n_])
w.lightgroup = 'sky'; so.lightgroup = 'sky'
# 日出：太陽從水路遠端偏左、很低的角度照過來——右岸的二樓與屋頂、樹梢先亮，霧裡拉出光束；左岸還在影子裡
sun2 = bpy.data.lights.new('sunrise', 'SUN'); sun2.energy = float(os.environ.get('SUNRISE', 2.15)); sun2.color = (1.0, 0.56, 0.3); sun2.angle = math.radians(float(os.environ.get('SUN_SOFT', 3.0)))
so2 = bpy.data.objects.new('sunrise', sun2); sc.collection.objects.link(so2); so2.lightgroup = 'sun'
from mathutils import Vector as _V
_el = math.radians(float(os.environ.get('SUN_EL', 12.0))); _az = math.radians(float(os.environ.get('SUN_AZ', 14.0)))
so2.rotation_euler = _V((math.sin(_az) * math.cos(_el), -math.cos(_az) * math.cos(_el), -math.sin(_el))).to_track_quat('-Z', 'Y').to_euler()
# 廣角暖光補回背光側的細節；右岸窗框和欄杆的陰影主要來自低角度直射光。
glow2 = bpy.data.lights.new('sunrise_glow', 'SUN'); glow2.energy = float(os.environ.get('SUNGLOW', 0.65)); glow2.color = (1.0, 0.72, 0.5); glow2.angle = math.radians(70.0)
sg2 = bpy.data.objects.new('sunrise_glow', glow2); sc.collection.objects.link(sg2); sg2.lightgroup = 'sun'
_el2 = math.radians(32.0)
sg2.rotation_euler = _V((math.sin(_az) * math.cos(_el2), -math.cos(_az) * math.cos(_el2), -math.sin(_el2))).to_track_quat('-Z', 'Y').to_euler()
_vl.cycles.denoising_store_passes = True
sc.render.compositor_device = 'CPU'
CNG = bpy.data.node_groups.new('layers', 'CompositorNodeTree'); sc.compositing_node_group = CNG
_rl = CNG.nodes.new('CompositorNodeRLayers'); _rl.scene = sc; _rl.layer = _vl.name; CFO = {}
for g_ in LGX:
    dn_ = CNG.nodes.new('CompositorNodeDenoise'); CNG.links.new(_rl.outputs['Combined_' + g_], dn_.inputs['Image'])
    CNG.links.new(_rl.outputs['Denoising Normal'], dn_.inputs['Normal']); CNG.links.new(_rl.outputs['Denoising Albedo'], dn_.inputs['Albedo'])
    fo_ = CNG.nodes.new('CompositorNodeOutputFile'); fo_.directory = POUT; fo_.format.media_type = 'IMAGE'; fo_.format.file_format = 'OPEN_EXR'; fo_.format.color_depth = '32'; fo_.format.color_mode = 'RGB'
    fo_.file_output_items.clear(); fo_.file_output_items.new('RGBA', g_); CNG.links.new(dn_.outputs[0], fo_.inputs[0]); CFO[g_] = fo_
_go = CNG.nodes.new('NodeGroupOutput'); CNG.interface.new_socket(name='Image', in_out='OUTPUT', socket_type='NodeSocketColor'); CNG.links.new(_rl.outputs['Image'], _go.inputs[0])
def enc_layer(x):   # 線性光量 → 8 位元：x/(x+1) 再開 2.2 次方。暗部有足夠的階數、很亮的燈芯也不會被切掉；網頁端反過來解
    x = np.maximum(x, 0); return (x / (x + 1.0)) ** (1 / 2.2)
cam = bpy.data.cameras.new('cam'); co = bpy.data.objects.new('cam', cam); sc.collection.objects.link(co); sc.camera = co
cam.sensor_fit = 'VERTICAL'; cam.sensor_height = 24.0; cam.clip_start = 0.1; cam.clip_end = 400
cam.dof.use_dof = True; cam.dof.aperture_fstop = float(os.environ.get('FSTOP', 2.8))
sc.render.engine = 'CYCLES'; sc.cycles.device = 'CPU'; sc.cycles.samples = RSPP; sc.cycles.use_adaptive_sampling = True; sc.cycles.adaptive_threshold = 0.02
if os.environ.get('CYCLES_DEVICE'):   # 有顯卡時：CYCLES_DEVICE=OPTIX|CUDA|HIP|METAL|ONEAPI（這一段在沒有顯卡的環境沒辦法實測）
    try:
        _cp = bpy.context.preferences.addons['cycles'].preferences; _cp.compute_device_type = os.environ['CYCLES_DEVICE']; _cp.get_devices()
        for _d in _cp.devices: _d.use = _d.type != 'CPU'
        sc.cycles.device = 'GPU'; print('cycles device', os.environ['CYCLES_DEVICE'], [d.name for d in _cp.devices if d.use])
    except Exception as _e: print('GPU 設定失敗，改用 CPU：', _e)
sc.cycles.use_denoising = True; sc.cycles.max_bounces = 6; sc.cycles.diffuse_bounces = 3; sc.cycles.glossy_bounces = 4; sc.cycles.transparent_max_bounces = 16; sc.cycles.volume_bounces = 1
sc.cycles.sample_clamp_indirect = 6.0
for k_, v_ in (('volume_step_rate', 2.0), ('volume_max_steps', 256)):
    try: setattr(sc.cycles, k_, v_)
    except Exception: pass
sc.render.threads_mode = 'AUTO'
if os.environ.get('CYCLES_THREADS'):
    sc.render.threads_mode = 'FIXED'
    sc.render.threads = int(os.environ['CYCLES_THREADS'])
try: sc.cycles.use_light_tree = True
except Exception: pass
sc.render.resolution_x = RW; sc.render.resolution_y = RH; sc.render.resolution_percentage = 100
sc.render.image_settings.file_format = 'OPEN_EXR'; sc.render.image_settings.color_depth = '32'; sc.render.film_transparent = False
from mathutils import Vector
def film(x):   # 與網頁端相同的底片曲線
    x = np.maximum(x - 0.005, 0) * 0.88
    return np.clip((x * (2.51 * x + 0.03)) / (x * (2.43 * x + 0.59) + 0.14), 0, 1) ** (1 / 2.2)
def blur(a, r):   # 可分離的高斯模糊（泛光用）
    k = np.exp(-np.arange(-3 * r, 3 * r + 1) ** 2 / (2.0 * r * r)).astype(np.float32); k /= k.sum()
    for ax in (0, 1): a = np.apply_along_axis(lambda v: np.convolve(np.pad(v, 3 * r, mode='edge'), k, mode='valid'), ax, a)
    return a
def boat_depth(s):
    """船層的距離圖：同一台相機、同一個格網（與 aux 相同），只打自己那艘船。打不到的格子用船的距離往外補，
    網格因此沒有前後落差——船層搬到別的視點時不會被撕開或拉長。"""
    from mathutils.bvhtree import BVHTree
    from PIL import Image
    import bmesh as _bm
    dg = bpy.context.evaluated_depsgraph_get(); bm = _bm.new()
    for ob in PROW_PARTS:
        if ob.type != 'MESH' or ob.hide_render: continue
        me_ = ob.evaluated_get(dg).to_mesh(); tmp = _bm.new(); tmp.from_mesh(me_); tmp.transform(ob.matrix_world)
        tm_ = bpy.data.meshes.new('_bp'); tmp.to_mesh(tm_); tmp.free(); bm.from_mesh(tm_); bpy.data.meshes.remove(tm_); ob.evaluated_get(dg).to_mesh_clear()
    tree = BVHTree.FromBMesh(bm); bm.free()
    px, py, pz = s['pos']; fx, fy, fz = s['tgt'][0] - px, s['tgt'][1] - py, s['tgt'][2] - pz; n = math.sqrt(fx * fx + fy * fy + fz * fz); fx, fy, fz = fx / n, fy / n, fz / n
    rx, rz = -fz, fx; n = math.hypot(rx, rz); rx, rz = rx / n, rz / n
    ux, uy, uz = -rz * fy, rz * fx - rx * fz, rx * fy
    th = math.tan(math.radians(s['fov']) / 2) * OV; tw = th * RW / RH
    GW = 240 if RW >= RH else 120; GH = max(2, round(GW * RH / RW)); nx, ny = GW + 1, GH + 1
    D = np.full((ny, nx), np.nan, dtype=np.float32); o = Vector((px, -pz, py))
    for j in range(ny):
        b = (1 - 2 * j / (ny - 1)) * th
        for i in range(nx):
            a = (2 * i / (nx - 1) - 1) * tw
            dx, dy, dz = fx + rx * a + ux * b, fy + uy * b, fz + rz * a + uz * b
            h = tree.ray_cast(o, Vector((dx, -dz, dy)).normalized(), 30.0)
            if h[0] is not None: D[j, i] = h[3]
    hit = ~np.isnan(D)
    if not hit.any(): return None
    F = np.where(hit, D, 0.0); W = hit.astype(np.float32)
    for _ in range(max(nx, ny)):   # 往外補：每一輪取四鄰的平均，直到每一格都有值
        if W.min() > 0: break
        P = np.pad(F * W, 1, mode='edge'); Q = np.pad(W, 1, mode='edge')
        S = P[:-2, 1:-1] + P[2:, 1:-1] + P[1:-1, :-2] + P[1:-1, 2:]; C = Q[:-2, 1:-1] + Q[2:, 1:-1] + Q[1:-1, :-2] + Q[1:-1, 2:]
        grow = (W == 0) & (C > 0); F = np.where(grow, S / np.maximum(C, 1e-6), F); W = np.where(grow, 1.0, W)
    F = np.clip(np.where(hit, D, F), 0.3, 8.0)
    q = (np.clip(0.3 / F, 0, 1) * 65535.0 + 0.5).astype(np.uint16)
    Image.fromarray(np.dstack([(q >> 8).astype(np.uint8), (q & 255).astype(np.uint8), np.zeros_like(q, dtype=np.uint8)])).save(os.path.join(POUT, '%s-%s-bpd.png' % (DEVICE, s['name'])), optimize=True)
    return [GW, GH]


def boat_plate(s, name, expo, bloomed):
    """船層：同一台相機再算一次，只有自己那艘船入鏡（其餘的東西 holdout：鏡頭看不到，但照樣反光、擋光、打光）、霧不入鏡。
    存成一張 2×3 的圖：天光、日出、提燈（含自己那盞燈照在船上的光）、紙窗四層船身（直接光量，alpha＝覆蓋率），
    右下那格是燈芯的泛光（以提燈的權重疊加，連船身一起蓋）；左下留空。那盞燈照在水上、霧裡的光在各站的提燈層裡。"""
    from PIL import Image
    keep = {}
    for o_ in bpy.data.objects:
        if o_.type != 'MESH': continue
        keep[o_.name] = (o_.is_holdout, o_.visible_camera)
        if o_ in PROW_PARTS: o_.visible_camera = True
        elif o_ is fog: o_.visible_camera = False
        else: o_.is_holdout = True
    sc.render.film_transparent = True
    for g_ in LGX: CFO[g_].file_name = '_%s-%s-bp-' % (DEVICE, name)
    exr = os.path.join(POUT, '_%s-%s-bp.exr' % (DEVICE, name)); sc.render.filepath = exr
    t0 = time.time(); bpy.ops.render.render(write_still=True)
    for n_, (h_, v_) in keep.items():
        o_ = bpy.data.objects[n_]; o_.is_holdout = h_; o_.visible_camera = v_
    sc.render.film_transparent = False
    im = bpy.data.images.load(exr); a = np.empty(RW * RH * 4, dtype=np.float32); im.pixels.foreach_get(a); bpy.data.images.remove(im); os.remove(exr)
    al = np.clip(a.reshape(RH, RW, 4)[::-1, :, 3], 0, 1).copy()
    G = {}
    for g_ in LGX:
        f_ = os.path.join(POUT, '_%s-%s-bp-%s.exr' % (DEVICE, name, g_))
        im_ = bpy.data.images.load(f_); q_ = np.empty(RW * RH * 4, dtype=np.float32); im_.pixels.foreach_get(q_); bpy.data.images.remove(im_); os.remove(f_)
        G[g_] = np.maximum(q_.reshape(RH, RW, 4)[::-1, :, :3], 0) * (al[..., None] > 0.003)
    glow = np.maximum(bloomed(G['lan'] * expo) - G['lan'] * expo, 0)   # 燈芯的泛光：第六格，疊在所有東西上面（連自己的船）
    lum = glow @ np.array([0.2126, 0.7152, 0.0722], dtype=np.float32)
    rows = np.where((al > 0.004).any(1) | (lum > 0.01).any(1))[0]
    if not len(rows): return None
    y0 = max(int(rows.min() - 0.02 * RH), 0) // 2 * 2
    cw = min(RW, int(os.environ.get('BP_TILE', 1728 if RW >= RH else 864))); k_ = cw / RW; ch = max(2, round((RH - y0) * k_))
    def down(x): return np.asarray(Image.fromarray(np.ascontiguousarray(x[y0:]).astype(np.float32), 'F').resize((cw, ch), Image.Resampling.BOX))
    cov = down(al)
    def tile(lin, alpha):
        enc = (np.maximum(lin, 0) / (1 + np.maximum(lin, 0))) ** (1 / 2.2)
        return Image.fromarray(np.dstack([np.uint8(np.clip(enc * 255 + .5, 0, 255)), np.uint8(np.clip(alpha * 255 + .5, 0, 255))]))
    # 兩欄三列：桌機最寬 2 × 1728 = 3456 px，手機也在 4096 以內（有些手機的 WebGL 最大貼圖就是 4096）
    CELLS = dict(sky=(0, 0), sun=(1, 0), lan=(0, 1), win=(1, 1), glow=(1, 2))
    atlas = Image.new('RGBA', (cw * 2, ch * 3))
    for g_ in ('sky', 'sun', 'lan', 'win'):
        lin = np.stack([down(G[g_][:, :, c] * expo) for c in range(3)], -1) / np.maximum(cov, 0.004)[..., None]   # 直接光量（未乘覆蓋率）
        atlas.paste(tile(lin * (cov[..., None] > 0.004), cov), (CELLS[g_][0] * cw, CELLS[g_][1] * ch))
    atlas.paste(tile(np.stack([down(glow[:, :, c]) for c in range(3)], -1), np.ones_like(cov)), (CELLS['glow'][0] * cw, CELLS['glow'][1] * ch))
    f = '%s-%s-bp.webp' % (DEVICE, name); atlas.save(os.path.join(POUT, f), quality=int(os.environ.get('BP_Q', 90)), method=6, exact=True)
    grid = boat_depth(dict(s, name=name))
    print('boat plate', name, 'rows from', y0, 'tile', cw, ch, round(time.time() - t0, 1), 's')
    return dict(atlas=f, depth='%s-%s-bpd.png' % (DEVICE, name), box=[0, round(y0 / RH, 5), 1, 1], grid=grid, layout=[2, 3], cells=CELLS)


meta = {}
mpath = os.path.join(POUT, 'plates-%s.json' % DEVICE)
if os.path.exists(mpath): meta = json.load(open(mpath))
layer_stations = {
    name for name, record in meta.get('stations', {}).items()
    if all(os.path.isfile(os.path.join(POUT, record.get('bundle', ''), f'{DEVICE}-{name}-{group}.jpg')) for group in LG)
}
EXPO = float(os.environ.get('EXPOSURE', 0)) or meta.get('exposure', 0)
# 鏡頭在自己船上的位置：船的中線在鏡頭右邊幾公尺（坐得靠左舷，才看得到左舷外提燈落在水裡的倒影）、船身原點在鏡頭前方幾公尺
SEAT_X = float(os.environ.get('PROW_OFFX_PORT' if PORT else 'PROW_OFFX', lerp(.38, .22, PORT)))
SEAT_Z = float(os.environ.get('PROW_OFFZ_PORT' if PORT else 'PROW_OFFZ', lerp(1.1, .2, PORT)))   # 直式畫面：人站得靠近船頭，只看到艏尖那一小段（約畫面高度的兩成）
for name in WANT:
    right_view = name.endswith('-right12')
    base_name = name.removesuffix('-right12')
    s = STN[base_name]; t0_ = time.time()
    REAL_PROW_CAM = base_name == 'prow' and bool(os.environ.get('PROW_AT'))
    if REAL_PROW_CAM:   # 前景的船：一律用水道直線段那一站（b3）的真實相機和船的相對位置來拍，只把整組搬到取樣的那一站去吃那裡的光。
        # 各列的輪廓因此完全一樣（站與站之間內插不會出現兩層船板）；網頁端再把提燈釘在它真正的投影位置上，對得上底圖裡的倒影
        canon_ = STN[os.environ.get('PROW_CANON', 'b3')]; at_ = STN[os.environ['PROW_AT']]
        mx_, mz_ = at_['pos'][0] - canon_['pos'][0], at_['pos'][2] - canon_['pos'][2]
        s = dict(canon_, pos=(canon_['pos'][0] + mx_, canon_['pos'][1], canon_['pos'][2] + mz_), tgt=(canon_['tgt'][0] + mx_, canon_['tgt'][1], canon_['tgt'][2] + mz_), pa=1.0)
    if right_view:
        x, y, z = s['pos']
        tx, _, tz = s['tgt']
        span = math.hypot(z - tz, tx - x)
        s = dict(s, pos=(x + 0.12 * (z - tz) / span, y, z + 0.12 * (tx - x) / span))
    co.location = (s['pos'][0], -s['pos'][2], s['pos'][1])
    d = Vector((s['tgt'][0] - s['pos'][0], -(s['tgt'][2] - s['pos'][2]), s['tgt'][1] - s['pos'][1])); co.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()
    cam.lens = 12.0 / (math.tan(math.radians(s['fov']) / 2) * OV); cam.dof.focus_distance = s['focus']; PROW = name == 'prow'
    pr = OB['prow']; yaw = -math.atan2(s['tgt'][0] - s['pos'][0], s['pos'][2] - s['tgt'][2]) * 0.7
    for q_ in PROW_PARTS:
        if PROW: q_.location = (s['pos'][0] + SEAT_X, -(s['pos'][2] - SEAT_Z), -.015 - (1 - s['pa']) * 1.6); q_.rotation_euler = (0, 0, yaw)   # 鏡頭自己的船頭：放在每一站的實際位置，吃得到岸上的燈
        elif s.get('pa', 0) > .99:
            q_.location=(s['pos'][0] + SEAT_X, -(s['pos'][2] - SEAT_Z), -.015)   # 直式畫面：船往鏡頭這邊收一點，船頭落在畫面更下方、佔的面積小
            q_.rotation_euler=(0,0,yaw)
        else: q_.location = (0, -40, -30)
    if PROW and os.environ.get('PROW_AT') and not REAL_PROW_CAM:
        from mathutils import Matrix
        sample = STN[os.environ['PROW_AT']]
        pos = sample['pos']; target = sample['tgt']
        direction = -math.atan2(target[0]-pos[0], pos[2]-target[2])
        reference = -math.atan2(s['tgt'][0]-s['pos'][0], s['pos'][2]-s['tgt'][2])
        turn = Matrix.Rotation(direction-reference, 3, 'Z')
        eye = co.location.copy()
        # Move the reference lens and the boat together to register every shadow on the same wood.
        afloat_eye = Vector((pos[0], -pos[2], eye.z - .015 - PROW_PARTS[0].location.z))
        for part in PROW_PARTS:
            part.location = afloat_eye + turn @ (part.location-eye)
            part.rotation_euler = (turn @ part.rotation_euler.to_matrix()).to_euler()
        co.location = afloat_eye
        co.rotation_euler = (turn @ co.rotation_euler.to_matrix()).to_euler()
        sc.render.use_border=True; sc.render.use_crop_to_border=False
        sc.render.border_min_y=0.; sc.render.border_max_y=.48
        sc.render.border_min_x=.10; sc.render.border_max_x=1.
    separate_prow_lights = PROW and os.environ.get('PROW_LIGHTS') == '1'
    so2.hide_render = PROW and not separate_prow_lights
    for g_ in LGX: CFO[g_].file_name = '_%s-%s-' % (DEVICE, name)
    for o_ in bpy.data.objects:
        if o_.type == 'MESH' and o_ not in PROW_PARTS: o_.visible_camera = not PROW
        elif o_ in PROW_PARTS: o_.visible_camera = PROW   # 沿途各站：自己的船只留倒影和燈光，船身由前景那一層來畫   # 船頭那張：其餘的東西照樣打光、但不入鏡
    if not PROW and s.get('pa', 0) > .99:
        bpy.context.view_layer.update()
        local = Vector((PROW_LAMP[0] - PROW_POS[0],
                        PROW_POS[2] - PROW_LAMP[2],
                        PROW_LAMP[1] - PROW_POS[1]))
        if 'Prow lantern aperture' not in bpy.data.objects:
            aperture = bpy.data.lights.new('Prow lantern aperture', 'POINT')
            aperture.color = (1.0, .49, .19)
            aperture.shadow_soft_size = .070
            emitter = bpy.data.objects.new(aperture.name, aperture)
            sc.collection.objects.link(emitter)
            emitter.lightgroup = 'lan'
        emitter = bpy.data.objects['Prow lantern aperture']
        emitter.data.energy = float(os.environ.get('APERTURE_WATTS', '5.5'))
        emitter.hide_render = False
        emitter.location = pr.matrix_world @ local + Vector((0, 0, -.14))
    elif 'Prow lantern aperture' in bpy.data.objects:
        bpy.data.objects['Prow lantern aperture'].hide_render = True
    sc.render.film_transparent = PROW; sc.render.image_settings.color_mode = 'RGBA'
    exr = os.path.join(POUT, '_%s-%s.exr' % (DEVICE, name)); sc.render.filepath = exr
    bpy.ops.render.render(write_still=True)
    im = bpy.data.images.load(exr); a = np.empty(RW * RH * 4, dtype=np.float32); im.pixels.foreach_get(a); a = a.reshape(RH, RW, 4)[::-1].copy(); bpy.data.images.remove(im); al = a[:, :, 3].copy(); a = a[:, :, :3]
    if PROW: a = np.where(al[..., None] > 0.004, a / np.maximum(al, 0.004)[..., None], 0.0).astype(np.float32)
    def _exr(pth):
        im_ = bpy.data.images.load(pth); q_ = np.empty(RW * RH * 4, dtype=np.float32); im_.pixels.foreach_get(q_); bpy.data.images.remove(im_); return np.maximum(q_.reshape(RH, RW, 4)[::-1, :, :3], 0).copy()
    LAY = {}
    if not PROW or separate_prow_lights:
        LAY = {g_: _exr(os.path.join(POUT, '_%s-%s-%s.exr' % (DEVICE, name, g_))) for g_ in LG}
        if separate_prow_lights:
            # Cycles combines transparent object edges against black. Store straight
            # radiance for the browser, which applies coverage after mixing the lights.
            coverage = np.maximum(al[..., None], 0.004)
            LAY = {g: np.where(al[..., None] > 0.004, v / coverage, 0.0) for g, v in LAY.items()}
        a = LAY['sky'] + LAY['lan'] + LAY['win']
    lum = a @ np.array([0.2126, 0.7152, 0.0722], dtype=np.float32)
    if not EXPO: EXPO = float(os.environ.get('AUTO', 0.05)) / max(float(np.percentile(lum, 55)), 1e-6); print('auto exposure', EXPO)
    from PIL import Image as _I
    def bloomed(x):
        br = np.maximum(x - 0.5, 0) * np.clip((x - 0.5) / 0.5, 0, 1)
        pad_y, pad_x = -RH % 4, -RW % 4
        if pad_y or pad_x:
            br = np.pad(br, ((0, pad_y), (0, pad_x), (0, 0)), mode='edge')
        height, width = br.shape[:2]
        sm = br.reshape(height // 4, 4, width // 4, 4, 3).mean((1, 3))
        glow = 0.45 * blur(sm, 3) + 0.35 * blur(sm, 10) + 0.2 * blur(sm, 28)
        gl = np.dstack([np.asarray(_I.fromarray(np.ascontiguousarray(glow[:, :, k_]).astype(np.float32), 'F').resize((width, height), _I.BILINEAR))[:RH, :RW] for k_ in range(3)])
        return x + gl * float(os.environ.get('BLOOM', 0.5))
    x = bloomed(a * EXPO)
    for g_ in LAY:
        if not PROW:
            _I.fromarray((np.clip(enc_layer(bloomed(LAY[g_] * EXPO)), 0, 1) * 255 + 0.5).astype(np.uint8)).save(os.path.join(POUT, '%s-%s-%s.jpg' % (DEVICE, name, g_)), quality=int(os.environ.get('JPGQL', 88 if g_ == 'sky' else 84)), subsampling=0)
        if os.environ.get('KEEP_EXR', '0') != '1': os.remove(os.path.join(POUT, '_%s-%s-%s.exr' % (DEVICE, name, g_)))
    c = film(x); l = c @ np.array([0.299, 0.587, 0.114], dtype=np.float32)
    c = l[..., None] * 0.08 + c * 0.92
    tt = np.clip((l - 0.06) / 0.54, 0, 1); tt = tt * tt * (3 - 2 * tt)
    c = c * (np.array([0.88, 0.96, 1.1]) * (1 - tt[..., None]) + np.array([1.04, 1.0, 0.94]) * tt[..., None])
    from PIL import Image
    c8 = (np.clip(c, 0, 1) * 255 + 0.5).astype(np.uint8)
    if PROW:   # 去背、裁到船頭的範圍
        ys, xs = np.where(al > 0.004); x0_, x1_, y0_, y1_ = max(xs.min() - 4, 0), min(xs.max() + 5, RW), max(ys.min() - 4, 0), RH
        if REAL_PROW_CAM:   # 各站用同一個固定的裁切框：五個位置的光層才能排進同一張圖、在站與站之間直接內插
            fx0, fy0, fx1 = [float(v) for v in os.environ['PROW_CROP'].split(',')] if os.environ.get('PROW_CROP') else (0.0, 0.50, 1.0) if PORT else (0.24, 0.40, 0.98)
            x0_, x1_, y0_, y1_ = int(fx0 * RW) // 2 * 2, int(fx1 * RW) // 2 * 2, int(fy0 * RH) // 2 * 2, RH
        Image.fromarray(np.dstack([c8, (np.clip(al, 0, 1) * 255 + 0.5).astype(np.uint8)])[y0_:y1_, x0_:x1_]).save(os.path.join(POUT, '%s-prow.png' % DEVICE), optimize=True)
        meta['prow'] = dict(box=[round(x0_ / RW, 5), round(y0_ / RH, 5), round(x1_ / RW, 5), round(y1_ / RH, 5)], tan=round(math.tan(math.radians(s['fov']) / 2) * OV, 5), aspect=round(RW / RH, 5))
        if REAL_PROW_CAM:   # 提燈在這張圖裡的位置、以及它相對於船的位置：網頁端用來把這一層釘在燈真正的投影上
            from bpy_extras.object_utils import world_to_camera_view
            bpy.context.view_layer.update()
            lamp_ob = next(o for o in PROW_PARTS if o.lightgroup in ('lan', 'bow'))
            lv_ = [lamp_ob.matrix_world @ v.co for v in lamp_ob.data.vertices]
            lp0_ = Vector((PROW_LAMP[0] - PROW_POS[0], -(PROW_LAMP[2] - PROW_POS[2]), PROW_LAMP[1] - PROW_POS[1]))   # 模型座標裡的燈心（x、往前、往上）
            lcw = PROW_PARTS[0].matrix_world @ lp0_; lo_ = lcw - Vector((0, 0, .10)); hi_ = lcw + Vector((0, 0, .10))
            bb_ = (Vector((min(v.x for v in lv_), min(v.y for v in lv_), min(v.z for v in lv_))) + Vector((max(v.x for v in lv_), max(v.y for v in lv_), max(v.z for v in lv_)))) / 2
            print('prow lamp', [round(v, 3) for v in lcw], 'emitter bbox centre', [round(v, 3) for v in bb_])
            pc_, pt_, pb_ = (world_to_camera_view(sc, co, q) for q in (lcw, Vector((lcw.x, lcw.y, hi_.z)), Vector((lcw.x, lcw.y, lo_.z))))
            cu = lambda q: (q.x * RW - x0_) / (x1_ - x0_); cv = lambda q: ((1 - q.y) * RH - y0_) / (y1_ - y0_)
            rel = lcw - PROW_PARTS[0].location; ca, sa = math.cos(-yaw), math.sin(-yaw)
            lx_, ly_ = rel.x * ca - rel.y * sa, rel.x * sa + rel.y * ca   # 船身朝正前方時的位置
            meta['prow'].update(afloat=True, lamp=[round(cu(pc_), 4), round(cv(pc_), 4), round(abs(cv(pb_) - cv(pt_)) / 2, 4)],
                                lampLocal=[round(lx_, 4), round(rel.z, 4), round(-ly_, 4)], boatOffset=[round(SEAT_X, 4), -.015, round(-SEAT_Z, 4)])
        if separate_prow_lights:
            from prow_lights import save_prow_lights
            save_prow_lights(POUT, DEVICE, meta['prow'], LG, LAY, al, (x0_, y0_, x1_, y1_), EXPO)
    else:
        Image.fromarray(c8).save(os.path.join(POUT, '%s-%s.jpg' % (DEVICE, name)), quality=int(os.environ.get('JPGQ', 86)), subsampling=0)
        baked_prow = s.get('pa', 0) > .99
        gw_, gh_, th_ = aux(s, name)
        meta.setdefault('stations', {})[name] = dict(pos=[round(v, 4) for v in s['pos']], tgt=[round(v, 4) for v in s['tgt']], fov=round(s['fov'], 3), focus=round(s['focus'], 2), tan=round(th_, 5), aspect=round(RW / RH, 5), grid=[gw_, gh_], path=name[0] in 'habc' and name not in ('boat',), w=RW, h=RH)
    meta['layers'] = list(LG); meta['exposure'] = EXPO; meta['boat'] = dict(bow=[round(float(v), 3) for v in bw((0, 0, -BL / 2 * 0.8))], stern=[round(float(v), 3) for v in bw((0, 0, BL / 2 * 0.8))])
    meta['boat'].update(waterline=waterline(), mooringPosts=MOORING_POSTS, portLamps=PORT_LAMPS)
    record = meta['prow'] if PROW else meta['stations'][name]
    record.update(w=RW, h=RH, spp=RSPP, sceneRevision=SCENE_REVISION)
    if not PROW and baked_prow: record['prowAfloat'] = True
    if not PROW and not right_view and baked_prow and os.environ.get('BOAT_PLATE', '1') == '1':
        record['bp'] = boat_plate(s, name, EXPO, bloomed)
        meta['boatSeat'] = [round(SEAT_X, 4), -.015, round(-SEAT_Z, 4)]; meta['boatYaw'] = 0.7
    if name == 'a00':
        record.update(between=['hero', 'a0'], parentSceneRevision=SCENE_REVISION)
    if right_view:
        record.update(path=False, sideOf=base_name)
    meta['cameraNames'] = sorted(STN)
    if not PROW: layer_stations.add(name)
    meta['layerStations'] = sorted(layer_stations)
    with open(mpath + '.tmp', 'w') as manifest:
        json.dump(meta, manifest, separators=(',', ':'))
    os.replace(mpath + '.tmp', mpath)
    print('rendered', name, RW, RH, RSPP, 'spp', round(time.time() - t0_, 1), 's', 'median', float(np.median(lum)), 'p99', float(np.percentile(lum, 99)))
print('plates done', round(time.time() - T0, 1), 's')
