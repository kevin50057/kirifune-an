# 京都石渠街景：以 Blender（bpy）程序化建模 → Cycles 烘焙光照 → 匯出網格（street.json）+ 貼圖
# 用法：python3 blender/build_street.py <atlas_px> <samples>
# 座標以 three.js 慣例撰寫（x 右、y 上、z 朝鏡頭），建網格時才轉成 Blender 的 Z-up。
import bpy, math, random, json, sys, os, time
import numpy as np
from hull import LENGTH as BL, section as st, waterline

ATLAS = int(sys.argv[1]) if len(sys.argv) > 1 else 1024
SPP = int(sys.argv[2]) if len(sys.argv) > 2 else 16
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.environ.get('OUT_DIR') or os.path.join(ROOT, 'assets'); os.makedirs(OUT, exist_ok=True)
DATA_DIR = os.environ.get('OUT_DIR') or os.path.join(ROOT, 'src')
R = random.Random(20261126)
RX = random.Random(4242)   # 第二輪之後新增的外觀隨機，另開一條，不擾動既有配置
RC = random.Random(77)     # 只用在外觀上的隨機（色差、參差、小道具），不動到街道配置
T0 = time.time()

CANAL = 2.5; Y0 = 1.05; FX = 3.75
NZ0, NZ1, NX = 0.7, 2.62, 3.3   # 石階凹口：z 範圍與內側 x
BOAT_POS = (1.0, 0.0, -3.2); BOAT_YAW = 0.24; BOATK = {}
SET = [0.0]     # 目前這棟房子的退縮量
CUR = dict(tone=1.0, edge=False)
JIT_MATS = {'stone_block', 'bark', 'wood_post', 'wood_h', 'wood_under', 'stone_cope', 'stone_base', 'stone_vous', 'tile', 'boat_rail', 'boat_cap', 'boat_deck', 'boat_roof', 'boat_roof_under', 'bamboo_pole', 'signboard'}
EDGE_MATS = {'wood_post', 'wood_h', 'stone_cope', 'stone_vous', 'boat_rail', 'boat_cap', 'boat_deck', 'signboard'}
WALL_MATS = {'wood_v', 'wood_v2', 'plaster', 'ochre'}
def piece(mat, amt=0.14):
    CUR['tone'] = RC.uniform(1 - amt, 1 + amt) if mat in JIT_MATS else 1.0; CUR['edge'] = mat in EDGE_MATS
def piece_end():
    CUR['tone'] = 1.0; CUR['edge'] = False
P = []          # patches
GLOWS = []      # [x,y,z,size,gain]
MOORING_POSTS = []
PORT_LAMPS = []

# ------------------------------------------------------------------ primitives
PROW_TONE = 0.9   # 鏡頭自己的船頭壓暗：它是前景的框，不是主角
def grid(pts, nu, nv, mat, w, h, dens=1.0, smooth=False, obj='street', emis=None, planar=False, mark=None):
    zmean = sum(float(p[2]) for p in pts) / len(pts)
    tone_ = CUR['tone'] * (PROW_TONE if OBJ[0] == 'prow' and emis is None else 1.0)
    xmean = sum(float(p[0]) for p in pts) / len(pts)
    # 三張貼圖：0 = 河船 + 船頭 + 右岸近景，2 = 左岸近景（鏡頭貼著走的那一側），1 = 其餘街景（拆成兩個物件分開烘，壓低記憶體峰值）
    solo = OBJ[0] in ('boat', 'prow'); at = 0 if solo else 1 if ATL[0] == 1 else 0 if xmean >= 0 else 2
    P.append(dict(pts=[(float(p[0]), float(p[1]), float(p[2])) for p in pts], nu=nu, nv=nv, mat=mat,
                  w=float(w), h=float(h), dens=dens * ZONE[0], smooth=smooth, emis=emis, atlas=at, tone=tone_, edge=CUR['edge'], planar=planar, mark=mark,
                  obj=OBJ[0] if solo else ('street0' if zmean > -0.5 else 'street5') if at == 0 else ('street3' if zmean > -0.5 else 'street4') if at == 2 else 'street1' if zmean > -16 else 'street6' if zmean > -24 else 'street2' if zmean > -40 else 'street7'))   # 每張貼圖的街景都拆成兩個物件烘：單一物件佔滿整張 4096 會吃掉 6 GB 以上
ZONE = [1.0]; OBJ = ['street']; ATL = [0]   # ATL 0 = 首幕近景 + 船，1 = 其餘街景

def bar(p0, p1, a, b, mat, up=(0, 1, 0), caps='01', **k):
    """沿 p0→p1 的方材；a 為水平向截面寬、b 為 up 向截面高"""
    p0 = np.array(p0, float); p1 = np.array(p1, float); ax = p1 - p0; ax = ax / np.linalg.norm(ax)
    u = np.array(up, float)
    if abs(np.dot(u, ax)) > 0.95: u = np.array([1.0, 0, 0])
    e1 = np.cross(u, ax); e1 /= np.linalg.norm(e1); e2 = np.cross(ax, e1)
    cs = [e1 * a / 2 - e2 * b / 2, e1 * a / 2 + e2 * b / 2, -e1 * a / 2 + e2 * b / 2, -e1 * a / 2 - e2 * b / 2]
    piece(mat)
    for i in range(4):
        c0, c1 = cs[i], cs[(i + 1) % 4]
        quad(p0 + c0, p0 + c1, p1 + c1, p1 + c0, mat, **k)
    if '1' in caps: quad(p1 + cs[0], p1 + cs[1], p1 + cs[2], p1 + cs[3], mat, **k)
    if '0' in caps: quad(p0 + cs[0], p0 + cs[3], p0 + cs[2], p0 + cs[1], mat, **k)
    piece_end()

def quad(p0, p1, p2, p3, mat, **k):
    w = np.linalg.norm(np.subtract(p1, p0)); h = np.linalg.norm(np.subtract(p3, p0))
    grid([p0, p1, p3, p2], 1, 1, mat, w, h, **k)

FACES = {'+x': [(1, -1, -1), (1, 1, -1), (1, 1, 1), (1, -1, 1)], '-x': [(-1, -1, 1), (-1, 1, 1), (-1, 1, -1), (-1, -1, -1)],
         '+y': [(-1, 1, -1), (-1, 1, 1), (1, 1, 1), (1, 1, -1)], '-y': [(-1, -1, -1), (1, -1, -1), (1, -1, 1), (-1, -1, 1)],
         '+z': [(-1, -1, 1), (1, -1, 1), (1, 1, 1), (-1, 1, 1)], '-z': [(-1, -1, -1), (-1, 1, -1), (1, 1, -1), (1, -1, -1)]}
ALL = ('+x', '-x', '+y', '-y', '+z', '-z')

def box(c, s, mat, faces=ALL, rz=0.0, ry=0.0, **k):
    c = np.array(c, float); hs = np.array(s, float) / 2
    cz, sz, cy, sy = math.cos(rz), math.sin(rz), math.cos(ry), math.sin(ry)
    def tr(sg):
        x, y, z = hs * np.array(sg)
        x, y = x * cz - y * sz, x * sz + y * cz
        x, z = x * cy + z * sy, -x * sy + z * cy
        return c + np.array([x, y, z])
    keep = CUR['tone'] != 1.0   # 外層已指定色差（同一物件的多個 box 共用）時不重抽
    if not keep: piece(mat)
    for f in faces:
        quad(*[tr(sg) for sg in FACES[f]], mat, **k)
    if not keep: piece_end()

def worn_coping(c, size, mat, faces, rz, ry):
    # Vary the worn arris on each slab. Adjacent sections share vertices.
    hx, hy, hz = np.asarray(size) / 2
    stone_rng = random.Random(int(round(c[2] * 1000)) + (137 if c[0] < 0 else 271))
    cz, sz, cy, sy = math.cos(rz), math.sin(rz), math.cos(ry), math.sin(ry)
    def vertex(x, y, z):
        x, y = x * cz - y * sz, x * sz + y * cz
        return (c[0] + x * cy + z * sy, c[1] + y, c[2] - x * sy + z * cy)
    rings = []
    # A few slabs were split and pinned back in place. Retain the original four
    # sections, face order and material slots so neighbouring scan UVs do not move.
    sites = (-3.8,-6.6,-13.1,-17.2,-24.3,-32.4) if c[0]<0 else (3.0,-5.9,-14.2,-22.2,-33.7)
    splice = hz>.34 and any(abs(c[2]-site)<hz for site in sites)
    split = hz*.17*math.sin(c[2]*4.7)
    stations = (-hz, split-.012, split+.012, hz) if splice else (-hz,-.43*hz,.24*hz,hz)
    for n, z in enumerate(stations):
        water_chip = stone_rng.uniform(.009, .043)
        left, right = (water_chip, .005) if c[0] > 0 else (.005, water_chip)
        profile = [(-hx, -hy), (hx, -hy), (hx, hy - right),
                   (hx - right, hy), (-hx + left, hy), (-hx, hy - left)]
        if splice:
            # The scarf crosses the slab diagonally. The reset end has settled
            # below the original cap and its water-facing lip is chipped away.
            slope = (.18 if c[0]<0 else -.18) if n in (1,2) else 0
            settled = (0,0,-.027,-.018)[n]
            retreat = (0,.049,.016,.003)[n]
            profile = [(x + math.copysign(retreat,c[0]) if x*c[0]<0 else x, y) for x,y in profile]
            rings.append([vertex(x,y+settled,z+slope*x) for x,y in profile])
        else:
            rings.append([vertex(x,y,z) for x,y in profile])
    piece(mat)
    tone = CUR['tone']
    for i,(a,b) in enumerate(zip(rings,rings[1:])):
        if splice:
            CUR['tone'] = tone*(1.0,.48,1.30)[i]
        for j in range(6):
            k = (j + 1) % 6
            quad(a[j], a[k], b[k], b[j], mat)
    for ring, reverse in ((rings[0], True), (rings[-1], False)):
        for indices in ((0,1,2,5), (5,2,3,4)):
            quad(*(ring[i] for i in (indices[::-1] if reverse else indices)), mat)
    piece_end()


def cyl(p0, p1, r, mat, n=6, r1=None, arc=2 * math.pi, e2=None, **k):
    p0 = np.array(p0, float); p1 = np.array(p1, float); a = p1 - p0; L = np.linalg.norm(a); a = a / L
    if e2 is None:
        t = np.array([0, 1, 0.]) if abs(a[1]) < 0.9 else np.array([1, 0, 0.])
        e1 = np.cross(t, a); e1 /= np.linalg.norm(e1); e2 = np.cross(a, e1)
    else:
        e2 = np.array(e2, float); e1 = np.cross(e2, a); e1 /= np.linalg.norm(e1)
    pts = []
    for pc, rr in ((p0, r), (p1, r1 if r1 is not None else r)):
        for i in range(n + 1):
            th = arc * i / n
            pts.append(pc + rr * (math.cos(th) * e1 + math.sin(th) * e2))
    keep = CUR['tone'] != 1.0
    if not keep: piece(mat, 0.1); CUR['edge'] = False
    grid(pts, n, 1, mat, arc * r, L, smooth=True, **k)
    if not keep: piece_end()

def laid_mooring_line(path, radius, sections=(26, 26, 26), material='rope_pale'):
    """Sweep three hemp strands around a continuous centreline using distance for the twist."""
    points = np.array(path, dtype=float)
    lengths = np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(points, axis=0), axis=1))]
    pitch = radius * 7.5
    distances = np.linspace(0, lengths[-1], int(math.ceil(12 * lengths[-1] / pitch)) + 1)
    centers = np.column_stack([np.interp(distances, lengths, points[:, k]) for k in range(3)])
    axis = np.gradient(centers, axis=0)
    axis /= np.linalg.norm(axis, axis=1)[:, None]
    # Transport the cross-section around the post without a twist at each new segment.
    normal = np.empty_like(axis)
    ref = np.array((0.0, 1.0, 0.0))
    for j, direction in enumerate(axis):
        ref = ref - direction * np.dot(ref, direction)
        ref /= np.linalg.norm(ref)
        normal[j] = ref
    other = np.cross(axis, normal)
    angles = np.linspace(0, math.tau, 8)
    for strand, tone in enumerate((0.75, 0.92, 0.84)):
        phase = (math.tau * (distances / pitch + strand / 3))[:, None]
        outward = np.cos(phase) * normal + np.sin(phase) * other
        strand_center = centers + radius * 0.46 * outward
        tangent = np.gradient(strand_center, axis=0)
        tangent /= np.linalg.norm(tangent, axis=1)[:, None]
        side = np.cross(tangent, outward)
        side /= np.linalg.norm(side, axis=1)[:, None]
        outward = np.cross(side, tangent)
        rings = strand_center[:, None, :] + radius * 0.58 * (
            np.cos(angles)[None, :, None] * outward[:, None, :] +
            np.sin(angles)[None, :, None] * side[:, None, :])
        CUR['tone'] = tone
        # The previous line used 78 UV patches. Keeping 26 per strand also
        # preserves the seeded timber and stone variations drawn after this rope.
        bounds = np.linspace(0, len(centers) - 1, sections[strand] + 1, dtype=int)
        for first, last in zip(bounds, bounds[1:]):
            grid(rings[first:last + 1].reshape(-1, 3), len(angles) - 1, last - first,
                 material, math.tau * radius * 0.58, distances[last] - distances[first],
                 dens=0.9, smooth=True)
    piece_end()


def mooring_post(bottom, top, radius, top_radius):
    cyl(bottom, top, radius, 'wood_post', n=10, r1=top_radius)
    t = -bottom[1] / (top[1] - bottom[1])
    if 0 <= t <= 1:
        MOORING_POSTS.append(dict(
            x=round(float(bottom[0] + t * (top[0] - bottom[0])), 5),
            z=round(float(bottom[2] + t * (top[2] - bottom[2])), 5),
            radius=round(radius + t * (top_radius - radius), 5)))

def ellipsoid(c, rx, ry, mat, nu=8, nv=5, trunc=None, **k):
    pts = []; pm = trunc or math.pi / 2; ry = ry / math.sin(pm)   # trunc：上下截掉（提燈的口），高度仍是 ±ry
    for j in range(nv + 1):
        ph = -pm + 2 * pm * j / nv
        for i in range(nu + 1):
            th = -2 * math.pi * i / nu
            pts.append((c[0] + rx * math.cos(ph) * math.cos(th), c[1] + ry * math.sin(ph), c[2] + rx * math.cos(ph) * math.sin(th)))
    grid(pts, nu, nv, mat, 2 * math.pi * rx, math.pi * ry, smooth=True, **k)

def washi_hoops(u, v, count):
    """Centre each irregular bamboo hoop in both the mesh and the paper texture."""
    theta = math.tau * u
    return (count*v + .24*np.sin(math.tau*v) - .13*np.sin(2*math.tau*v)
            + np.sin(math.pi*v) * (.14*np.sin(theta+2.4*v) + .06*np.sin(2*theta-5*v)))

def ribbed_lantern(center, radius, half_height, ribs, phase, mat, **surface):
    """Paper held away from the candle by bamboo hoops; worn paper sags between them."""
    points = []
    hero_paper = surface.get("emis", {}).get("kind") == "chochin_washi"
    around, rows = (40, ribs * 6) if hero_paper else (28, ribs * 3)
    for j in range(rows + 1):
        v = j / rows
        belly = math.sin(math.pi * v)
        shoulder = 0.40 + 0.60 * max(0, belly) ** 0.60
        for i in range(around + 1):
            angle = -math.tau * i / around
            twist = 0.11 * math.sin(angle + phase + v * 2.1) * belly
            rib = 1 - 0.037 * (0.5 - 0.5 * math.cos(math.tau * (ribs * v + twist)))
            if hero_paper:
                hoop = washi_hoops(i/around, v, ribs)
                rib = 1.0 - .062 * (.5 - .5*math.cos(math.tau*hoop))
                rib *= 1.0 + .019*math.cos(2*angle+.45)*belly + .012*math.sin(angle+5*v)*belly
            dent = 1 - 0.045 * belly * max(0, math.cos(angle - phase)) ** 4
            r = radius * shoulder * rib * dent
            points.append((center[0] + r * math.cos(angle), center[1] + (2 * v - 1) * half_height,
                           center[2] + r * math.sin(angle)))
    grid(points, around, rows, mat, math.tau * radius, 2 * half_height, smooth=True, **surface)

# facade-local helpers: d = 往運河方向凸出的距離，l = 沿街方向
def fquad(s, zc, d, ya, yb, la, lb, mat, **k):
    x = s * (FX + SET[0] - d); za, zb = zc + la, zc + lb
    if s > 0: quad((x, ya, za), (x, ya, zb), (x, yb, zb), (x, yb, za), mat, **k)
    else: quad((x, ya, zb), (x, ya, za), (x, yb, za), (x, yb, zb), mat, **k)

def fwave(s, zc, d, ya, yb, la, lb, mat, amp, ph, n=6, **k):
    """掛著的布：上緣固定、下襬有幾道軟的褶，各幅長短略不同"""
    rows = []
    for v_, a_ in ((0.0, amp), (0.5, amp * 0.7), (1.0, amp * 0.15)):
        row = []
        for i in range(n + 1):
            u_ = i / n; l = la + (lb - la) * (u_ if s > 0 else 1 - u_)
            row.append((s * (FX + SET[0] - d - a_ * math.sin(u_ * 7.5 + ph) - a_ * 0.5 * math.sin(u_ * 17.0 + ph * 2.3)), ya + (yb - ya) * v_ + (0.012 * math.sin(u_ * 5.0 + ph) if v_ == 0.0 else 0.0), zc + l))
        rows += row
    grid(rows, n, 2, mat, lb - la, yb - ya, smooth=True, **k)
def fbox(s, zc, d0, d1, ya, yb, la, lb, mat, faces='ouab', **k):
    mp = {'o': '-x' if s > 0 else '+x', 'i': '+x' if s > 0 else '-x', 'u': '+y', 'd': '-y', 'a': '+z', 'b': '-z'}
    box((s * (FX + SET[0] - (d0 + d1) / 2), (ya + yb) / 2, zc + (la + lb) / 2), (abs(d1 - d0), yb - ya, lb - la), mat, faces=[mp[f] for f in faces], **k)

def roof(s, zc, w, d_e, y_e, Ls, pitch, thick, detail, tiles=True, rafters=True, dens=0.4):
    """斜屋面：自簷口 (d_e, y_e) 往內往上延伸 Ls；含瓦壟、封簷與椽子"""
    up = np.array([s * math.cos(pitch), math.sin(pitch), 0.0])     # 沿坡向上
    nrm = np.array([-s * math.sin(pitch), math.cos(pitch), 0.0])   # 屋面法線
    eave = np.array([s * (FX + SET[0] - d_e), y_e, zc])
    c = eave + up * Ls / 2
    mp = {'o': '-x' if s > 0 else '+x', 'u': '+y', 'd': '-y', 'a': '+z', 'b': '-z'}
    box(c, (Ls, thick, w), 'tile', faces=[mp['u']], rz=s * pitch, dens=dens)
    box(c, (Ls, thick, w), 'wood_h', faces=[mp[f] for f in 'oab'], rz=s * pitch, dens=dens)
    box(c, (Ls, thick, w), 'wood_under', faces=[mp['d']], rz=s * pitch, dens=dens)
    top = eave + nrm * thick / 2
    if tiles and detail:
        n = max(2, round(w / 0.26)); sp = w / n
        cap_rng = random.Random(f'{s}:{zc:.3f}:{y_e:.3f}')
        for i in range(n):
            l = -w / 2 + sp * (i + 0.5)
            a0 = top + np.array([0, 0, l]); a1 = a0 + up * Ls
            if zc > -12:   # 近景：一片片的筒瓦，下緣略大、各自微微高低
                nseg = max(2, round(Ls / 0.3))
                for q_ in range(nseg):
                    lift = nrm * RC.uniform(-0.004, 0.005)
                    cyl(a0 + up * (Ls * q_ / nseg) + lift, a0 + up * (Ls * (q_ + 1) / nseg - 0.006) + lift, 0.063, 'tile', n=4, r1=0.052, arc=math.pi, e2=nrm, dens=dens * 0.7)
            else:
                cyl(a0, a1, 0.058, 'tile', n=4, arc=math.pi, e2=nrm, dens=dens * 0.7)
            # 簷口瓦當
            radius = .057 * cap_rng.uniform(.95, 1.05)
            lip = a0 - up * cap_rng.uniform(.012, .028)
            edge = np.array([0., 0., -s * radius])
            rise = nrm * radius
            center = lip - nrm * .004
            ridge = a0 - up * .002
            for j in range(6):
                t0, t1 = math.pi * j / 6, math.pi * (j + 1) / 6
                v0 = edge * math.cos(t0) + rise * math.sin(t0)
                v1 = edge * math.cos(t1) + rise * math.sin(t1)
                quad(center + v0, center + v1, ridge + v1, ridge + v0, 'smoked_clay', dens=dens)
                inner0 = center + .88 * v0 + up * .003
                inner1 = center + .88 * v1 + up * .003
                quad(center + v1, center + v0, inner0, inner1, 'smoked_clay', dens=dens)
                quad(inner1, inner0, center + up * .005 + .10 * v0,
                     center + up * .005 + .10 * v1, 'smoked_clay', dens=dens)
    if rafters and detail:
        n = max(2, round(w / 0.42)); sp = w / n
        for i in range(n + 1):
            l = -w / 2 + sp * i
            rc = eave + up * 0.58 - nrm * (thick / 2 + 0.035) + np.array([0, 0, min(max(l, -w / 2 + 0.04), w / 2 - 0.04)])
            box(rc, (1.0, 0.08, 0.055), 'wood_h', faces=[mp[f] for f in 'doab'], rz=s * pitch, dens=0.5)
    return top, up, nrm

def _disc(nrm, s):
    # 瓦當以小方片近似（朝運河）
    r = 0.058; z = np.array([0, 0, 1.0])
    if s > 0: return [-z * r, z * r, z * r + nrm * r, -z * r + nrm * r]
    return [z * r, -z * r, -z * r + nrm * r, z * r + nrm * r]

def ashlar(s, za, zb):
    """石垣：四層亂石砌，每塊各自的寬高、凸出、傾斜與倒角；背後是深色的縫，縫裡偶爾長出蕨草"""
    def put(pts, mat, **k):
        if s < 0: pts = [(-p[0], p[1], p[2]) for p in (pts[0], pts[3], pts[2], pts[1])]
        quad(*pts, mat, **k)
    xb_ = CANAL + 0.026
    put([(xb_, -0.06, za), (xb_, -0.06, zb), (xb_, Y0, zb), (xb_, Y0, za)], 'stone_joint', dens=0.3)
    hs = [RX.uniform(0.16, 0.4) for _ in range(RX.choice([4, 4, 5]))]; k_ = (Y0 + 0.06) / sum(hs); hs = [h * k_ for h in hs]
    y = -0.06
    for ri, h in enumerate(hs):
        z = za
        while z < zb - 1e-3:
            w = (0.26 + 1.0 * RX.random() ** 1.7) * (1.2 if h > 0.3 else 1.0)
            if zb - (z + w) < 0.28: w = zb - z
            g = RX.uniform(0.002, 0.0055); b = RX.uniform(0.006, 0.016)
            xf = CANAL - RX.uniform(0.0, 0.007) - (RX.uniform(0.006, 0.014) if RX.random() < 0.08 else 0.0)
            tl = [RX.uniform(-0.005, 0.005) for _ in range(4)]   # 石面不是完全平的
            if RX.random() < 0.24: tl[RX.randrange(4)] += RX.uniform(0.012, 0.026)   # 崩掉的角
            xo = min(xf + max(max(tl), b) + 0.005, xb_ + 0.004)
            ya_, yb_, z0, z1 = y + g, y + h - g, z + g, z + w - g
            A, B, C, D = (xf + tl[0], ya_ + b, z0 + b), (xf + tl[1], ya_ + b, z1 - b), (xf + tl[2], yb_ - b, z1 - b), (xf + tl[3], yb_ - b, z0 + b)
            Ao, Bo, Co, Do = (xo, ya_, z0), (xo, ya_, z1), (xo, yb_, z1), (xo, yb_, z0)
            piece('stone_block', 0.2); CUR['tone'] = RX.uniform(0.78, 1.2)
            # 石面：鑿過的粗面，中間微微鼓起、凹凸不一（4×4 個頂點，平滑著色）
            bulge = RX.uniform(0.003, 0.012); fp = []; NG = 5
            for jj in range(NG + 1):
                for ii in range(NG + 1):
                    u_, v_ = (ii / NG if s > 0 else 1 - ii / NG), jj / NG; inner = 0 < ii < NG and 0 < jj < NG
                    edge_ = min(ii, NG - ii, jj, NG - jj) / (NG / 2)   # 0 在邊、1 在中央：邊角圓掉，中間鼓起、坑坑疤疤
                    xx = xf + (tl[0] * (1 - u_) * (1 - v_) + tl[1] * u_ * (1 - v_) + tl[2] * u_ * v_ + tl[3] * (1 - u_) * v_) - (bulge * min(edge_ * 1.6, 1.0) + RX.uniform(-0.004, 0.004) if inner else 0.0)
                    fp.append((xx, ya_ + b + (yb_ - ya_ - 2 * b) * v_, z0 + b + (z1 - z0 - 2 * b) * u_))
            if s < 0: fp = [(-q[0], q[1], q[2]) for q in fp]
            grid(fp, NG, NG, 'stone_block', z1 - z0 - 2 * b, yb_ - ya_ - 2 * b, smooth=True)
            CUR['edge'] = False
            put([Ao, Bo, B, A], 'stone_block', dens=0.5); put([D, C, Co, Do], 'stone_block', dens=0.5)
            put([Ao, A, D, Do], 'stone_block', dens=0.5); put([B, Bo, Co, C], 'stone_block', dens=0.5)
            piece_end()
            z += w
        y += h

WILLOW = []   # 柳條的掛點 [x, y, z, 長度]
HOUSES = []   # 每一戶 (岸, 中心 z, 面寬)：算圖時讓各戶的木料深淺不同
def willow(bx, bz, lean, hgt, seed, side):
    rw = random.Random(seed)
    # 主幹：一節一節彎、越往上越細，中段有瘤；到七成高分成幾枝，不是全部從頂端一個點放射
    n = 9; pts = []
    for i in range(n + 1):
        t = i / n; wob = t * (1 - t) * 4
        pts.append(np.array((bx + lean * t ** 1.7 + 0.1 * math.sin(t * 7.0 + seed) * wob, Y0 + hgt * 0.56 * t, bz + 0.3 * math.sin(t * 2.4) + 0.08 * math.cos(t * 5.3 + seed) * wob)))
    rad = [0.17 * (1 - 0.66 * (i / n) ** 0.75) for i in range(n + 1)]
    CUR['tone'] = 1.0001
    for i in range(n): cyl(pts[i], pts[i + 1], rad[i], 'bark', n=10, r1=rad[i + 1])
    ellipsoid(pts[3] + np.array((0.07 * side, 0.02, 0.04)), 0.09, 0.08, 'bark', nu=8, nv=5, dens=0.7)
    ellipsoid(pts[5] + np.array((-0.05 * side, 0.0, -0.05)), 0.065, 0.06, 'bark', nu=8, nv=5, dens=0.7)
    for dx, dz in ((0.16, 0.1), (-0.14, 0.12), (0.02, -0.18), (0.13, -0.1)):   # 根張
        cyl((bx + dx * 1.7, Y0 - 0.02, bz + dz * 1.7), (bx + dx * 0.3, Y0 + 0.42, bz + dz * 0.3), 0.045, 'bark', n=6, r1=0.08, dens=0.7)
    def hang(q, k):
        if side * q[0] > FX - 0.25 or rw.random() < 0.3: return     # 伸進屋子裡的不掛；留空隙，看得到後面的天
        tip = rw.uniform(1.3, 3.8) if abs(q[0]) < CANAL else rw.uniform(Y0 + 1.0, Y0 + 2.9)
        ln = (q[1] - tip) * k * rw.uniform(0.55, 1.0)
        if ln > 0.35: WILLOW.append([float(q[0]), float(q[1]), float(q[2]), float(ln)])
    def limb(p0, yaw, pitch, length, r0, nseg, depth):
        # 柳枝：先往上往外長，越到末端越往下垂；方向慢慢轉，沒有折角。每一枝有自己的疏密與長短（一叢一叢）
        pos = np.array(p0, float); seg = length / nseg; curv = rw.uniform(-0.12, 0.12); clump = rw.uniform(0.35, 1.0)
        for j in range(1, nseg + 1):
            t = j / nseg; pj = pitch - (pitch + 1.05) * t ** 1.4
            yaw += curv + rw.uniform(-0.07, 0.07)
            nxt = pos + np.array((math.cos(pj) * math.cos(yaw), math.sin(pj), math.cos(pj) * math.sin(yaw))) * seg
            cyl(pos, nxt, r0 * (1 - (j - 1) / nseg) ** 1.3 + 0.004, 'bark', n=5, r1=r0 * (1 - j / nseg) ** 1.3 + 0.004, dens=0.6)
            if t > 0.15:
                for _ in range(3 if depth == 0 else 2): hang(pos + (nxt - pos) * rw.random() + np.array((rw.uniform(-0.12, 0.12), 0, rw.uniform(-0.12, 0.12))), clump * (0.5 if t < 0.35 else 1.0))
            if depth < 2 and 0.2 < t < 0.9 and rw.random() < (0.55 if depth == 0 else 0.3):
                limb(nxt, yaw + rw.choice([-1, 1]) * rw.uniform(0.4, 1.0), pj * 0.5 + 0.1, length * rw.uniform(0.3, 0.55), r0 * (1 - t) * 0.7 + 0.003, 5, depth + 1)
            pos = nxt
    def yaw_():   # 朝水路與沿街的方向多、朝屋子的方向少
        while True:
            a_ = rw.uniform(0, 2 * math.pi)
            if math.cos(a_) * -side > -0.35 or rw.random() < 0.15: return a_
    for base, r_, k_ in ((pts[-1], 0.034, 3), (pts[-2], 0.034, 2), (pts[-3], 0.03, 2), (pts[-4], 0.027, 1)):
        for _ in range(k_): limb(base, yaw_(), rw.uniform(0.35, 1.15), rw.uniform(1.3, 3.2), r_ * rw.uniform(0.7, 1.1), 9, 0)
    piece_end()

# ------------------------------------------------------------------ houses
SIGN_WORDS = ['御宿', '旅籠', '茶房', '京料理', '酒処', '甘味', '舟宿', '川床', '和菓子', '骨董', '染物', '蕎麦', '湯豆腐', '寿司']
SIGN_I = []; LANTERN_CHARS = '宿酒茶舟祭灯'; SCROLL_WORDS = ['一期一会', '日々是好日']
VAR = ['b']   # 這棟房子的燈色：a 深琥珀、b 琥珀、c 奶油白
GLOW_MAT = {'a': 'paper_glow_a', 'b': 'paper_glow', 'c': 'paper_glow_c'}
def lit_panel(s, zc, d, ya, yb, la, lb, lit, kind='shoji', gain=1.0):
    if lit:
        fquad(s, zc, d, ya, yb, la, lb, GLOW_MAT[VAR[0]], emis=dict(kind=kind, seed=R.random(), gain=gain, var=VAR[0], wm=lb - la, hm=yb - ya))
        GLOWS.append([s * (FX + SET[0] - d - 0.3), (ya + yb) / 2, zc + (la + lb) / 2, max(lb - la, yb - ya) * 2.3, (0.3 + R.random() * 0.2) * gain])
    else:
        fquad(s, zc, d, ya, yb, la, lb, 'paper_dim')

def house(s, zc, w, detail):
    HOUSES.append((s, zc, w))
    H = R.uniform(4.6, 5.4); y0 = Y0; yb = y0 + 2.5 + RC.uniform(-0.18, 0.22) * 0.45   # 簷高各家不同
    SET[0] = RC.uniform(-0.1, 0.12) * 0.5; VAR[0] = RC.choice('abbbc'); pitch = 0.44 + RC.uniform(-0.04, 0.04)
    H = max(H, yb - y0 + 2.1)
    wood = R.choice(['wood_v', 'wood_v2']); upper = R.choice(['plaster', 'plaster', 'ochre', 'wood_v2'])
    near = zc > -14
    litG = R.random() < (0.82 if near else 0.6); litU = R.random() < (0.6 if near else 0.42)
    hw = w / 2
    # 牆面（每棟一個色差）
    CUR['tone'] = RC.uniform(0.9, 1.1); wall_tone = CUR['tone']
    # 牆面不再是一整片：一樓依開間、二樓依窗洞分片，門窗才真的凹在牆裡（見下）
    # 山牆：沿屋面坡度的五邊形，不再是凸出屋頂的方塊
    X = lambda d: s * (FX + SET[0] - d)
    y_e = y0 + H - 0.28; tp = math.tan(pitch); d_r = 0.8 - 3.9 * math.cos(pitch); y_r = y_e + 3.9 * math.sin(pitch) - 0.06
    for sd in (1, -1):
        z_ = zc + sd * hw
        bot = [(X(0), y0, z_), (X(d_r), y0, z_), (X(-4.8), y0, z_)]
        top = [(X(0), y_e + 0.8 * tp - 0.06, z_), (X(d_r), y_r, z_), (X(-4.8), y_r - (d_r + 4.8) * tp, z_)]
        if (sd > 0) != (s > 0): bot, top = bot[::-1], top[::-1]
        grid(bot + top, 2, 1, upper, 4.8, H, dens=0.3)
        if True:     # 山牆上的木構
            CUR['tone'] = 1.0
            fbox(s, zc, d_r - 0.07, d_r + 0.07, yb, y_r - 0.05, sd * hw - 0.02 if sd < 0 else sd * hw, sd * hw if sd < 0 else sd * hw + 0.02, 'wood_post', faces='a' if sd > 0 else 'b', dens=0.4)
            fbox(s, zc, -4.6, 0.0, y_e - 0.2, y_e - 0.06, sd * hw - 0.02 if sd < 0 else sd * hw, sd * hw if sd < 0 else sd * hw + 0.02, 'wood_h', faces='a' if sd > 0 else 'b', dens=0.4)
            CUR['tone'] = RC.uniform(0.9, 1.1)
        # 橋頭空出來的那一側山牆：補上木構分割與一扇窗，不留一整面空牆
        ze_ = zc + sd * hw
        if (sd < 0 and -30.5 < ze_ < -24.5) or (sd > 0 and -36.5 < ze_ < -30.0):
            def gq(d0, d1, ya_, yb_, mat, off=0.03, **k):
                z__ = zc + sd * (hw + off); lo, hi = sorted((X(d0), X(d1)))
                if sd > 0: quad((lo, ya_, z__), (hi, ya_, z__), (hi, yb_, z__), (lo, yb_, z__), mat, **k)
                else: quad((hi, ya_, z__), (lo, ya_, z__), (lo, yb_, z__), (hi, yb_, z__), mat, **k)
            CUR['tone'] = 1.0
            for dd in (-0.02, -1.15, -2.3, -3.45, -4.5): gq(dd - 0.07, dd + 0.07, y0, y_e - 0.2, 'wood_post', dens=0.5)
            for yy in (yb - 0.1, y0 + 1.25, y0 + 0.3): gq(-4.6, 0.0, yy - 0.07, yy + 0.07, 'wood_h', dens=0.5)
            gq(-4.6, 0.0, y0, y0 + 0.3, 'stone_base', off=0.025, dens=0.5)
            gq(-2.25, -1.2, yb + 0.55, yb + 1.3, GLOW_MAT[VAR[0]], off=0.035, emis=dict(kind='shoji', seed=RC.random(), gain=0.8, var=VAR[0], wm=1.05, hm=0.75))
            gq(-2.3, -1.15, yb + 0.5, yb + 0.55, 'wood_h', off=0.045, dens=0.5); gq(-2.3, -1.15, yb + 1.3, yb + 1.35, 'wood_h', off=0.045, dens=0.5)
            GLOWS.append([(X(-1.2) + X(-2.25)) / 2, yb + 0.9, zc + sd * (hw + 0.4), 2.0, 0.3])
            gq(-3.4, -2.5, y0 + 0.35, y0 + 1.2, wood, off=0.035, dens=0.5)
            CUR['tone'] = RC.uniform(0.9, 1.1)
    piece_end()
    fbox(s, zc, 0.0, 0.07, y0, y0 + 0.28, -hw, hw, 'stone_base', faces='ou')
    # 柱與梁
    nb = max(2, round(w / 1.3)); bw = w / nb
    for i in range(nb + 1):
        l = -hw + bw * i; l = min(max(l, -hw + 0.07), hw - 0.07)
        fbox(s, zc, 0.0, 0.06, y0 + 0.28, y0 + H - 0.1 if i in (0, nb) else yb, l - 0.065, l + 0.065, 'wood_post', faces='oab')
        CUR['tone'] = wall_tone; fquad(s, zc, 0.0, y0 + 0.28, yb - 0.2, max(l - 0.1, -hw), min(l + 0.1, hw), wood, dens=0.5); piece_end()   # 柱後的牆
    fbox(s, zc, 0.0, 0.09, yb - 0.2, yb, -hw, hw, 'wood_h', faces='oud')
    # 一樓開間
    door = R.randrange(nb)
    for i in range(nb):
        la, lb = -hw + bw * i + 0.09, -hw + bw * (i + 1) - 0.09
        if i == door:
            fquad(s, zc, -0.12, y0 + 0.28, yb - 0.2, la, lb, 'door')
            fbox(s, zc, -0.12, 0.0, y0 + 0.25, y0 + 0.28, la, lb, 'stone_base', faces='u', dens=0.5)   # 門檻
            fbox(s, zc, -0.12, 0, y0 + 0.28, yb - 0.2, la - 0.01, la, 'wood_post', faces='a', dens=0.5)
            fbox(s, zc, -0.12, 0, y0 + 0.28, yb - 0.2, lb, lb + 0.01, 'wood_post', faces='b', dens=0.5)
            if detail:  # 格子門
                nbar = 7
                for j in range(nbar):
                    l = la + (lb - la) * (j + 0.5) / nbar
                    fbox(s, zc, -0.1, -0.07, y0 + 0.3, yb - 0.25, l - 0.014, l + 0.014, 'wood_post', faces='oab', dens=0.3)
                lit_panel(s, zc, -0.115, y0 + 1.0, yb - 0.3, la + 0.05, lb - 0.05, litG, kind='shoji', gain=0.6)
            # 暖簾（三幅）
            cloth = R.choice(['noren_indigo', 'noren_peach', 'noren_mauve', 'noren_cream']); crest_seed = RX.random()
            g = (lb - la) / 3
            for j in range(3):
                nl = R.uniform(0.62, 0.7)
                fwave(s, zc, 0.07, yb - 0.2 - nl, yb - 0.22, la + g * j + 0.012, la + g * (j + 1) - 0.012, cloth, RX.uniform(0.008, 0.02), RX.random() * 6.28,
                      mark=dict(kind='crest', seed=crest_seed, gain=0.22 if cloth in ('noren_peach', 'noren_cream', 'noren_mauve') else 4.5, wm=g - 0.024, hm=nl - 0.02) if j == 1 else None)
            if R.random() < 0.55:  # 提燈
                cx, cy, cz = s * (FX + SET[0] - 0.3), yb - 0.62, zc + (la if R.random() < 0.5 else lb)
                ls_ = RC.uniform(0.85, 1.22)
                lv = RX.random(); sd_ = R.random()   # 每盞燈的亮度不同，偶爾有一盞沒點
                LK = dict(nu=24, nv=10, trunc=1.12, dens=1.7); u0_ = 0.65 if s > 0 else 0.85; ch_ = RX.choice(LANTERN_CHARS) if RX.random() < 0.6 else None
                if lv < 0.13: ellipsoid((cx, cy, cz), 0.13 * ls_, 0.19 * ls_, 'lantern_off', mark=dict(kind='ribs', seed=sd_), **LK)
                elif lv < 0.5: ellipsoid((cx, cy, cz), 0.13 * ls_, 0.19 * ls_, 'glow_lantern_lo', emis=dict(kind='chochin', seed=sd_, gain=RX.uniform(0.5, 0.68), u0=u0_, text=ch_), **LK)
                else: ellipsoid((cx, cy, cz), 0.13 * ls_, 0.19 * ls_, 'glow_lantern', emis=dict(kind='chochin', seed=sd_, gain=RX.uniform(0.82, 1.0), u0=u0_, text=ch_), **LK)
                for dy in (0.18 * ls_, -0.18 * ls_): cyl((cx, cy + dy - 0.014, cz), (cx, cy + dy + 0.014, cz), 0.062 * ls_, 'iron', n=14, dens=0.5)
                cyl((cx, cy + 0.18 * ls_, cz), (cx, yb - 0.2, cz), 0.008, 'wood_post', n=3, dens=0.5)
                if lv >= 0.13: GLOWS.append([cx, cy, cz, 1.3, 0.3 if lv < 0.5 else 0.5])
                cyl((cx, cy - 0.19 * ls_ - 0.07, cz), (cx, cy - 0.19 * ls_, cz), 0.004, 'iron', n=3, dens=0.4)   # 底下的穗子
                cyl((cx, cy - 0.19 * ls_ - 0.17, cz), (cx, cy - 0.19 * ls_ - 0.07, cz), 0.018, 'felt', n=6, r1=0.008, dens=0.6)
        else:
            ya, yt = y0 + 0.75, yb - 0.32
            deg = 0.16 if R.random() < 0.5 else 0.0   # 出格子
            CUR['tone'] = wall_tone
            fquad(s, zc, deg, y0 + 0.28, ya, la, lb, wood)
            fquad(s, zc, 0.0, yt + 0.06, yb - 0.2, la, lb, wood, dens=0.5)
            piece_end()
            if not deg:   # 平格子：窗洞兩側的見込
                fbox(s, zc, -0.05, 0, ya, yt, la - 0.01, la, 'wood_post', faces='a', dens=0.5)
                fbox(s, zc, -0.05, 0, ya, yt, lb, lb + 0.01, 'wood_post', faces='b', dens=0.5)
            if deg:
                fbox(s, zc, 0, deg, ya, yt + 0.06, la, lb, 'wood_h', faces='ud', dens=0.5)
                fbox(s, zc, 0, deg, y0 + 0.28, yt + 0.06, la - 0.01, la, 'wood_post', faces='b', dens=0.5)
                fbox(s, zc, 0, deg, y0 + 0.28, yt + 0.06, lb, lb + 0.01, 'wood_post', faces='a', dens=0.5)
            lit_panel(s, zc, deg - 0.05, ya, yt, la, lb, litG, kind='shoji' if detail else 'bars')
            fbox(s, zc, deg, deg + 0.05, ya - 0.06, ya, la - 0.03, lb + 0.03, 'wood_h', faces='oud', dens=0.6)
            fbox(s, zc, deg, deg + 0.05, yt, yt + 0.06, la - 0.03, lb + 0.03, 'wood_h', faces='oud', dens=0.6)
            if detail:  # 千本格子
                sp = R.choice([0.055, 0.07, 0.085]); nbar = int((lb - la) / sp)
                for j in range(nbar + 1):
                    l = la + (lb - la) * j / nbar
                    fbox(s, zc, deg, deg + 0.032, ya, yt, l - 0.011, l + 0.011, 'wood_post', faces='oab', dens=0.3)
                for yy in (ya + 0.42, yt - 0.42):
                    fbox(s, zc, deg - 0.02, deg, yy - 0.02, yy + 0.02, la, lb, 'wood_post', faces='o', dens=0.5)
                if R.random() < 0.45 and False:  # 犬矢來（停用：低面數的弧面近看像一片彎板；亂數仍照抽，配置不變）
                    pts = []
                    for j in range(6):
                        t = j / 5; dd = deg + 0.03 + 0.3 * (1 - math.cos(t * math.pi / 2)); yy = y0 + 0.6 - 0.58 * math.sin(t * math.pi / 2)
                        x = s * (FX + SET[0] - dd)
                        pts.append(((x, yy, zc + la), (x, yy, zc + lb)))
                    # 重新排列成 grid：u 沿街、v 自下而上
                    row0 = [(p[0], p[1]) for p in pts][::-1]
                    gp = []
                    for (a, b) in row0:
                        gp += ([a, b] if s > 0 else [b, a])
                    grid(gp, 1, 5, 'bamboo', lb - la, 0.85, dens=1.0, smooth=True, mark=dict(kind='strips', seed=0.0, gain=0.22, n=max(5, round((lb - la) / 0.075))))
    # 庇
    roof(s, zc, w + 0.06, 0.95, yb + 0.02, 1.12, 0.33 + RC.uniform(-0.03, 0.03), 0.06, detail)
    # 二樓窗
    yu0, yu1 = yb + 0.85, yb + 1.6
    kind = R.choice(['mushiko', 'koshi', 'koshi', 'rail'])
    ww = w * R.uniform(0.5, 0.72); la, lb = -ww / 2, ww / 2
    CUR['tone'] = wall_tone
    fquad(s, zc, 0, yb, yu0, -hw, hw, upper); fquad(s, zc, 0, yu1, y0 + H, -hw, hw, upper)
    fquad(s, zc, 0, yu0, yu1, -hw, la, upper); fquad(s, zc, 0, yu0, yu1, lb, hw, upper)
    piece_end()
    opened = detail and litU and kind != 'mushiko' and zc > -22 and RX.random() < 0.55
    if opened:   # 半開的障子：另一半看得到屋裡——天花板、後牆的掛軸、一盞吊燈
        mid = la + ww * RX.uniform(0.42, 0.58); lo_, hi_ = mid - 0.25, lb + 0.3; dp = 1.25
        lit_panel(s, zc, -0.1, yu0, yu1, la, mid, True, kind='shoji', gain=0.8)
        fbox(s, zc, -0.1, -0.07, yu0, yu1, mid - 0.02, mid + 0.02, 'wood_post', faces='oab', dens=0.5)
        fquad(s, zc, -dp, yu0 - 0.35, yu1 + 0.4, lo_, hi_, 'interior')
        fbox(s, zc, -dp, -0.1, yu1 + 0.38, yu1 + 0.4, lo_, hi_, 'wood_under', faces='d', dens=0.7)
        fbox(s, zc, -dp, -0.1, yu0 - 0.37, yu0 - 0.35, lo_, hi_, 'tatami', faces='u', dens=0.5)
        fbox(s, zc, -dp, -0.1, yu0 - 0.35, yu1 + 0.4, lo_ - 0.02, lo_, 'interior', faces='a', dens=0.6)
        fbox(s, zc, -dp, -0.1, yu0 - 0.35, yu1 + 0.4, hi_, hi_ + 0.02, 'interior', faces='b', dens=0.6)
        for q_ in range(3):   # 天花板的竿緣
            dq = -0.3 - 0.4 * q_
            fbox(s, zc, dq - 0.02, dq + 0.02, yu1 + 0.34, yu1 + 0.38, lo_, hi_, 'wood_post', faces='odi', dens=0.5)
        sl = mid + (lb - mid) * RX.uniform(0.35, 0.7)
        fquad(s, zc, -dp + 0.012, yu0 + 0.05, yu1 + 0.22, sl - 0.16, sl + 0.16, 'noren_cream', mark=dict(kind='sign', seed=RX.random(), n=3, gain=0.1, text=RX.choice(SCROLL_WORDS)))   # 掛軸
        lc = (s * (FX + SET[0] + 0.62), yu1 + 0.06, zc + mid + (lb - mid) * RX.uniform(0.3, 0.7))
        ellipsoid(lc, 0.12, 0.11, 'glow_room', nu=16, nv=8, emis=dict(kind='chochin_cream', seed=RX.random(), gain=0.95, plain=True))
        cyl((lc[0], lc[1] + 0.11, lc[2]), (lc[0], yu1 + 0.38, lc[2]), 0.006, 'iron', n=3, dens=0.4)
        GLOWS.append([s * (FX + SET[0] - 0.2), (yu0 + yu1) / 2, zc + (mid + lb) / 2, ww * 2.0, 0.34])
    else:
        lit_panel(s, zc, -0.1, yu0, yu1, la, lb, litU, kind='shoji' if detail else 'bars', gain=0.8)
    for sd in (la, lb):
        fbox(s, zc, -0.1, 0, yu0, yu1, sd - 0.005, sd + 0.005, upper, faces='a' if sd == la else 'b', dens=0.5)
    fbox(s, zc, -0.1, 0.03, yu0 - 0.05, yu0, la - 0.04, lb + 0.04, 'wood_h', faces='ou', dens=0.6)
    fbox(s, zc, -0.1, 0.03, yu1, yu1 + 0.05, la - 0.04, lb + 0.04, 'wood_h', faces='od', dens=0.6)
    if detail:
        if opened:
            for yy in (yu0 + 0.18, yu0 + 0.4):
                fbox(s, zc, 0.1, 0.14, yy, yy + 0.045, la - 0.1, lb + 0.1, 'wood_h', faces='ouda', dens=0.5)
            for sd in (la - 0.1, (la + lb) / 2, lb + 0.1):
                fbox(s, zc, 0.0, 0.14, yu0 - 0.05, yu0 + 0.45, sd - 0.02, sd + 0.02, 'wood_post', faces='oab', dens=0.5)
            if R.random() < 0.5: R.random(); R.random()   # 與未開窗的分支消耗同樣的亂數，街道配置不變
        elif kind == 'mushiko':
            n = int(ww / 0.17)
            for j in range(n + 1):
                l = la + ww * j / n
                fbox(s, zc, -0.06, 0.0, yu0, yu1, l - 0.04, l + 0.04, upper, faces='oab', dens=0.6)
        else:
            n = int(ww / 0.075)
            for j in range(n + 1):
                l = la + ww * j / n
                fbox(s, zc, -0.03, 0.0, yu0, yu1, l - 0.011, l + 0.011, 'wood_post', faces='oab', dens=0.3)
            if kind == 'rail':
                for yy in (yu0 + 0.18, yu0 + 0.4):
                    fbox(s, zc, 0.1, 0.14, yy, yy + 0.045, la - 0.1, lb + 0.1, 'wood_h', faces='ouda', dens=0.5)
                for sd in (la - 0.1, lb + 0.1):
                    fbox(s, zc, 0.0, 0.14, yu0 - 0.05, yu0 + 0.45, sd - 0.02, sd + 0.02, 'wood_post', faces='oab', dens=0.5)
            if R.random() < 0.5:  # 簾
                fquad(s, zc, 0.04, yu1 - R.uniform(0.3, 0.55), yu1 + 0.03, la + 0.03, la + ww * R.uniform(0.45, 1.0) - 0.03, 'sudare', dens=0.8)
    # 主屋頂
    top, up, nrm = roof(s, zc, w + 0.22, 0.8, y0 + H - 0.28, 3.9, pitch, 0.1, detail)
    ridge = top + up * 3.9
    box(ridge + np.array([0, 0.06, 0]), (0.34, 0.2, w + 0.22), 'tile', faces=('+x', '-x', '+y', '+z', '-z'), dens=0.4)
    if detail:  # 天溝與落水管
        g0 = top - nrm * 0.1 + np.array([-s * 0.04, -0.1, 0])
        cyl(g0 + np.array([0, 0, -hw]), g0 + np.array([0, 0, hw]), 0.05, 'copper', n=5, dens=0.5)
        lz = zc + (hw - 0.12) * R.choice([-1, 1]); px = s * (FX + SET[0] - 0.1)
        cyl((px, y0 + 0.05, lz), (px, g0[1], lz), 0.03, 'copper', n=5, dens=0.5)
    # 門前：床几或行燈
    r = R.random()
    if detail and r < 0.3:
        bz = zc + R.uniform(-0.3, 0.3) * w; bx = s * (FX + SET[0] - 0.55)
        box((bx, y0 + 0.4, bz), (0.42, 0.045, 1.25), 'felt', faces=('+y', '+x', '-x', '+z', '-z'))
        for dz in (-0.5, 0.5):
            for dx in (-0.15, 0.15):
                box((bx + dx, y0 + 0.19, bz + dz), (0.05, 0.38, 0.05), 'wood_post', faces=('+x', '-x', '+z', '-z'), dens=0.5)
    elif r < 0.55:
        lz = zc + R.uniform(-0.35, 0.35) * w; lx = s * (CANAL + 0.62)
        box((lx, y0 + 0.24, lz), (0.14, 0.48, 0.14), 'wood_post', faces=('+x', '-x', '+z', '-z'), dens=0.6)
        box((lx, y0 + 0.64, lz), (0.2, 0.32, 0.2), 'glow_lantern', faces=('+x', '-x', '+z', '-z'), emis=dict(kind='andon', seed=R.random(), gain=1.0))
        box((lx, y0 + 0.82, lz), (0.26, 0.04, 0.26), 'wood_post', faces=('+x', '-x', '+z', '-z', '+y'), dens=0.6)
        GLOWS.append([lx, y0 + 0.64, lz, 1.5, 0.42])
    if detail and RX.random() < 0.4:   # 門邊的防火水桶：紅色的桶、提把
        lz = zc + RX.uniform(-0.4, 0.4) * w; bx_ = s * (FX + SET[0] - 0.2)
        cyl((bx_, y0 + 0.0, lz), (bx_, y0 + 0.22, lz), 0.1, 'felt', n=12, r1=0.125)
        cyl((bx_, y0 + 0.22, lz), (bx_, y0 + 0.2, lz), 0.125, 'iron', n=12, r1=0.1, dens=0.5)
        prev = None
        for i in range(7):
            a_ = math.pi * i / 6; q = (bx_, y0 + 0.22 + 0.11 * math.sin(a_), lz + 0.12 * math.cos(a_))
            if prev is not None: cyl(prev, q, 0.006, 'iron', n=4, dens=0.4)
            prev = q
    # 兩端的側牆（各家退縮不同時補上轉角）
    for sd in (1, -1):
        fbox(s, zc, -0.45, 0.0, y0, yb, sd * hw - 0.02 if sd < 0 else sd * hw, sd * hw if sd < 0 else sd * hw + 0.02, wood, faces='a' if sd > 0 else 'b', dens=0.5)
    if detail:
        X = lambda d: s * (FX + SET[0] - d)
        if RC.random() < 0.4:   # 垂直於立面的掛看板
            lz = zc + RC.uniform(-0.3, 0.3) * w; yy = yb - 0.75
            bar((X(0.0), yy + 0.36, lz), (X(0.5), yy + 0.36, lz), 0.035, 0.035, 'wood_post', caps='1', dens=0.5)
            piece('signboard')
            box((X(0.3), yy, lz), (0.3, 0.62, 0.03), 'signboard', faces=('+x', '-x', '+y', '-y'))
            xa_, xb_ = X(0.3) - 0.15, X(0.3) + 0.15; mk = dict(kind='sign', seed=RX.random(), n=RX.choice([2, 2, 3]), gain=0.1, text=SIGN_WORDS[(SIGN_I.append(0) or len(SIGN_I)) % len(SIGN_WORDS)])
            quad((xa_, yy - 0.31, lz + 0.015), (xb_, yy - 0.31, lz + 0.015), (xb_, yy + 0.31, lz + 0.015), (xa_, yy + 0.31, lz + 0.015), 'signboard', mark=mk)
            quad((xb_, yy - 0.31, lz - 0.015), (xa_, yy - 0.31, lz - 0.015), (xa_, yy + 0.31, lz - 0.015), (xb_, yy + 0.31, lz - 0.015), 'signboard', mark=dict(mk, seed=RX.random()))
            piece_end()
            box((X(0.3), yy + 0.325, lz), (0.34, 0.03, 0.05), 'wood_post', dens=0.5)
        r2 = RC.random()
        if r2 < 0.42:   # 門邊的盆栽
            for _ in range(RC.choice([1, 2, 2])):
                lz = zc + RC.uniform(-0.42, 0.42) * w; dd = RC.uniform(0.16, 0.3); rp = RC.uniform(0.09, 0.14)
                cyl((X(dd), y0, lz), (X(dd), y0 + rp * 1.7, lz), rp * 0.8, 'pot', n=8, r1=rp)
                for _k in range(3):
                    cc_ = (X(dd) + RC.uniform(-0.06, 0.06), y0 + rp * 1.7 + RC.uniform(0.08, 0.28), lz + RC.uniform(-0.08, 0.08)); rr0 = RC.uniform(0.1, 0.17); RC.uniform(0.1, 0.2)
                    for _q in range(5):
                        ellipsoid((cc_[0] + RX.uniform(-0.09, 0.09), cc_[1] + RX.uniform(-0.07, 0.1), cc_[2] + RX.uniform(-0.09, 0.09)), rr0 * RX.uniform(0.4, 0.7), rr0 * RX.uniform(0.35, 0.6), 'plant', nu=9, nv=5, dens=0.7)
        elif r2 < 0.56:  # 菰樽
            lz = zc + RC.uniform(-0.35, 0.35) * w
            cyl((X(0.36), y0, lz), (X(0.36), y0 + 0.5, lz), 0.25, 'straw', n=12, r1=0.26)
            ellipsoid((X(0.36), y0 + 0.5, lz), 0.26, 0.03, 'straw', nu=12, nv=3, dens=0.6)
            for yy in (0.1, 0.38): cyl((X(0.36), y0 + yy, lz), (X(0.36), y0 + yy + 0.03, lz), 0.268, 'rope', n=12, dens=0.6)
    SET[0] = 0.0; VAR[0] = 'b'

# ------------------------------------------------------------------ street
def street():
    for s in (-1, 1):
        z = 9.0
        while z > -70:  # 護岸與步道，分段
            z1 = z - 6.0; zm = (z + z1) / 2
            ATL[0] = 0 if z1 > -9.5 else 1
            ZONE[0] = 1.0 if z1 > -22 else 0.75 if z1 > -36 else 0.3
            spans = [(z1, z)]
            if s > 0 and z1 < NZ0 and z > NZ1: spans = [(z1, NZ0), (NZ1, z)]   # 右岸石階的凹口
            for (za, zb) in spans:
                x = s * CANAL; zm = (za + zb) / 2; ln = zb - za
                if za > -37: ashlar(s, za, zb)
                else:   # 橋後一直到霧裡都是同一種護岸（原本改成一片平的石牆，尺度和前面不一樣）；隨機外觀的抽樣順序不動
                    keep_ = RC.getstate(), RX.getstate(); n_ = len(P); ashlar(s, za, zb); P[n_:] = [q for q in P[n_:] if q['mat'] == 'stone_joint']; RC.setstate(keep_[0]); RX.setstate(keep_[1])
                cf = ('+y', '-y', '-x' if s > 0 else '+x', '+x' if s > 0 else '-x', '+z', '-z')
                if za > -37:   # 壓頂石一塊一塊鋪，留縫、微微不齊，往水面出挑 3 cm
                    zq = za
                    while zq < zb - 0.01:
                        lq = RC.uniform(0.9, 1.5)
                        if zb - (zq + lq) < 0.6: lq = zb - zq
                        worn_coping((s * (CANAL + 0.195 + RC.uniform(-0.004, 0.004) * 5.5), Y0 + 0.05 + RC.uniform(-0.004, 0.004) * 4.5, zq + lq / 2), (0.45, 0.12, lq - 0.008 - 0.012 * (int(zq * 7) % 3 == 0)), 'stone_cope', faces=cf, rz=RX.uniform(-0.014, 0.014) * 2.4, ry=RX.uniform(-0.006, 0.006) * 2.5)
                        zq += lq
                else:
                    box((s * (CANAL + 0.195), Y0 + 0.05, zm), (0.45, 0.12, ln), 'stone_cope', faces=cf)
                pw_ = FX + 0.16 - CANAL - 0.38
                box((s * (CANAL + 0.38 + pw_ / 2), Y0 - 0.02, zm), (pw_, 0.04, ln), 'stone_pave', faces=('+y',))
            if len(spans) == 2:
                box(((NX + FX + 0.16) / 2, Y0 - 0.02, (NZ0 + NZ1) / 2), (FX + 0.16 - NX, 0.04, NZ1 - NZ0), 'stone_pave', faces=('+y',))
            z = z1
        ZONE[0] = 1.0
        z = 9.0
        while z > -70:
            w = R.uniform(3.4, 5.2); zc = z - w / 2; z -= w
            if -33.0 < zc < -27.0: continue
            detail = zc > -35
            ATL[0] = 0 if zc > -9 else 1
            ZONE[0] = 1.0 if zc > -22 else 0.72 if detail else 0.3
            house(s, zc, w, detail)
        ZONE[0] = 1.0; ATL[0] = 0
        # 石柱 + 兩道木欄（高度到腰，石階處留缺口）
        haspost = lambda zz: not (s > 0 and 0.2 < zz < 3.2)
        yb_ = Y0 + 0.11
        posts = []; zz = 8.2
        while zz > -26:
            if haspost(zz): posts.append((zz, RC.uniform(-0.03, 0.035)))
            zz -= 2.0 + RC.uniform(-0.3, 0.3) * 1.5
        for i_, (zz, dh) in enumerate(posts):
            ATL[0] = 0 if zz > -9 else 1
            xq = s * (CANAL + 0.2)
            piece('stone_cope')
            rz_ = RX.uniform(-0.022, 0.022); ry_ = RX.uniform(-0.12, 0.12)   # 年久微微歪斜
            box((xq, yb_ + (0.78 + dh) / 2, zz), (0.105, 0.78 + dh, 0.105), 'stone_cope', faces=('+x', '-x', '+z', '-z'), dens=0.8, rz=rz_, ry=ry_)
            cap_ = RX.random()
            if cap_ < 0.45:
                box((xq, yb_ + 0.8 + dh, zz), (0.14, 0.04, 0.14), 'stone_cope', faces=('+x', '-x', '+z', '-z', '+y', '-y'), dens=0.8, rz=rz_, ry=ry_)
                box((xq, yb_ + 0.84 + dh, zz), (0.08, 0.035, 0.08), 'stone_cope', faces=('+x', '-x', '+z', '-z', '+y'), dens=0.8, rz=rz_, ry=ry_)
            elif cap_ < 0.75:   # 圓頭
                ellipsoid((xq, yb_ + 0.78 + dh, zz), 0.062, 0.06, 'stone_cope', nu=8, nv=5, dens=0.8)
            else:               # 平頂、缺了角
                box((xq + RX.uniform(-0.01, 0.01), yb_ + 0.79 + dh, zz), (0.115, 0.02, 0.115), 'stone_cope', faces=('+x', '-x', '+z', '-z', '+y'), dens=0.8, rz=rz_ * 3, ry=ry_)
            piece_end()
            if i_ + 1 < len(posts):
                z2, dh2 = posts[i_ + 1]
                if zz - z2 < 2.6 and RC.random() > 0.07:   # 跨度太大（石階缺口）或偶爾缺一段就不架
                    for hh in (0.36, 0.66):   # 橫木中段微微下垂、略彎
                        a_ = np.array((xq, yb_ + hh + dh * 0.5, zz - 0.05)); b_ = np.array((xq, yb_ + hh + dh2 * 0.5 + RC.uniform(-0.008, 0.008), z2 + 0.05))
                        m_ = (a_ + b_) / 2 + np.array((RX.uniform(-0.01, 0.01), -RX.uniform(0.006, 0.022), 0.0))
                        CUR['tone'] = RX.uniform(0.86, 1.14)
                        bar(a_, m_, 0.04, 0.06, 'wood_h', caps='', dens=0.6); bar(m_, b_, 0.04, 0.06, 'wood_h', caps='', dens=0.6)
                        piece_end()
        # 排水口與繫船鐵環
        zz = 6.5
        while zz > -26:
            ATL[0] = 0 if zz > -9 else 1
            if not (s > 0 and 0.2 < zz < 3.2):
                box((s * (CANAL - 0.06), 0.74, zz), (0.14, 0.08, 0.15), 'stone_block', faces=('-x' if s > 0 else '+x', '+y', '-y', '+z', '-z'), dens=0.8)
            zz -= 5.3
        for zr in ((-1.6, -5.2, -8.4) if s > 0 else (-3.0, -11.0)):
            ATL[0] = 0 if zr > -9 else 1
            # The two left-bank rings hang proud of the rough granite. The longer
            # anchor passes through the ring and seats in the stone behind it.
            left_bank = s < 0
            xr = s * (CANAL - (0.066 if left_bank else 0.025)); prev = None
            for i in range(11):
                a_ = 2 * math.pi * i / 10; p_ = (xr, 0.6 + 0.075 * math.cos(a_), zr + 0.075 * math.sin(a_))
                if prev is not None: cyl(prev, p_, 0.011, 'iron', n=4, dens=0.6)
                prev = p_
            anchor_x = s * (CANAL - (0.015 if left_bank else 0.02))
            anchor_depth = 0.104 if left_bank else 0.04
            box((anchor_x, 0.685, zr), (anchor_depth, 0.05, 0.05), 'iron', dens=0.6)
    ATL[0] = 0
    # 嵌進護岸的下水石階（雁木）：自近端往遠端走下去，七級
    n = 7; rise = (Y0 - 0.04) / n; tread = (NZ1 - NZ0) / n
    xo, xi = CANAL, NX
    quad((xi, -0.06, NZ1), (xi, -0.06, NZ0), (xi, Y0, NZ0), (xi, Y0, NZ1), 'stone_wall', mark=dict(kind='quay', toward=((CANAL + NX) / 2, (NZ0 + NZ1) / 2)))        # 凹口內壁（朝運河）
    quad((xo, -0.06, NZ0), (xi, -0.06, NZ0), (xi, Y0, NZ0), (xo, Y0, NZ0), 'stone_wall', mark=dict(kind='quay', toward=((CANAL + NX) / 2, (NZ0 + NZ1) / 2)))        # 遠端端壁（朝鏡頭）
    quad((xi, -0.06, NZ1), (xo, -0.06, NZ1), (xo, Y0, NZ1), (xi, Y0, NZ1), 'stone_wall', mark=dict(kind='quay', toward=((CANAL + NX) / 2, (NZ0 + NZ1) / 2)))        # 近端端壁（朝遠處）
    for i in range(n):
        y = Y0 - (i + 1) * rise; zb, za = NZ1 - i * tread, NZ1 - (i + 1) * tread
        quad((xo, y, zb), (xi, y, zb), (xi, y, za), (xo, y, za), 'stone_pave')                   # 踏面
        yl = y - rise if i < n - 1 else -0.06
        quad((xi, yl, za), (xo, yl, za), (xo, y, za), (xi, y, za), 'stone_cope')                 # 踢面（朝遠處）
        quad((xo, -0.06, za), (xo, -0.06, zb), (xo, y, zb), (xo, y, za), 'stone_wall')           # 臨水側面
        box(((xo + xi) / 2, y - 0.016, za - 0.012), (xi - xo, 0.032, 0.024), 'stone_cope', faces=('-z', '-y'), dens=0.7)
    # 石階口的行燈：照亮往下的階梯，凹口才不是一塊黑洞
    lx_, lz_ = NX + 0.22, NZ1 + 0.25
    box((lx_, Y0 + 0.22, lz_), (0.12, 0.44, 0.12), 'wood_post', faces=('+x', '-x', '+z', '-z'), dens=0.6)
    box((lx_, Y0 + 0.6, lz_), (0.2, 0.3, 0.2), 'glow_lantern_lo', faces=('+x', '-x', '+z', '-z'), emis=dict(kind='andon', seed=0.41, gain=0.9))
    box((lx_, Y0 + 0.77, lz_), (0.26, 0.04, 0.26), 'wood_post', faces=('+x', '-x', '+z', '-z', '+y'), dens=0.6)
    GLOWS.append([lx_, Y0 + 0.6, lz_, 1.5, 0.4])
    # 繫船樁（鐵箍、繩圈）與纜繩
    px_, pz_ = 2.36, -0.95
    mooring_post((px_, -0.1, pz_), (px_ + 0.03, 1.32, pz_), 0.047, 0.042)
    ellipsoid((px_ + 0.03, 1.32, pz_), 0.042, 0.025, 'wood_post', nu=10, nv=3)
    for yy in (1.22, 0.42): cyl((px_ + 0.025, yy, pz_), (px_ + 0.026, yy + 0.035, pz_), 0.063, 'copper', n=10, dens=0.6)
    for yy in (1.02, 1.055, 1.09): cyl((px_ + 0.02, yy, pz_), (px_ + 0.021, yy + 0.03, pz_), 0.058, 'rope', n=10, dens=0.6)
    a = np.array([px_ - 0.045, 1.07, pz_]); b = np.array(STERN_TIE)
    prev = None
    for i in range(13):
        t = i / 12; p = a * (1 - t) + b * t; p[1] -= 0.3 * math.sin(math.pi * t)
        if prev is not None: cyl(prev, p, 0.019, 'rope_pale', n=6, dens=0.8)
        prev = p
    # 艏纜：船頭繫到右岸的鐵環
    a = np.array(BOW_TIE); b = np.array([CANAL - 0.03, 0.56, -5.2]); prev = None
    for i in range(11):
        t = i / 10; p = a * (1 - t) + b * t; p[1] -= 0.16 * math.sin(math.pi * t)
        if prev is not None: cyl(prev, p, 0.019, 'rope_pale', n=6, dens=0.8)
        prev = p
    # 電線桿與電線：京都的巷子少不了。木桿、橫擔、礙子、變壓器，線在桿與桿之間垂下來
    def wire(a, b, sag, r=0.009, n=10):
        a = np.array(a, float); b = np.array(b, float); prev = None
        for i in range(n + 1):
            t = i / n; q = a * (1 - t) + b * t; q[1] -= sag * 4 * t * (1 - t)
            if prev is not None:
                ATL[0] = 0 if (prev[2] + q[2]) / 2 > -9.5 else 1
                cyl(prev, q, r, 'iron', n=3, dens=0.35)
            prev = q
    for s_, zs in ((-1, (5.6, -7.8, -21.5, -38.0)), (1, (8.2, -12.6, -26.4, -44.0))):
        tops = []
        for zp in zs:
            ATL[0] = 0 if zp > -9.5 else 1
            xp = s_ * (FX - 0.2); lean_ = RX.uniform(-0.03, 0.03); hp = RX.uniform(6.6, 7.2); top = np.array((xp + lean_ * hp * 0.3, Y0 + hp, zp + lean_ * hp))
            CUR['tone'] = RX.uniform(0.8, 1.1)
            cyl((xp, Y0 - 0.02, zp), top, 0.115, 'wood_post', n=10, r1=0.08)
            for hy, wl in ((0.35, 1.3), (0.95, 1.0)):   # 橫擔與礙子
                c_ = top - np.array((0, hy, 0))
                bar(c_ + np.array((0, 0, -wl / 2)), c_ + np.array((0, 0, wl / 2)), 0.07, 0.07, 'wood_h', dens=0.5)
                for dz in (-wl / 2 + 0.08, 0.0, wl / 2 - 0.08): cyl(c_ + np.array((0, 0.035, dz)), c_ + np.array((0, 0.13, dz)), 0.022, 'paper_dim', n=6, dens=0.4)
            if RX.random() < 0.6:                         # 變壓器
                tc_ = top + np.array((-s_ * 0.22, -1.7, 0)); cyl(tc_, tc_ + np.array((0, 0.5, 0)), 0.17, 'iron', n=12); ellipsoid(tc_ + np.array((0, 0.5, 0)), 0.17, 0.04, 'iron', nu=12, nv=3, dens=0.5)
                bar(top + np.array((0, -1.45, 0)), tc_ + np.array((0, 0.25, 0)), 0.04, 0.04, 'iron', dens=0.4)
            piece_end(); tops.append(top)
            if zp > -30:                                  # 引進屋裡的線
                wire(top - np.array((0, 1.0, 0)), (s_ * (FX + 0.02), Y0 + 4.3 + RX.uniform(-0.3, 0.3), zp + RX.choice([-1, 1]) * RX.uniform(1.5, 2.6)), 0.12, r=0.007, n=6)
        for a_, b_ in zip(tops[:-1], tops[1:]):
            for dz, hy in ((-0.57, 0.3), (0.0, 0.3), (0.57, 0.3), (-0.42, 0.9), (0.42, 0.9)):
                wire(a_ + np.array((0, -hy + 0.1, dz)), b_ + np.array((0, -hy + 0.1, dz)), RX.uniform(0.28, 0.5), n=14)
            wire(a_ - np.array((0, 1.75, 0)), b_ - np.array((0, 1.75, 0)), RX.uniform(0.4, 0.6), r=0.016, n=14)   # 較粗的通訊線
    ATL[0] = 0
    # 兩株垂柳：左岸近處（首幕的前景）、右岸橋頭
    willow(-3.12, 0.9, 1.25, 5.2, 11, -1)
    ATL[0] = 1
    willow(3.1, -23.6, -0.75, 4.6, 23, 1)
    ATL[0] = 0
    # 從最下一級石階搭到船艉的跳板
    ga = np.array([2.62, Y0 - 6 * (Y0 - 0.04) / 7 + 0.02, NZ0 + 1.5 * (NZ1 - NZ0) / 7]); gb = np.array(STERN_PLANK)
    bar(ga, gb, 0.3, 0.035, 'boat_deck')
    for t in (0.2, 0.5, 0.8):
        c_ = ga + (gb - ga) * t; d_ = (gb - ga) / np.linalg.norm(gb - ga); n_ = np.cross(d_, [0, 1, 0]); n_ /= np.linalg.norm(n_)
        bar(c_ - n_ * 0.15 + np.array([0, 0.028, 0]), c_ + n_ * 0.15 + np.array([0, 0.028, 0]), 0.03, 0.02, 'boat_rail', dens=0.6)
    ATL[0] = 1
    bridge()
    canal_end()
    ATL[0] = 0

def bridge():
    zf, zb, r = -29.0, -31.4, 2.3
    deck = lambda x: 2.2 + (1 - (x / 4.6) ** 2) * 0.75
    ZONE[0] = 1.0
    n = 24
    bot, top = [], []
    for i in range(n + 1):
        x = -4.6 + 9.2 * i / n
        bot.append((x, math.sqrt(max(r * r - x * x, 0)) if abs(x) < r else 0.0, zf)); top.append((x, deck(x), zf))
    grid(bot + top, n, 1, 'stone_front', 9.2, 2.0)                      # 砌石的拱肩
    # 凸出的拱石圈：一塊一塊，拱心石略大
    nv_ = 15; R1 = r + 0.36; zv = zf + 0.09; VR = random.Random(77)
    for i in range(nv_):
        t0, t1 = math.pi * i / nv_ + 0.011, math.pi * (i + 1) / nv_ - 0.011
        Ro = R1 + (0.08 if i == nv_ // 2 else 0.0) + VR.uniform(-0.03, 0.03); zv = zf + 0.09 + VR.uniform(-0.02, 0.025)   # 每一塊拱石凸出多少、切得多長都不一樣
        piece('stone_vous', 0.3); CUR['tone'] = VR.uniform(0.8, 1.25)
        quad((r * math.cos(t1), r * math.sin(t1), zv), (r * math.cos(t0), r * math.sin(t0), zv), (Ro * math.cos(t0), Ro * math.sin(t0), zv), (Ro * math.cos(t1), Ro * math.sin(t1), zv), 'stone_vous')
        quad((Ro * math.cos(t1), Ro * math.sin(t1), zv), (Ro * math.cos(t0), Ro * math.sin(t0), zv), (Ro * math.cos(t0), Ro * math.sin(t0), zf), (Ro * math.cos(t1), Ro * math.sin(t1), zf), 'stone_vous', dens=0.6)
        piece_end()
    zv = zf + 0.09
    # 拱腹（潮濕、較暗）
    pts = []
    for zz in (zb, zv):
        for i in range(n + 1):
            th = math.pi - math.pi * i / n
            pts.append((r * math.cos(th), r * math.sin(th), zz))
    grid(pts, n, 1, 'stone_soffit', math.pi * r, zv - zb, smooth=True)
    # 橋面、腰線、欄杆
    pts = []
    for zz in (zf, zb):
        for i in range(n + 1):
            x = -4.6 + 9.2 * i / n; pts.append((x, deck(x), zz))
    grid(pts, n, 1, 'stone_pave', 9.2, zf - zb, smooth=True)
    for i in range(n):
        x0, x1 = -4.6 + 9.2 * i / n, -4.6 + 9.2 * (i + 1) / n
        bar((x0, deck(x0) - 0.03, zf + 0.03), (x1, deck(x1) - 0.03, zf + 0.03), 0.1, 0.11, 'stone_cope', caps='', dens=0.7)
    for zz in (zf - 0.12, zb + 0.12):
        for i in range(-3, 4):
            x = i * 1.35
            box((x, deck(x) + 0.4, zz), (0.13, 0.8, 0.13), 'wood_post', faces=('+x', '-x', '+z', '-z'))
            box((x, deck(x) + 0.83, zz), (0.16, 0.07, 0.16), 'copper', faces=('+x', '-x', '+z', '-z', '+y'), dens=0.7)
        for i in range(-3, 3):
            x0, x1 = i * 1.35, (i + 1) * 1.35; xm = (x0 + x1) / 2
            ang = math.atan2(deck(x1) - deck(x0), x1 - x0)
            for hh in (0.66, 0.34):
                box((xm, (deck(x0) + deck(x1)) / 2 + hh, zz), (1.36, 0.07, 0.07), 'wood_h', faces=('+y', '-y', '+z', '-z'), rz=ang)
    # 橋頭兩座石燈籠
    for sx in (-1, 1):
        x, z, y = sx * 3.28, zf + 1.1, Y0
        piece('stone_cope')
        box((x, y + 0.07, z), (0.36, 0.14, 0.36), 'stone_cope', faces=('+x', '-x', '+z', '-z', '+y'))
        cyl((x, y + 0.14, z), (x, y + 0.78, z), 0.075, 'stone_cope', n=8)
        box((x, y + 0.81, z), (0.32, 0.07, 0.32), 'stone_cope')
        box((x, y + 1.12, z), (0.46, 0.08, 0.46), 'stone_cope')
        box((x, y + 1.2, z), (0.28, 0.08, 0.28), 'stone_cope', faces=('+x', '-x', '+z', '-z', '+y'))
        piece_end()
        ellipsoid((x, y + 1.29, z), 0.06, 0.07, 'stone_cope', nu=8, nv=4, dens=0.7)
        box((x, y + 0.965, z), (0.22, 0.24, 0.22), 'glow_lantern', faces=('+x', '-x', '+z', '-z'), emis=dict(kind='andon', seed=RC.random(), gain=0.9))
        for dx, dz in ((-1, -1), (1, -1), (-1, 1), (1, 1)): box((x + dx * 0.11, y + 0.965, z + dz * 0.11), (0.035, 0.24, 0.035), 'stone_cope', faces=('+x', '-x', '+z', '-z'), dens=0.6)
        GLOWS.append([x, y + 0.965, z, 1.4, 0.5])
    ZONE[0] = 1.0

def canal_end():
    # 運河盡頭：一道暗色的屋宇擋住視線，霧裡只剩幾扇窗
    ZONE[0] = 0.3; ze = -71.0
    CUR['tone'] = 0.9
    quad((-8, -0.05, ze), (8, -0.05, ze), (8, 7.2, ze), (-8, 7.2, ze), 'wood_v2')
    piece_end()
    for x, y, w_, h_ in ((-4.6, 1.9, 1.6, 1.2), (-0.8, 4.9, 2.0, 0.8), (3.9, 1.9, 1.3, 1.2), (5.6, 4.9, 1.2, 0.8)):
        quad((x - w_ / 2, y - h_ / 2, ze + 0.03), (x + w_ / 2, y - h_ / 2, ze + 0.03), (x + w_ / 2, y + h_ / 2, ze + 0.03), (x - w_ / 2, y + h_ / 2, ze + 0.03), 'paper_glow', emis=dict(kind='bars', seed=RC.random(), gain=0.8, var='b', wm=w_, hm=h_))
        GLOWS.append([x, y, ze + 0.4, w_ * 2.4, 0.4])
    ZONE[0] = 1.0

# ------------------------------------------------------------------ boat (獨立物件，原點在船位)
# 和船（屋形）：平底、硬稜線、兩列外板搭接、船梁貫穿外板、尖艏立板、平艉板
def sheer(t): return st(t)[3]
def bw(p):  # 船體座標 → 世界（含船身偏航）
    c, s = math.cos(BOAT_YAW), math.sin(BOAT_YAW)
    return np.array((BOAT_POS[0] + p[0] * c + p[2] * s, BOAT_POS[1] + p[1], BOAT_POS[2] - p[0] * s + p[2] * c))
STERN_TIE = bw((0.5, sheer(0.9) + 0.05, 0.9 * BL / 2))
STERN_PLANK = bw((0.12, sheer(0.92) - 0.02, 0.92 * BL / 2))
BOW_TIE = bw((0.0, sheer(-0.985) + 0.16, -0.985 * BL / 2))

KETTLE = []
def bw_inv_y(q, dy): return np.array((q[0], q[1] - dy, q[2]))
def coil(f, c, r_out, turns, layers, rad=0.012):
    """盤起來的纜繩：連續的螺旋，一層疊一層，最後一段拖出去"""
    for ly in range(layers):
        prev = None; n = int(16 * turns)
        for i in range(n + 1):
            a_ = 2 * math.pi * i / 16 + ly * 0.9; rr_ = r_out * (1 - 0.6 * i / n) * (1 - 0.14 * ly) + RX.uniform(-0.003, 0.003)
            p_ = f((c[0] + rr_ * math.cos(a_), c[1] + rad + ly * rad * 1.65, c[2] + rr_ * math.sin(a_)))
            if prev is not None: cyl(prev, p_, rad, 'rope', n=5, dens=0.6)
            prev = p_
def boat():
    OBJ[0] = 'boat'; ZONE[0] = 1.7
    N = 34; H2 = BL / 2
    ts = [-1 + 2 * i / N for i in range(N + 1)]
    S = [st(t) for t in ts]
    def strip(top, bot_, sd, mat, w=0.5, flip=False, **k):
        a, b = ([bw(p) for p in top], [bw(p) for p in bot_])
        rows = (a + b) if (sd > 0) != flip else (b + a)
        grid(rows, len(top) - 1, 1, mat, BL, w, smooth=True, **k)
    for sd in (-1, 1):
        ctr, chn, mid, mid2, shr = [], [], [], [], []
        ich, imd, ish, ict = [], [], [], []
        for t, (bot, wid, k, h) in zip(ts, S):
            z = t * H2; xm = bot + (wid - bot) * 0.55; ym = k + (h - k) * 0.5
            ctr.append((0, k - 0.015, z)); chn.append((sd * bot, k, z)); mid.append((sd * xm, ym, z))
            mid2.append((sd * (xm + 0.016), ym - 0.035, z)); shr.append((sd * wid, h, z))
            ti = 0.034
            ict.append((0, k + 0.02, z)); ich.append((sd * max(bot - ti, 0), k + 0.025, z)); imd.append((sd * max(xm - ti, 0), ym, z)); ish.append((sd * max(wid - ti - 0.012, 0), h, z))
        strip(chn, ctr, sd, 'boat_hull', 0.4)            # 船底
        strip(mid, chn, sd, 'boat_hull', 0.35)           # 下列外板
        strip(shr, mid2, sd, 'boat_hull', 0.35)          # 上列外板（搭接在下列外側）
        strip(mid, mid2, sd, 'boat_hull', 0.04, dens=0.6)  # 搭接的小階
        strip(ish, imd, sd, 'boat_in', 0.35, flip=True)
        strip(imd, ich, sd, 'boat_in', 0.35, flip=True)
        strip(ich, ict, sd, 'boat_in', 0.4, flip=True)
        # 船舷蓋板與護舷材
        cap_o = [(p[0] + sd * 0.022, p[1] + 0.012, p[2]) for p in shr]; cap_i = [(q[0] - sd * 0.02, q[1] + 0.012, q[2]) for q in ish]
        strip(cap_o, cap_i, sd, 'boat_cap', 0.08, flip=True)
        strip(cap_o, shr, sd, 'boat_cap', 0.03, dens=0.6)
        CUR['tone'] = 1.0001   # 整條護舷材同一個色調，不要一段一段
        for i in range(N):
            a = (shr[i][0] + sd * 0.018, shr[i][1] - 0.07, shr[i][2]); b = (shr[i + 1][0] + sd * 0.018, shr[i + 1][1] - 0.07, shr[i + 1][2])
            bar(bw(a), bw(b), 0.034, 0.05, 'boat_rail', caps='', dens=0.6)
        piece_end()
    # 艉板
    bot, wid, k, h = S[-1]; xm = bot + (wid - bot) * 0.55; ym = k + (h - k) * 0.5
    # 艉板的輪廓跟著上列外板搭接後的外緣走，不留缺口
    grid([bw(p) for p in [(-bot, k, H2), (bot, k, H2), (-xm - 0.016, ym - 0.035, H2), (xm + 0.016, ym - 0.035, H2), (-wid, h, H2), (wid, h, H2)]], 1, 2, 'boat_hull', wid * 2, h - k)
    grid([bw(p) for p in [(-bot, k - 0.015, H2), (bot, k - 0.015, H2), (-bot, k, H2), (bot, k, H2)]], 1, 1, 'boat_hull', bot * 2, 0.02, dens=0.6)
    bar(bw((-wid - 0.03, h - 0.02, H2 + 0.015)), bw((wid + 0.03, h - 0.02, H2 + 0.015)), 0.05, 0.07, 'boat_rail')
    # 艏立板（水押）
    b0, w0, k0, h0 = S[0]
    bar(bw((0, k0 + 0.01, -H2 + 0.03)), bw((0, h0 + 0.17, -H2 - 0.055)), 0.05, 0.085, 'boat_rail', up=(0, 0, 1))
    # 貫穿外板的船梁
    for t in (-0.56, 0.0, 0.58):
        b_, w_, k_, h_ = st(t)
        bar(bw((-w_ - 0.008, h_ - 0.085, t * H2)), bw((w_ + 0.008, h_ - 0.085, t * H2)), 0.1, 0.075, 'boat_rail')   # 梁頭與外板齊平：伸出去的方塊從船頭方向看是一階一階的缺口
    # 底板（一片片橫鋪，留縫）
    def inner_w(t, y):
        b_, w_, k_, h_ = st(t); xm_ = b_ + (w_ - b_) * 0.55; ym_ = k_ + (h_ - k_) * 0.5
        return b_ + (xm_ - b_) * min(max((y - k_) / max(ym_ - k_, 1e-3), 0), 1) - 0.045
    zf = -0.66 * H2
    fl_y = st(0.0)[2] + 0.13
    while zf < 0.74 * H2:
        z1 = zf + 0.29; tm = (zf + z1) / 2 / H2
        y = max(st(zf / H2)[2], st(z1 / H2)[2]) + 0.13; x = inner_w(tm, y)
        quad(bw((-x, y, z1)), bw((x, y, z1)), bw((x, y, zf)), bw((-x, y, zf)), 'boat_deck')
        quad(bw((-x, y - 0.03, z1)), bw((x, y - 0.03, z1)), bw((x, y, z1)), bw((-x, y, z1)), 'boat_deck', dens=0.5)
        zf = z1 + 0.012
    # 艏、艉甲板
    for ta, tb, n_ in ((-1.0, -0.7, 6), (0.8, 1.0, 4)):
        pa, pb = [], []
        for i in range(n_ + 1):
            t = ta + (tb - ta) * i / n_; b_, w_, k_, h_ = st(t); x = max(w_ - 0.05, 0.0)
            pa.append(bw((-x, h_ - 0.05, t * H2))); pb.append(bw((x, h_ - 0.05, t * H2)))
        und = [bw_inv_y(q, 0.014) for q in pa] + [bw_inv_y(q, 0.014) for q in pb]
        grid(und, n_, 1, 'boat_hull', (tb - ta) * H2, 0.9, smooth=True, dens=0.4)       # 板縫底下的暗面
        npl = max(3, round((tb - ta) * H2 / 0.115))
        for i in range(npl):   # 一片片橫鋪的甲板，各自的色差與磨亮的邊
            t0_ = ta + (tb - ta) * i / npl; t1_ = ta + (tb - ta) * (i + 1) / npl - 0.004
            xa_, xb_ = max(st(t0_)[1] - 0.05, 0.0), max(st(t1_)[1] - 0.05, 0.0); ha_, hb_ = st(t0_)[3] - 0.05, st(t1_)[3] - 0.05
            piece('boat_deck', 0.17)
            grid([bw((-xa_, ha_, t0_ * H2)), bw((-xb_, hb_, t1_ * H2)), bw((xa_, ha_, t0_ * H2)), bw((xb_, hb_, t1_ * H2))], 1, 1, 'boat_deck', (t1_ - t0_) * H2, xa_ + xb_ + 0.02, planar=True)
            piece_end()
        # Each bulkhead fits between the flared inner planks at both heights.
        te = tb if ta < 0 else ta
        bottom, beam, keel, rail = st(te)
        ze = te * H2
        chine = bottom + (beam - bottom) * 0.55
        mid_y = (keel + rail) * 0.5
        widths = (max(0, bottom - 0.034), max(0, chine - 0.034), max(0, beam - 0.046))
        heights = (keel + 0.025, mid_y, rail)
        low, high = keel + 0.1, rail - 0.05
        foot, head = np.interp((low, high), heights, widths)
        side = 1 if ta < 0 else -1
        quad(bw((-side * foot, low, ze)), bw((side * foot, low, ze)),
             bw((side * head, high, ze)), bw((-side * head, high, ze)), 'boat_in')
    def bbox(c, s_, mat, faces=ALL, **k):
        box(bw(c), s_, mat, faces=faces, ry=BOAT_YAW, **k)
    # 屋形
    zA, zM, zB = -0.36 * H2, 0.05 * H2, 0.46 * H2; ye, yr, xp = 1.4, 1.66, 0.5
    # 榻榻米
    ty = fl_y + 0.04; tw = inner_w(0.05, fl_y) - 0.02
    for za_, zb_ in ((zA + 0.05, zM - 0.01), (zM + 0.01, zB - 0.05)):
        bbox((0, ty - 0.02, (za_ + zb_) / 2), (tw * 2, 0.04, zb_ - za_), 'tatami', faces=('+y',))
        bbox((0, ty - 0.02, (za_ + zb_) / 2), (tw * 2, 0.04, zb_ - za_), 'tatami_heri', faces=('+z', '-z', '+x', '-x'), dens=0.5)
        for sd in (-1, 1): bbox((sd * (tw - 0.025), ty + 0.001, (za_ + zb_) / 2), (0.05, 0.002, zb_ - za_), 'tatami_heri', faces=('+y',), dens=0.6)
    for zz in (zA, zM, zB):
        t = zz / H2
        for sd in (-1, 1):
            bar(bw((sd * xp, sheer(t) - 0.02, zz)), bw((sd * xp, ye, zz)), 0.05, 0.05, 'boat_rail', caps='')
        bar(bw((-xp, ye, zz)), bw((xp, ye, zz)), 0.05, 0.06, 'boat_rail', caps='')
        bar(bw((0, ye, zz)), bw((0, yr, zz)), 0.04, 0.04, 'boat_rail', caps='')
    for sd in (-1, 1):
        bar(bw((sd * xp, ye, zA - 0.26)), bw((sd * xp, ye, zB + 0.26)), 0.06, 0.07, 'boat_rail')
        # 腰欄
        for (z0_, z1_) in ((zA, zM), (zM, zB)):
            t0, t1 = z0_ / H2, z1_ / H2
            bar(bw((sd * xp, sheer(t0) + 0.3, z0_)), bw((sd * xp, sheer(t1) + 0.3, z1_)), 0.035, 0.04, 'boat_rail', caps='')
    bar(bw((0, yr, zA - 0.32)), bw((0, yr, zB + 0.32)), 0.06, 0.06, 'boat_rail')
    xe = 0.74; zr0, zr1 = zA - 0.36, zB + 0.36
    prof = lambda u: (xe * u, yr + 0.045 - (yr - ye + 0.075) * u ** 1.25)   # 微微下垂的屋面
    for sd in (-1, 1):
        rows = []
        us = [i / 5 for i in range(6)]
        if sd < 0: us = us[::-1]
        for u in us:
            x, y = prof(u); rows += [bw((sd * x, y, zr0)), bw((sd * x, y, zr1))]
        grid([bw_inv_y(q, 0.006) for q in rows], 1, 5, 'boat_hull', zr1 - zr0, xe, smooth=True, dens=0.4)   # 板縫底下的暗面
        ncr = 8
        for c_ in range(ncr):   # 杉皮一排排疊上去：每片寬窄不一、下緣微翹、長短參差
            zq = zr0
            while zq < zr1 - 1e-3:
                wq = RX.uniform(0.1, 0.2)
                if zr1 - (zq + wq) < 0.07: wq = zr1 - zq
                ua, ub = c_ / ncr, min((c_ + 1) / ncr + 0.03 + RX.uniform(-0.012, 0.014), 1.03)
                (xa_, ya_), (xb_, yb2_) = prof(ua), prof(ub); lf = 0.007 + RX.uniform(0.0, 0.005)
                hi = [bw((sd * xa_, ya_ + 0.003, zq + 0.002)), bw((sd * xa_, ya_ + 0.003, zq + wq - 0.002))]
                lo = [bw((sd * xb_, yb2_ + lf, zq + 0.002)), bw((sd * xb_, yb2_ + lf, zq + wq - 0.002))]
                piece('boat_roof', 0.24)
                grid((hi + lo) if sd > 0 else (lo + hi), 1, 1, 'boat_roof', wq, xe / ncr * 1.3)
                e0, e1 = lo[0], lo[1]; dn = np.array((0, -lf - 0.002, 0))   # 下緣的厚度
                quad(e1 + dn, e0 + dn, e0, e1, 'boat_roof', dens=0.6) if sd > 0 else quad(e0 + dn, e1 + dn, e1, e0, 'boat_roof', dens=0.6)
                piece_end()
                zq += wq
        rows = []
        for u in us[::-1]:
            x, y = prof(u); rows += [bw((sd * x, y - 0.028, zr0)), bw((sd * x, y - 0.028, zr1))]
        grid(rows, 1, 5, 'boat_roof_under', zr1 - zr0, xe, smooth=True, dens=0.7)
        for zz, fl in ((zr0, sd > 0), (zr1, sd < 0)):   # 屋面兩端的厚度（封簷）
            a_ = [bw((sd * prof(u)[0], prof(u)[1], zz)) for u in (i / 5 for i in range(6))]; b_ = [bw((sd * prof(u)[0], prof(u)[1] - 0.085, zz)) for u in (i / 5 for i in range(6))]
            grid((b_ + a_) if fl else (a_ + b_), 5, 1, 'boat_rail', xe, 0.085, dens=0.7)
        x, y = prof(1.0)
        bar(bw((sd * x, y - 0.03, zr0)), bw((sd * x, y - 0.03, zr1)), 0.035, 0.08, 'boat_rail', dens=0.6)   # 簷口封板
        nb = 4
        for i in range(nb):   # 壓條
            zz = zr0 + 0.12 + (zr1 - zr0 - 0.24) * i / (nb - 1)
            CUR['tone'] = RC.uniform(0.9, 1.1)
            for j in range(5):
                (xa, ya), (xb, yb_) = prof(j / 5), prof((j + 1) / 5)
                bar(bw((sd * xa, ya + 0.024, zz)), bw((sd * xb, yb_ + 0.024, zz)), 0.028, 0.02, 'bamboo_pole', caps='1' if j == 4 else '', dens=0.6)
            piece_end()
    bar(bw((0, yr + 0.075, zr0 - 0.03)), bw((0, yr + 0.075, zr1 + 0.03)), 0.11, 0.04, 'boat_rail')
    for zz, fl in ((zA - 0.03, True), (zB + 0.03, False)):   # 山牆板：直拼的木板，從橫梁封到屋面底
        ng = 8; xs_ = [-xp + 2 * xp * i / ng for i in range(ng + 1)]
        lo_ = [bw((x_, ye + 0.03, zz)) for x_ in xs_]; hi_ = [bw((x_, prof(abs(x_) / xe)[1] - 0.03, zz)) for x_ in xs_]
        CUR['tone'] = 0.8
        grid((lo_ + hi_) if fl else (hi_ + lo_), ng, 1, 'boat_in', 2 * xp, yr - ye, dens=0.8)
        piece_end()
    # 捲起的簾（左舷）與放下一半的簾（右舷）
    CUR['tone'] = 0.42   # 捲起來的簾子在簷下的暗處，別亮得像一條燈管
    cyl(bw((-0.585, ye - 0.075, zA + 0.06)), bw((-0.585, ye - 0.075, zB - 0.06)), 0.036, 'sudare', n=8)
    cyl(bw((0.585, ye - 0.075, zA + 0.06)), bw((0.585, ye - 0.075, zB - 0.06)), 0.036, 'sudare', n=8)
    piece_end()
    # 提燈：簷下各三盞小燈，艏側一盞大燈
    lamps = []
    for sd in (-1, 1):
        for i, zz in enumerate((zA + 0.12, zM, zB - 0.12)):
            seed, gain = R.random(), RX.uniform(0.6, 1.0)
            radius, height, drop, ribs = (
                (0.075, 0.143, 0.33, 15), (0.088, 0.105, 0.24, 10),
                (0.084, 0.125, 0.30, 13))[i if sd < 0 else (i + 1) % 3]
            cream = i == 2 and sd < 0
            if cream:
                # A low boarding light on a bent iron arm, fastened to the stern gunwale.
                zz = 0.81 * H2
                c = bw((-0.95, 0.53, zz))
                gain *= 0.66
                post_x = -st(0.81)[1] + 0.026
                rail_y = sheer(0.81)
                tip = bw((-0.95, 0.53 + height + 0.093, zz))
                arm = [bw((post_x, rail_y - 0.035, zz)), bw((post_x, 0.53 + height + 0.118, zz)),
                       bw((post_x - 0.027, 0.53 + height + 0.155, zz)), bw((-0.924, 0.53 + height + 0.136, zz)), tip]
                saved_random, saved_detail = R.getstate(), RX.getstate()
                for start, end in zip(arm, arm[1:]):
                    cyl(start, end, 0.012, 'iron', n=8)
                for dy in (-0.03, 0.02):
                    cyl(bw((post_x, rail_y + dy, zz)), bw((post_x, rail_y + dy + 0.015, zz)), 0.021, 'copper', n=10)
                R.setstate(saved_random)
                RX.setstate(saved_detail)
            else:
                c = bw((sd * 0.655, ye - drop, zz))
                tip = bw((sd * 0.655, ye - 0.06, zz))
            unlit = i == 1 and sd > 0
            emission = dict(kind='chochin_cream' if cream else 'chochin', seed=seed, gain=gain,
                            ribs=ribs, u0=0.56, plain=not cream, text='舟' if cream else None)
            if unlit:
                ribbed_lantern(c, radius, height, ribs, seed * math.tau, mat='lantern_off',
                               dens=1.6, mark=dict(kind='ribs',seed=seed))
            else:
                ribbed_lantern(c, radius, height, ribs, seed * math.tau, mat='glow_boat',
                               dens=1.6, emis=emission)
            for dy in (-height, height):
                cyl((c[0], c[1]+dy-0.008, c[2]), (c[0], c[1]+dy+0.008, c[2]), radius*0.43, 'iron', n=18)
            cyl((c[0], c[1]+height+0.008, c[2]), tip, 0.004, 'iron', n=5)
            if not unlit:
                lamps.append((c, 0.55, 0.45 if sd < 0 else 0.25))
                if sd < 0: PORT_LAMPS.append([*(round(float(v), 5) for v in c), radius])
    # 船頭的燈：立在艏甲板的燈柱上，和簷下的小燈分開
    zs_ = -0.74 * H2; ys_ = sheer(-0.74) - 0.05
    bar(bw((0, ys_, zs_)), bw((0, 1.36, zs_)), 0.04, 0.04, 'boat_rail', caps='1')
    bar(bw((0, 1.33, zs_ + 0.03)), bw((0, 1.33, zs_ - 0.3)), 0.03, 0.03, 'boat_rail', caps='1')
    lp = bw((0, 1.33 - 0.25, zs_ - 0.25))
    ellipsoid(lp, 0.105, 0.155, 'glow_boat', nu=24, nv=12, trunc=1.12, dens=1.6, emis=dict(kind='chochin_cream', seed=0.3, gain=1.1, u0=0.73, text='霧'))
    for dy in (0.15, -0.15): cyl((lp[0], lp[1] + dy - 0.013, lp[2]), (lp[0], lp[1] + dy + 0.013, lp[2]), 0.05, 'iron', n=14, dens=0.6)
    cyl((lp[0], lp[1] + 0.16, lp[2]), bw((0, 1.33, zs_ - 0.25)), 0.006, 'iron', n=3, dens=0.4)
    lamps.append((lp, 1.5, 1.3))
    # 矮桌、茶具、座墊
    tz = (zM + zB) / 2 - 0.1
    BOATK.update(ty=ty, tz=tz, zA=zA, zM=zM, zB=zB)
    bbox((0, ty + 0.25, tz), (0.42, 0.028, 0.62), 'boat_rail', faces=('+y', '-y', '+x', '-x', '+z', '-z'))
    for dx in (-0.17, 0.17):
        for dz in (-0.26, 0.26): bar(bw((dx, ty, tz + dz)), bw((dx, ty + 0.24, tz + dz)), 0.035, 0.035, 'boat_rail', caps='')
    ellipsoid(bw((0.04, ty + 0.31, tz - 0.08)), 0.062, 0.05, 'iron', nu=10, nv=5)
    cyl(bw((0.04, ty + 0.35, tz - 0.08)), bw((0.04, ty + 0.375, tz - 0.08)), 0.02, 'iron', n=8, dens=0.6)
    for dx, dz in ((-0.09, 0.1), (0.1, 0.16)): cyl(bw((dx, ty + 0.264, tz + dz)), bw((dx, ty + 0.31, tz + dz)), 0.026, 'noren_cream', n=8, r1=0.03, dens=0.7)
    for (cx, cz, m) in ((-0.3, tz - 0.2, 'noren_peach'), (0.3, tz + 0.18, 'noren_mauve'), (-0.28, (zA + zM) / 2, 'noren_indigo'), (0.27, (zA + zM) / 2 + 0.25, 'noren_peach'),
                        (-0.29, zA + 0.32, 'noren_mauve'), (0.28, zA + 0.36, 'noren_indigo'), (-0.3, tz + 0.3, 'noren_cream')):
        box(bw((cx, ty + 0.035, cz)), (0.36, 0.07, 0.36), m, faces=('+y', '+x', '-x', '+z', '-z'), ry=BOAT_YAW + RC.uniform(-0.25, 0.25))
    # 火鉢：陶盆裡一點炭火
    hb = (0.02, ty, (zA + zM) / 2 - 0.08)
    cyl(bw(hb), bw((hb[0], hb[1] + 0.16, hb[2])), 0.13, 'pot', n=12, r1=0.16)
    cyl(bw((hb[0], hb[1] + 0.16, hb[2])), bw((hb[0], hb[1] + 0.125, hb[2])), 0.16, 'pot', n=12, r1=0.12, dens=0.6)
    box(bw((hb[0], hb[1] + 0.128, hb[2])), (0.2, 0.004, 0.2), 'glow_ember', faces=('+y',), ry=BOAT_YAW, emis=dict(kind='ember', seed=0.61, gain=1.0))
    lamps.append((bw((hb[0], hb[1] + 0.2, hb[2])), 0.7, 0.35))
    KETTLE.extend(float(v) for v in bw((0.04, ty + 0.4, tz - 0.08)))
    # 艉：櫓與櫓臍、水桶
    piv = (0.16, sheer(0.97) + 0.1, 0.97 * H2)
    bar(bw((0.16, sheer(0.97) - 0.03, 0.97 * H2)), bw(piv), 0.05, 0.05, 'boat_rail', caps='1')
    hnd = np.array((-0.2, sheer(0.7) + 0.62, 0.66 * H2)); tip = np.array((0.42, -0.07, H2 + 1.25)); pv = np.array(piv) + np.array((0, 0.03, 0))
    cyl(bw(hnd), bw(pv), 0.019, 'oar', n=8)
    bl0 = pv + (tip - pv) * 0.18
    cyl(bw(pv), bw(bl0), 0.019, 'oar', n=8)
    bar(bw(bl0), bw(tip), 0.09, 0.02, 'oar', up=(0.3, 1, 0))
    bar(bw(hnd + np.array((-0.11, 0.0, 0.0))), bw(hnd + np.array((0.11, 0.0, 0.0))), 0.03, 0.03, 'oar')   # 櫓腕
    bk = (-0.22, sheer(0.9) - 0.05, 0.88 * H2)
    cyl(bw(bk), bw((bk[0], bk[1] + 0.2, bk[2])), 0.105, 'boat_deck', n=12, r1=0.125)
    for dy in (0.04, 0.15): cyl(bw((bk[0], bk[1] + dy, bk[2])), bw((bk[0], bk[1] + dy + 0.014, bk[2])), 0.118 + dy * 0.1, 'copper', n=12, dens=0.6)
    # 竹篙（擱在船梁上）與艏甲板的繩圈
    pa_, pb_ = np.array((0.4, sheer(0.6) + 0.02, 0.62 * H2)), np.array((0.33, sheer(-0.62) + 0.03, -0.66 * H2))
    cyl(bw(pa_), bw(pb_), 0.019, 'bamboo_pole', n=8)
    for i in range(1, 12):   # 竹節
        c_ = pa_ + (pb_ - pa_) * (i / 12 + RC.uniform(-0.01, 0.01)); d_ = (pb_ - pa_) / np.linalg.norm(pb_ - pa_)
        cyl(bw(c_ - d_ * 0.006), bw(c_ + d_ * 0.006), 0.0225, 'bamboo_node', n=8, dens=0.6)
    # 簷下的短幔（品牌色）、艉甲板上的斗笠與摺好的布、榻榻米邊的草履
    kz = 0.93 * H2; ky = sheer(0.93) - 0.05
    cyl(bw((-0.12, ky + 0.01, kz)), bw((-0.12, ky + 0.12, kz)), 0.25, 'straw', n=14, r1=0.02)
    bbox((0.24, ky + 0.035, 0.86 * H2), (0.3, 0.07, 0.22), 'noren_cream', faces=('+y', '+x', '-x', '+z', '-z'))
    for dx in (-0.06, 0.06): bbox((0.38 + dx, ty + 0.012, zB - 0.02), (0.085, 0.022, 0.23), 'straw', faces=('+y', '+x', '-x', '+z', '-z'), dens=0.8)
    coil(bw, (0.0, sheer(-0.82) - 0.045, -0.82 * H2), 0.16, 3, 2, rad=0.012)
    # 繫船的木樁：立在船身外側的水裡，纜繩從船梁繞過來——從鏡頭這一側看得到船是綁著的
    pl = bw((-0.86, 0.0, 0.5 * H2)); OBJ[0] = 'street'; ZONE[0] = 1.3
    CUR['tone'] = 0.8
    mooring_post((pl[0], -0.3, pl[2]), (pl[0] + 0.04, 1.25, pl[2] + 0.03), 0.07, 0.058)
    ellipsoid((pl[0] + 0.04, 1.25, pl[2] + 0.03), 0.058, 0.03, 'wood_post', nu=10, nv=3)
    piece_end()
    # The same line takes three turns on the post, droops under its own weight,
    # and finishes with a turn on a small timber cleat at the gunwale.
    radius = 0.014
    line = []
    for i in range(123):
        u = i / 122
        angle = 0.9 + math.tau * 3.15 * (u - 1.0)
        h_wrap = 0.849 + 0.095 * u + 0.003 * math.sin(angle + 0.4)
        line.append(np.array((pl[0] + 0.031 + 0.075 * math.cos(angle), h_wrap,
                              pl[2] + 0.023 + 0.075 * math.sin(angle))))
    rail_x = -(st(0.58)[1] + 0.01)
    rail_z = 0.58 * H2
    rail_y = sheer(0.58) + 0.019
    # Keep the new hardware's finish local to this fixture.
    prior_finish_state = RC.getstate()
    CUR['tone'] = 0.79
    bar(bw((rail_x, rail_y - 0.035, rail_z)), bw((rail_x, rail_y + 0.025, rail_z)),
        0.044, 0.067, 'boat_rail', dens=0.8)
    bar(bw((rail_x, rail_y + 0.025, rail_z - 0.09)), bw((rail_x, rail_y + 0.03, rail_z + 0.09)),
        0.035, 0.034, 'boat_cap', dens=0.8)
    RC.setstate(prior_finish_state)
    piece_end()
    start = line[-1]
    end = bw((rail_x - 0.026, rail_y - 0.004, rail_z - 0.020))
    for i in range(1, 27):
        t = i / 26
        p = start * (1 - t) + end * t
        p[1] -= 0.135 * 4 * t * (1 - t)
        line.append(p)
    for i in range(1, 26):
        angle = math.pi + math.tau * i / 25
        line.append(bw((rail_x + 0.026 * math.cos(angle), rail_y - 0.004 + 0.009 * i / 25,
                        rail_z - 0.020 + 0.038 * math.sin(angle))))
    laid_mooring_line(line, radius)
    OBJ[0] = 'boat'
    OBJ[0] = 'street'; ZONE[0] = 1.0
    return lp, lamps

# ------------------------------------------------------------------ 鏡頭自己坐的那艘船的船頭（跟著鏡頭走的前景）
PROW_POS = (0.0, 0.0, 40.0); PROW_LAMP = []
def _prow_legacy():
    OBJ[0] = 'prow'; ZONE[0] = 2.0
    H2 = BL / 2; ta, tb = -1.0, -0.28; N = 16; VS = 0.78; z0_ = -tb * H2
    pw = lambda q: np.array((PROW_POS[0] + q[0], PROW_POS[1] + q[1] * VS, PROW_POS[2] + q[2] + z0_))
    ts = [ta + (tb - ta) * i / N for i in range(N + 1)]
    def strip(top, bot_, sd, mat, w=0.5, flip=False, **k):
        a, b = ([pw(q) for q in top], [pw(q) for q in bot_])
        grid((a + b) if (sd > 0) != flip else (b + a), len(top) - 1, 1, mat, (tb - ta) * H2, w, smooth=True, **k)
    for sd in (-1, 1):
        ctr, chn, mid, mid2, shr, ich, imd, ish, ict = [], [], [], [], [], [], [], [], []
        for t in ts:
            bot, wid, k, h = st(t); z = t * H2; xm = bot + (wid - bot) * 0.55; ym = k + (h - k) * 0.5; ti = 0.034
            ctr.append((0, k - 0.015, z)); chn.append((sd * bot, k, z)); mid.append((sd * xm, ym, z)); mid2.append((sd * (xm + 0.016), ym - 0.035, z)); shr.append((sd * wid, h, z))
            ict.append((0, k + 0.02, z)); ich.append((sd * max(bot - ti, 0), k + 0.025, z)); imd.append((sd * max(xm - ti, 0), ym, z)); ish.append((sd * max(wid - ti - 0.012, 0), h, z))
        strip(mid, chn, sd, 'boat_hull', 0.35); strip(shr, mid2, sd, 'boat_hull', 0.35)
        strip(ish, imd, sd, 'boat_in', 0.35, flip=True); strip(imd, ich, sd, 'boat_in', 0.35, flip=True); strip(ich, ict, sd, 'boat_in', 0.4, flip=True)
        cap_o = [(q[0] + sd * 0.022, q[1] + 0.012, q[2]) for q in shr]; cap_i = [(q[0] - sd * 0.02, q[1] + 0.012, q[2]) for q in ish]
        # Round the upper arrises enough to show a narrow change of reflected angle.
        crown_o=[(q[0]-sd*.009,q[1]+.007,q[2]) for q in cap_o]
        crown_i=[(q[0]+sd*.007,q[1]+.005,q[2]) for q in cap_i]
        shoulder=[(q[0],q[1]-.009,q[2]) for q in cap_o]
        strip(shoulder,crown_o,sd,'boat_cap',.014,flip=True)
        strip(crown_o,crown_i,sd,'boat_cap',.06,flip=True)
        strip(crown_i,cap_i,sd,'boat_cap',.012,flip=True)
        strip(shoulder,shr,sd,'boat_cap',.025,dens=.6)
    b0, w0, k0, h0 = st(-1.0)
    # Worn arrises and a sloping end-grain cut catch different parts of the sky.
    foot = pw((0, k0 - 0.1, -H2 + 0.07))
    head = pw((0, h0 + 0.24, -H2 - 0.1))
    axis = head - foot
    length = np.linalg.norm(axis)
    axis /= length
    across = np.array((1.0, 0.0, 0.0))
    fore = np.cross(across, axis)
    def section(center, width, depth, chamfer, slope=0):
        outline = [(width-chamfer,depth),(width,depth-chamfer),(width,-depth+chamfer),(width-chamfer,-depth),(-width+chamfer,-depth),(-width,-depth+chamfer),(-width,depth-chamfer),(-width+chamfer,depth)]
        return [center+across*x+fore*z+axis*(slope*z) for x,z in outline]
    root = section(foot, .036, .065, .008)
    shoulder = section(head-axis*.010, .034, .061, .009, .10)
    crown = section(head, .028, .055, .007, .10)
    piece('boat_rail')
    for low, high in ((root, shoulder), (shoulder, crown)):
        for i in range(8):
            j = (i+1)%8
            quad(low[i],low[j],high[j],high[i],'boat_rail')
    for i in range(0,8,2):
        quad(head,crown[i],crown[(i+1)%8],crown[(i+2)%8],'boat_rail')
    piece_end()
    pa, pb = [], []
    for i in range(7):   # 艏甲板底下的暗面
        t = -1.0 + 0.34 * i / 6; b_, w_, k_, h_ = st(t); x = max(w_ - 0.05, 0.0)
        pa.append(pw((-x, h_ - 0.066, t * H2))); pb.append(pw((x, h_ - 0.066, t * H2)))
    grid(pa + pb, 6, 1, 'boat_hull', 0.34 * H2, 0.9, smooth=True, dens=0.4)
    npl = 10
    for i in range(npl):   # 一片片的甲板：板縫、各自的色差、踩亮的邊
        t0_ = -1.0 + 0.34 * i / npl; t1_ = -1.0 + 0.34 * (i + 1) / npl - 0.0035
        xa_, xb_ = max(st(t0_)[1] - 0.05, 0.0), max(st(t1_)[1] - 0.05, 0.0); ha_, hb_ = st(t0_)[3] - 0.05, st(t1_)[3] - 0.05
        piece('boat_deck', 0.2)
        grid([pw((-xa_, ha_, t0_ * H2)), pw((-xb_, hb_, t1_ * H2)), pw((xa_, ha_, t0_ * H2)), pw((xb_, hb_, t1_ * H2))], 1, 1, 'boat_deck', (t1_ - t0_) * H2, xa_ + xb_ + 0.02, planar=True)
        piece_end()
    b_, w_, k_, h_ = st(-0.66); x = w_ - 0.05
    quad(pw((-x, k_ + 0.1, -0.66 * H2)), pw((x, k_ + 0.1, -0.66 * H2)), pw((x, h_ - 0.05, -0.66 * H2)), pw((-x, h_ - 0.05, -0.66 * H2)), 'boat_in')
    zf = -0.66 * H2
    while zf < tb * H2 - 0.05:   # 底板
        z1 = min(zf + 0.29, tb * H2); tm = (zf + z1) / 2 / H2; b_, w_, k_, h_ = st(tm); y = k_ + 0.13; x = b_ + (w_ - b_) * 0.3
        piece('boat_deck', 0.17)
        quad(pw((-x, y, z1)), pw((x, y, z1)), pw((x, y, zf)), pw((-x, y, zf)), 'boat_deck')
        piece_end()
        zf = z1 + 0.012
    t_ = -0.6; b_, w_, k_, h_ = st(t_)
    bar(pw((-w_ - 0.07, h_ - 0.085, t_ * H2)), pw((w_ + 0.07, h_ - 0.085, t_ * H2)), 0.1, 0.075, 'boat_rail')
    # 盤好的纜繩，繩頭繞在艏立板上
    cc = (0.07, sheer(-0.84) - 0.05, -0.84 * H2)
    coil(pw, cc, 0.15, 3, 2, rad=0.0115)
    a = np.array((cc[0] + 0.15, cc[1] + 0.012, cc[2])); b = np.array((0.02, h0 + 0.03, -H2 + 0.0)); prev = None
    for i in range(7):
        t = i / 6; q = a * (1 - t) + b * t; q[1] += 0.03 * math.sin(math.pi * t)
        if prev is not None: cyl(pw(prev), pw(q), 0.0115, 'rope', n=5, dens=0.6)
        prev = q
    # Three turns of one line follow the four faces of the post.
    rope_radius = .009
    first = pw((0, h0 + .012, -H2 - .05))
    base = foot + axis*np.dot(first-foot,axis)
    wrap = []
    half_w, half_d, corner = .035+rope_radius, .063+rope_radius, .017
    for turn in range(3):
        for side in range(4):
            sign_x = (1,-1,-1,1)[side]
            sign_z = (1,1,-1,-1)[side]
            for step in range(5):
                angle = (side + step/4)*math.pi/2
                x = sign_x*(half_w-corner) + corner*math.cos(angle)
                z = sign_z*(half_d-corner) + corner*math.sin(angle)
                height = (turn+(side+step/4)/4)*.021
                wrap.append(base + across*x + fore*z + axis*height)
    for a_, b_ in zip(wrap,wrap[1:]):
        cyl(a_,b_,rope_radius,'rope',n=8,dens=.7)
    # 擱在舷邊的槳：圓桿接一片扁平的槳葉
    o0, o1, o2 = np.array((0.32, sheer(-0.3) + 0.035, tb * H2)), np.array((0.27, sheer(-0.72) + 0.03, -0.72 * H2)), np.array((0.17, sheer(-0.95) + 0.06, -0.97 * H2))
    cyl(pw(o0), pw(o1), 0.02, 'oar', n=8)
    bar(pw(o1), pw(o2), 0.105, 0.018, 'oar', up=(0.15, 1, 0))
    # 船頭掛一盞小提燈：甲板、纜繩、槳都吃得到暖光，前景不再是一塊黑影
    heel = head - axis * .07
    # 竹臂往船頭前方伸出去、壓得比較低：燈離水面近，它在平靜水面的鏡像才會落在畫面裡（原本的位置鏡像掉在畫面下緣之外）
    # 桌機用兩種畫面的真實船舷遮罩配出來的位置：端點在舷外 0.80m、往前 1.16m，燈心離水 0.22m；根部加粗
    offsets = [(0., 0., 0.), (.15, .060, .19), (.33, .098, .44),
               (.51, .110, .70), (.68, .081, .97), (.80, .020, 1.16)]
    cane_out, cane_fwd = float(os.environ.get('CANE_OUT', 1)), float(os.environ.get('CANE_FWD', 1))   # 試算用：往舷外、往船頭方向伸多少（倍數）
    cane = [heel - across * span * cane_out + np.array((0., rise, -forward * cane_fwd))
            for span, rise, forward in offsets]
    for i, (start, end) in enumerate(zip(cane, cane[1:])):
        cyl(start, end, .020 - .0026 * i, 'bamboo_pole', n=9)
        segment = end - start
        cyl(start + .69 * segment, start + .74 * segment,
            .0215 - .0026 * i, 'bamboo_pole', n=9)
    lc = cane[-1].copy()
    # The hull origin sits 15 mm below the still water level in these views.
    lc[1] = PROW_POS[1] + float(os.environ.get('CANE_H', .235))
    cyl(cane[-1], lc + np.array((0., .115, 0.)), .003, 'rope', n=6)
    ribbed_lantern(tuple(lc), 0.068, 0.105, 9, 1.7, mat='glow_prow', dens=1.6, emis=dict(kind='chochin', seed=0.37, gain=0.95, ribs=9, u0=0.56, plain=True))
    for dy in (-0.105, 0.105): cyl((lc[0], lc[1] + dy - 0.006, lc[2]), (lc[0], lc[1] + dy + 0.006, lc[2]), 0.034, 'iron', n=14)
    PROW_LAMP[:] = [float(v) for v in lc]
    OBJ[0] = 'street'; ZONE[0] = 1.0

def prow():
    """鏡頭自己的船。舊的那一艘照樣跑一遍但不留下面片：後面街景的隨機外觀跟著它的抽樣順序，不能動。"""
    n0 = len(P); _prow_legacy(); del P[n0:]; PROW_LAMP.clear()
    keep = RC.getstate(), RX.getstate(); RC.seed(5051); RX.seed(5052)
    try: _prow_r5()
    finally:
        RC.setstate(keep[0]); RX.setstate(keep[1]); piece_end(); OBJ[0] = 'street'; ZONE[0] = 1.0

def _prow_r5():
    """平底河船的船頭：艏低而寬、艏板是平的；甲板一片片寬窄不一，盤繩是三股搓的，槳有圓握柄和帶稜的槳葉。"""
    OBJ[0] = 'prow'; ZONE[0] = 2.0
    H2 = BL / 2; ta, tb = -1.0, -0.28; N = 24; VS = 0.78; z0_ = -tb * H2
    pw = lambda q: np.array((PROW_POS[0] + q[0], PROW_POS[1] + q[1] * VS, PROW_POS[2] + q[2] + z0_))
    def ps(t):   # 艏舷只比舯部高十幾公分，艏端不收成尖的
        bot, wid, k, h = st(t); u = max(0.0, (-0.2 - t) / 0.8)
        return 0.10 + bot * 0.27 / 0.37, 0.15 + (wid - 0.03) * 0.80, -0.10 + 0.30 * u * u, 0.40 + 0.16 * u * u
    deck_y = lambda z: ps(z / H2)[3] - 0.05
    ts = [ta + (tb - ta) * i / N for i in range(N + 1)]
    def strip(top, bot_, sd, mat, w=0.5, flip=False, **k):
        a, b = ([pw(q) for q in top], [pw(q) for q in bot_])
        grid((a + b) if (sd > 0) != flip else (b + a), len(top) - 1, 1, mat, (tb - ta) * H2, w, smooth=True, **k)
    for sd in (-1, 1):
        # 舷邊用久了：高低不平，幾處磕出來的缺口
        wear = [RX.uniform(-0.0045, 0.0025) for _ in ts]
        for i in RX.sample(range(3, N - 2), 4): wear[i] -= RX.uniform(0.006, 0.013)
        keel, chn, mid, mid2, shr, ich, imd, ish, ict = [], [], [], [], [], [], [], [], []
        for t in ts:
            bot, wid, k, h = ps(t); z = t * H2; xm = bot + (wid - bot) * 0.55; ym = k + (h - k) * 0.5; ti = 0.034
            keel.append((0, k - 0.02, z)); chn.append((sd * bot, k, z)); mid.append((sd * xm, ym, z)); mid2.append((sd * (xm + 0.016), ym - 0.035, z)); shr.append((sd * wid, h, z))
            ict.append((0, k + 0.02, z)); ich.append((sd * max(bot - ti, 0), k + 0.025, z)); imd.append((sd * max(xm - ti, 0), ym, z)); ish.append((sd * max(wid - ti - 0.012, 0), h, z))
        strip(mid, chn, sd, 'boat_hull', 0.35); strip(shr, mid2, sd, 'boat_hull', 0.35); strip(chn, keel, sd, 'boat_hull', 0.4, dens=0.5)
        strip(ish, imd, sd, 'boat_in', 0.35, flip=True); strip(imd, ich, sd, 'boat_in', 0.35, flip=True); strip(ich, ict, sd, 'boat_in', 0.4, flip=True)
        cap_o = [(q[0] + sd * 0.022, q[1] + 0.012 + wear[i], q[2]) for i, q in enumerate(shr)]; cap_i = [(q[0] - sd * 0.02, q[1] + 0.012 + wear[i] * 0.7, q[2]) for i, q in enumerate(ish)]
        crown_o = [(q[0] - sd * .009, q[1] + .007, q[2]) for q in cap_o]
        crown_i = [(q[0] + sd * .007, q[1] + .005, q[2]) for q in cap_i]
        shoulder = [(q[0], q[1] - .009, q[2]) for q in cap_o]
        piece('boat_cap', 0.1)
        strip(shoulder, crown_o, sd, 'boat_cap', .014, flip=True)
        strip(crown_o, crown_i, sd, 'boat_cap', .06, flip=True)
        strip(crown_i, cap_i, sd, 'boat_cap', .012, flip=True)
        strip(shoulder, shr, sd, 'boat_cap', .025, dens=.6)
        piece_end()
    b0, w0, k0, h0 = ps(-1.0); zb = -H2
    # 艏板：一塊平的橫板把兩舷收起來，上面壓一根艏橫木
    piece('boat_rail', 0.08)
    quad(pw((-w0, h0, zb)), pw((w0, h0, zb)), pw((b0, k0, zb)), pw((-b0, k0, zb)), 'boat_hull')
    quad(pw((-w0 + .03, h0, zb + .035)), pw((w0 - .03, h0, zb + .035)), pw((b0 - .02, k0 + .02, zb + .035)), pw((-b0 + .02, k0 + .02, zb + .035)), 'boat_in')
    piece_end()
    bar(pw((-w0 - .035, h0 + .022, zb + .018)), pw((w0 + .035, h0 + .022, zb + .018)), 0.085, 0.045, 'boat_cap')
    # 艏立柱：短短一根，繫纜用
    foot = pw((0, k0 + 0.02, zb + 0.125)); head = pw((0, h0 + 0.21, zb + 0.10))
    axis = head - foot; axis /= np.linalg.norm(axis)
    across = np.array((1.0, 0.0, 0.0)); fore = np.cross(across, axis)
    def section(center, width, depth, chamfer, slope=0):
        outline = [(width - chamfer, depth), (width, depth - chamfer), (width, -depth + chamfer), (width - chamfer, -depth), (-width + chamfer, -depth), (-width, -depth + chamfer), (-width, depth - chamfer), (-width + chamfer, depth)]
        return [center + across * x + fore * z + axis * (slope * z) for x, z in outline]
    root = section(foot, .036, .05, .008); shoulder = section(head - axis * .012, .034, .047, .010, .10); crown = section(head, .027, .040, .009, .10)
    piece('boat_rail')
    for low, high in ((root, shoulder), (shoulder, crown)):
        for i in range(8):
            j = (i + 1) % 8
            quad(low[i], low[j], high[j], high[i], 'boat_rail')
    for i in range(0, 8, 2): quad(head, crown[i], crown[(i + 1) % 8], crown[(i + 2) % 8], 'boat_rail')
    piece_end()
    pa, pb = [], []
    for i in range(7):   # 艏甲板底下的暗面（板縫裡看到的就是它）
        t = -1.0 + 0.34 * i / 6; b_, w_, k_, h_ = ps(t); x = max(w_ - 0.05, 0.0)
        pa.append(pw((-x, h_ - 0.07, t * H2))); pb.append(pw((x, h_ - 0.07, t * H2)))
    grid(pa + pb, 6, 1, 'boat_hull', 0.34 * H2, 0.9, smooth=True, dens=0.4)
    # 艏甲板：每片寬窄不同，板縫有寬有窄，板端沒有對齊，各自略微翹起或下陷
    z = zb + 0.065; zend = -0.66 * H2
    while z < zend - 0.03:
        z1 = min(z + RX.uniform(0.082, 0.165), zend)
        if zend - z1 < 0.06: z1 = zend
        xa_, xb_ = ps(z / H2)[1] - 0.05, ps(z1 / H2)[1] - 0.05
        lift = RX.uniform(-0.003, 0.003); el, er = RX.uniform(-0.016, 0.004), RX.uniform(-0.016, 0.004); sk = RX.uniform(-0.004, 0.004); tilt = RX.uniform(-0.002, 0.002)
        piece('boat_deck', 0.3)
        grid([pw((-xa_ - el, deck_y(z) + lift + tilt, z + sk)), pw((-xb_ - el, deck_y(z1) + lift + tilt, z1 + sk)), pw((xa_ + er, deck_y(z) + lift - tilt, z - sk)), pw((xb_ + er, deck_y(z1) + lift - tilt, z1 - sk))], 1, 1, 'boat_deck', z1 - z, xa_ + xb_ + 0.02, planar=True)
        piece_end()
        z = z1 + RX.uniform(0.002, 0.008)
    b_, w_, k_, h_ = ps(-0.66); x = w_ - 0.05
    quad(pw((-x, k_ + 0.1, zend)), pw((x, k_ + 0.1, zend)), pw((x, h_ - 0.05, zend)), pw((-x, h_ - 0.05, zend)), 'boat_in')
    zf = zend
    while zf < tb * H2 - 0.05:   # 底板
        z1 = min(zf + RX.uniform(0.2, 0.36), tb * H2); tm = (zf + z1) / 2 / H2; b_, w_, k_, h_ = ps(tm); y = k_ + 0.13 + RX.uniform(-0.003, 0.003); x = b_ + (w_ - b_) * 0.3
        piece('boat_deck', 0.26)
        quad(pw((-x - RX.uniform(0, .012), y, z1)), pw((x + RX.uniform(0, .012), y, z1)), pw((x + RX.uniform(0, .012), y, zf)), pw((-x - RX.uniform(0, .012), y, zf)), 'boat_deck')
        piece_end()
        zf = z1 + RX.uniform(0.005, 0.014)
    t_ = -0.6; b_, w_, k_, h_ = ps(t_)
    bar(pw((-w_ - 0.07, h_ - 0.085, t_ * H2)), pw((w_ + 0.07, h_ - 0.085, t_ * H2)), 0.1, 0.075, 'boat_rail')
    # 纜繩：三股搓成的一條。先在甲板上盤幾圈（有一圈沒收緊），拖到艏立柱繞三圈，繩頭垂下來
    rr = 0.0105; cz = -0.855 * H2; cx = 0.10; line = []
    turns = 3.3; n = int(44 * turns)
    for i in range(n + 1):
        u = i / n; a_ = math.tau * i / 44 + 0.4
        r_ = 0.078 + 0.088 * u + 0.005 * math.sin(a_ * 2.3 + 1.0) + 0.016 * math.exp(-((u - 0.72) / 0.07) ** 2)
        zz = cz + r_ * math.sin(a_) * 0.97; p = pw((cx + r_ * math.cos(a_), deck_y(zz), zz)); p[1] += rr * 1.02 + 0.004
        line.append(p)
    start = line[-1]; rope_h = pw((0, deck_y(zb + 0.125), zb + 0.125))[1] + rr + 0.006
    hw, hd, corner = .036 + rr, .05 + rr, .017
    wrap = []
    for turn in range(3):
        for side in range(4):
            sx, sz = (1, -1, -1, 1)[side], (1, 1, -1, -1)[side]
            for step in range(5):
                ang = (side + step / 4) * math.pi / 2
                base = foot + axis * ((rope_h - foot[1]) / axis[1] + (turn + (side + step / 4) / 4) * rr * 2.05)
                wrap.append(base + across * (sx * (hw - corner) + corner * math.cos(ang)) + fore * (sz * (hd - corner) + corner * math.sin(ang)))
    for i in range(1, 15):   # 從繩盤拖到立柱：鬆鬆地躺在甲板上
        t = i / 15; p = start * (1 - t) + wrap[0] * t; p[0] += 0.035 * math.sin(math.pi * t); zz = p[2] - PROW_POS[2] - z0_
        p[1] = pw((0, deck_y(zz), zz))[1] + rr * 1.02 + 0.004 + (wrap[0][1] - rope_h + 0.0) * t ** 3
        line.append(p)
    line += wrap
    tail = wrap[-1]
    for i in range(1, 8): line.append(tail + across * (-0.012 * i / 7) + fore * (0.02 * i / 7) - np.array((0, 0.075 * (i / 7) ** 1.3, 0)))
    laid_mooring_line(line, rr)
    # 槳：圓的握柄，往下漸漸壓扁成槳葉，中間留一道稜
    oa = pw((0.36, ps(-0.47)[3] + 0.055, -0.47 * H2)); ob = pw((0.13, deck_y(-0.94 * H2), -0.94 * H2)); ob[1] += 0.022
    ax = ob - oa; L = np.linalg.norm(ax); ax /= L; e1 = np.cross((0, 1, 0), ax); e1 /= np.linalg.norm(e1); e2 = np.cross(ax, e1)
    rows = [(0.0, .0205, .0205), (0.12, .019, .019), (0.5, .0185, .0185), (0.60, .020, .019), (0.66, .030, .016), (0.73, .050, .012), (0.84, .060, .010), (0.94, .056, .008), (0.985, .040, .006), (1.0, .012, .003)]
    pts = []
    for s, a_, b_ in rows:
        for j in range(13):
            th = math.tau * j / 12; ridge = 1 + 0.55 * max(0, math.sin(th)) ** 6 * (1 if s > 0.62 else 0)
            pts.append(oa + ax * (s * L) + e1 * (a_ * math.cos(th)) + e2 * (b_ * math.sin(th) * ridge))
    piece('oar', 0.1); grid(pts, 12, len(rows) - 1, 'oar', 0.2, L, smooth=True, dens=0.8); piece_end()
    # 撐船的竹竿：斜靠在左舷裡側，竿頭擱在艏甲板上
    ba = pw((-0.44, ps(-0.30)[2] + 0.17, -0.30 * H2)); bb = pw((-0.17, deck_y(-0.90 * H2), -0.90 * H2)); bb[1] += 0.02
    prev = None; nb = 14
    for i in range(nb + 1):
        t = i / nb; q = ba * (1 - t) + bb * t; q[1] += 0.03 * math.sin(math.pi * t) + (0.16 * (1 - t) ** 2 if t < 0.5 else 0) * 0
        if prev is not None:
            r0 = 0.019 - 0.004 * (i - 1) / nb
            cyl(prev, q, r0, 'bamboo_pole', n=8, r1=0.019 - 0.004 * i / nb, dens=0.7)
            if i % 2 == 0: seg = q - prev; cyl(prev + seg * 0.02, prev + seg * 0.09, r0 + 0.0016, 'bamboo_pole', n=8, dens=0.6)   # 竹節
        prev = q
    # 提燈
    rig = os.environ.get('PROW_RIG', 'port')
    heel = head - axis * .05
    if rig == 'low':    # 長竹竿伸出艏外、壓低：燈貼近水面，倒影落在畫面裡
        offsets = [(0., 0., 0.), (.10, .10, .25), (.22, .17, .55), (.35, .19, .85), (.46, .16, 1.15), (.55, .08, 1.45)]; lamp_y = PROW_POS[1] + .215
    elif rig == 'port':   # 竹臂從立柱往左舷外挑出去：燈懸在左舷艏外側、比舷邊高一點，照得到舷邊、甲板和纜繩，燈本身落在畫面左下
        offsets = [(0., 0., 0.), (.06, .13, .0), (.16, .23, -.03), (.28, .28, -.07), (.37, .285, -.10), (.42, .27, -.12)]; lamp_y = PROW_POS[1] + .58
    else:               # 短竹臂往上、略往前：燈懸在艏甲板上方，照得到船板、纜繩和立柱
        offsets = [(0., 0., 0.), (.03, .12, .02), (.09, .23, .06), (.17, .30, .12), (.25, .325, .19), (.32, .31, .26)]; lamp_y = PROW_POS[1] + .63
    knots = np.array(offsets, float); kk = np.vstack([2 * knots[0] - knots[1], knots, 2 * knots[-1] - knots[-2]]); fine = []
    for i in range(len(knots) - 1):   # 竹臂是一條順的弧線，不是幾段折線
        p0_, p1_, p2_, p3_ = kk[i], kk[i + 1], kk[i + 2], kk[i + 3]
        for s in np.linspace(0, 1, 5)[:-1]:
            fine.append(0.5 * ((2 * p1_) + (-p0_ + p2_) * s + (2 * p0_ - 5 * p1_ + 4 * p2_ - p3_) * s * s + (-p0_ + 3 * p1_ - 3 * p2_ + p3_) * s ** 3))
    fine.append(knots[-1])
    cane = [heel - across * span + np.array((0., rise, -forward)) for span, rise, forward in fine]; nc = len(cane) - 1
    piece('bamboo_pole', 0.08)
    for i, (a_, b_) in enumerate(zip(cane, cane[1:])):
        cyl(a_, b_, .017 - .0095 * i / nc, 'bamboo_pole', n=9, r1=.017 - .0095 * (i + 1) / nc)
        if i in (3, 10, 15):
            seg = b_ - a_
            r = .017 - .0095*i/nc
            cyl(a_ + .24*seg, a_ + .67*seg, r * 1.20, 'bamboo_node', n=11, r1=r*1.06)
        if i in (6, 7, 8):   # a narrow split in the elbow repaired with a dark cord
            seg = b_ - a_
            r = .017 - .0095*i/nc
            for t in (.18, .64):
                cyl(a_ + (t-.13)*seg, a_ + (t+.13)*seg, r+.0023, 'rope', n=11)
    piece_end()
    # The lantern arm is seized to the square post. The running end returns
    # under the last turn, leaving a short downward tail on the camera side.
    cord_radius = 0.0048
    binding = []
    corner_radius = 0.013
    half_width, half_depth = 0.036 + cord_radius, 0.05 + cord_radius
    for step in range(185):
        u = step / 184
        angle = math.tau * (4.30 * u + .09)
        ca, sa = math.cos(angle), math.sin(angle)
        # Rounded rectangle, sampled radially: the four flat faces stay taut.
        dx, dz = abs(ca), abs(sa)
        tx = half_width / max(dx, 1e-8)
        tz = half_depth / max(dz, 1e-8)
        distance = min(tx, tz)
        if distance * dx > half_width - corner_radius and distance * dz > half_depth - corner_radius:
            cx, cz = half_width - corner_radius, half_depth - corner_radius
            dot = dx * cx + dz * cz
            distance = dot + math.sqrt(max(0.0, dot * dot - cx * cx - cz * cz + corner_radius * corner_radius))
        rise = -.046 + .044 * u + .004 * math.sin(angle + .35)
        binding.append(heel + across * (distance * ca) + fore * (distance * sa) + axis * rise)
    # Cross the eye of the bamboo on the port face and tuck back under the wraps.
    for x, z, y in ((-.043,.035,.014),(-.038,.021,.042),(-.027,.003,.049),
                    (-.021,-.012,.036),(-.033,-.021,.009),(-.043,-.014,-.012),
                    (-.042,.025,-.026),(-.027,.052,-.033),(-.017,.059,-.024),
                    (-.011,.058,-.030),(-.016,.054,-.042),(-.023,.062,-.065),
                    (-.021,.069,-.090)):
        binding.append(heel + across*x + fore*z + axis*y)
    laid_mooring_line(binding, cord_radius, sections=(2, 2, 1), material='rope')
    lc = cane[-1].copy(); lc[1] = lamp_y
    R_, HH = 0.066, 0.100
    ribbed_lantern(tuple(lc), R_, HH, 9, 1.7, mat='glow_prow', dens=2.6, emis=dict(kind='chochin_washi', seed=0.37, gain=.88, ribs=9, u0=.775, plain=True))
    for sgn in (-1, 1):   # 上下兩個黑漆木圈
        y0_ = lc[1] + sgn * HH; cyl((lc[0], y0_ - 0.011, lc[2]), (lc[0], y0_ + 0.013, lc[2]), R_ * 0.52, 'iron', n=16)
        cyl((lc[0], y0_ - 0.011, lc[2]), (lc[0], y0_ + 0.013, lc[2]), R_ * 0.44, 'iron', n=16)
    # A shallow lacquered throat recesses the burner beneath the rolled rim.
    angles = np.linspace(0, -math.tau, 17)
    def throat_ring(radius, height):
        return [(lc[0] + radius * math.cos(angle), lc[1] + height,
                 lc[2] + radius * math.sin(angle)) for angle in angles]
    rim = throat_ring(R_ * .52, HH + .012)
    lip = throat_ring(R_ * .38, HH + .012)
    inner = throat_ring(R_ * .33, HH - .025)
    grid(rim + lip, 16, 1, 'iron', .21, .01, dens=1.2)
    grid(lip + inner, 16, 1, 'iron', .16, .038, dens=1.2)
    # Map a 4x4 quad grid to the circular bottom. Its sixteen perimeter
    # vertices match the throat. Winding faces the open mouth of the shade.
    disk = []
    for v in np.linspace(1., -1., 5):
        for u in np.linspace(-1., 1., 5):
            radius = max(abs(u), abs(v))
            if radius == 0.:
                angle = 0.
            elif abs(u) >= abs(v):
                angle = (math.pi if u < 0 else 0.) + (math.pi / 4) * v / u
            else:
                angle = math.copysign(math.pi / 2, v) - (math.pi / 4) * u / v
            r = R_ * .33 * radius
            disk.append((lc[0] + r * math.cos(angle), lc[1] + HH - .025,
                         lc[2] + r * math.sin(angle)))
    grid(disk, 4, 4, 'glow_prow', .05, .05, dens=1.2,
         emis=dict(kind='chochin_washi', seed=.37, gain=.65, flat=.39))
    top = np.array((lc[0], lc[1] + HH + 0.075, lc[2]))
    for sgn in (-1, 1):   # 提把：一根細鐵絲彎成的弧
        prev = np.array((lc[0] + sgn * R_ * 0.48, lc[1] + HH + 0.008, lc[2]))
        for i in range(1, 6):
            t = i / 5; q = np.array((lc[0] + sgn * R_ * 0.48 * math.cos(t * math.pi / 2), lc[1] + HH + 0.008 + 0.067 * math.sin(t * math.pi / 2), lc[2]))
            cyl(prev, q, 0.0017, 'iron', n=4, dens=0.4); prev = q
    cyl(cane[-1], top, .003, 'rope', n=6)
    PROW_LAMP[:] = [float(v) for v in lc]

# ------------------------------------------------------------------ materials
def lin(h):
    h = h.lstrip('#'); c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return [((v + 0.055) / 1.055) ** 2.4 if v > 0.04045 else v / 12.92 for v in c] + [1.0]

MATS = {
    # name: (c1, c2, mapping scale (blender xyz), bump, kind, extra)
    'wood_v': ('#28201b', '#45372e', (38, 38, 2.2), 0.5, 'noise', {}),
    'wood_v2': ('#231b18', '#3c2e27', (44, 44, 2.6), 0.5, 'noise', {}),
    'wood_post': ('#1e1714', '#3a2b22', (50, 50, 3.0), 0.4, 'noise', {}),
    'wood_h': ('#221a16', '#40302a', (40, 2.4, 40), 0.4, 'noise', {}),
    'wood_under': ('#2a201a', '#4a392d', (30, 3, 30), 0.3, 'noise', {}),
    'door': ('#17110f', '#2a1f1a', (40, 40, 3), 0.3, 'noise', {}),
    'plaster': ('#a79c8e', '#cfc5b6', (2.2, 2.2, 1.2), 0.12, 'noise', {}),
    'ochre': ('#6f5a40', '#9a8260', (2.5, 2.5, 1.4), 0.15, 'noise', {}),
    'smoked_clay': ('#292927', '#403f3a', (8, 8, 8), .13, 'noise', {}),
    'tile': ('#2b2e36', '#474b55', (9, 9, 9), 0.5, 'tile', {}),
    'stone_wall': ('#3b3d42', '#70737a', (1, 1, 1), 1.6, 'brickwall', dict(scale=1.0, bw=0.58, rh=0.27, mortar=0.02)),
    'stone_front': ('#3f4146', '#6d7077', (1, 1, 1), 1.1, 'brickfront', dict(scale=1.0, bw=0.74, rh=0.31, mortar=0.008)),
    'stone_block': ('#35373c', '#5d6067', (1, 1, 1), 0.7, 'stone', dict(wet=True, streak=True, moss=True, fine=36.0)),
    'stone_joint': ('#15180f', '#2a2d1e', (14, 14, 14), 0.0, 'noise', {}),
    'bark': ('#17120f', '#352b24', (30, 30, 4), 1.2, 'noise', {}),
    'glow_ember': ('#ff7030', '#ff5020', (3, 3, 3), 0.0, 'emit', dict(strength=9.0, color='#ff5a20')),
    'stone_soffit': ('#232427', '#414246', (1, 1, 1), 0.5, 'stone', dict(fine=30.0)),
    'stone_vous': ('#4c4d51', '#7b7d82', (1, 1, 1), 0.5, 'stone', dict(fine=34.0, streak=True)),
    'stone_base': ('#494a4d', '#6b6c70', (1, 1, 1), 0.7, 'brickwall', dict(scale=1.0, bw=0.9, rh=0.3)),
    'stone_cope': ('#45474b', '#696b70', (1, 1, 1), 0.45, 'stone', dict(fine=40.0)),
    'stone_pave': ('#424347', '#66686c', (1, 1, 1), 0.6, 'pave', dict(scale=1.0, bw=0.9, rh=0.6)),
    'stone_bridge': ('#48494c', '#6f7175', (1, 1, 1), 0.5, 'stone', dict(fine=32.0)),
    'paper_glow': ('#ffd9a8', '#ffc98a', (3, 3, 3), 0.0, 'emit', dict(strength=4.6, color='#ffb777')),
    'paper_glow_a': ('#ffc890', '#ffb070', (3, 3, 3), 0.0, 'emit', dict(strength=2.3, color='#ffa05a')),
    'paper_glow_c': ('#ffe6c4', '#ffd9a8', (3, 3, 3), 0.0, 'emit', dict(strength=6.0, color='#ffd0a0')),
    'glow_lantern': ('#ffc890', '#ffb070', (3, 3, 3), 0.0, 'emit', dict(strength=7.5, color='#ffa55c')),
    'glow_lantern_lo': ('#ffc890', '#ffb070', (3, 3, 3), 0.0, 'emit', dict(strength=3.4, color='#ff9a50')),
    'glow_room': ('#ffd0a0', '#ffb878', (3, 3, 3), 0.0, 'emit', dict(strength=6.5, color='#ffb46e')),
    'glow_prow': ('#ffd0a0', '#ffb878', (3, 3, 3), 0.0, 'emit', dict(strength=1.6, color='#ff9a4a')),
    'lantern_off': ('#8a8072', '#b3a896', (50, 50, 50), 0.1, 'noise', {}),
    'interior': ('#84765f', '#a89878', (3, 3, 3), 0.1, 'noise', {}),
    'glow_boat': ('#ffd0a0', '#ffb878', (3, 3, 3), 0.0, 'emit', dict(strength=7.5, color='#ffb068')),
    'plant': ('#141f13', '#2c3f26', (22, 22, 22), 0.6, 'noise', {}),
    'pot': ('#2e2420', '#54423a', (20, 20, 20), 0.3, 'noise', {}),
    'straw': ('#7a6844', '#b09868', (40, 40, 6), 0.5, 'noise', {}),
    'signboard': ('#5a5044', '#8f806a', (40, 40, 3), 0.4, 'noise', {}),
    'oar': ('#3b332a', '#5f5242', (40, 40, 40), 0.3, 'noise', {}),
    'bamboo_node': ('#4a3c22', '#6b5632', (30, 30, 30), 0.2, 'noise', {}),
    'boat_cap': ('#565049', '#877d70', (30, 30, 30), 0.35, 'noise', {}),
    'paper_dim': ('#3d3632', '#5a5049', (3, 3, 3), 0.0, 'noise', {}),
    'noren_indigo': ('#1d2540', '#2c3760', (60, 60, 60), 0.1, 'noise', {}),
    'noren_peach': ('#c98f7c', '#f4b8a6', (60, 60, 60), 0.1, 'noise', {}),
    'noren_mauve': ('#9c8693', '#c4abb8', (60, 60, 60), 0.1, 'noise', {}),
    'noren_cream': ('#cdbfab', '#f0e4d2', (60, 60, 60), 0.1, 'noise', {}),
    'felt': ('#551c18', '#782a22', (40, 40, 40), 0.1, 'noise', {}),
    'bamboo': ('#3f3322', '#6b5839', (1, 1, 1), 1.0, 'bands', dict(dir='Y', scale=22)),
    'sudare': ('#7a6a48', '#b09a6c', (1, 1, 1), 0.8, 'bands', dict(dir='Z', scale=40)),
    'copper': ('#262e29', '#473d32', (10, 10, 10), 0.2, 'noise', {}),
    'rope_pale': ('#8a7f6a', '#b5a88c', (80, 80, 80), 0.3, 'noise', {}),
    'rope': ('#62594a', '#8c8069', (80, 80, 80), 0.3, 'noise', {}),
    'boat_hull': ('#211b17', '#3f342c', (26, 2.2, 34), 0.55, 'noise', dict(damp=(0.0, 0.22, (0.014, 0.02, 0.014, 1)))),
    'tatami': ('#77744c', '#a29d6c', (1, 1, 1), 0.5, 'bands', dict(dir='Y', scale=70)),
    'tatami_heri': ('#141a2b', '#232c45', (60, 60, 60), 0.1, 'noise', {}),
    'iron': ('#0d0d0f', '#1e1e22', (40, 40, 40), 0.3, 'noise', {}),
    'boat_roof_under': ('#43392f', '#665949', (30, 2.5, 30), 0.3, 'noise', {}),
    'boat_in': ('#382f28', '#5a4c40', (26, 2.2, 34), 0.4, 'noise', {}),
    'boat_deck': ('#453b33', '#6e5f50', (3, 30, 30), 0.5, 'noise', {}),
    'boat_rail': ('#42382f', '#6a5b4c', (30, 30, 30), 0.3, 'noise', {}),
    'boat_roof': ('#262524', '#4a4743', (3, 26, 26), 0.6, 'noise', {}),
    'bamboo_pole': ('#8a7448', '#b89c66', (30, 30, 30), 0.3, 'noise', {}),
}

def principled(m):
    try: m.use_nodes = True
    except Exception: pass
    N = m.node_tree.nodes
    bs = next((n for n in N if n.type == 'BSDF_PRINCIPLED'), None)
    if bs is None:
        bs = N.new('ShaderNodeBsdfPrincipled'); o = N.new('ShaderNodeOutputMaterial')
        m.node_tree.links.new(bs.outputs[0], o.inputs[0])
    return bs

def mixrgb(N, blend, fac):
    n = N.new('ShaderNodeMix'); n.data_type = 'RGBA'; n.blend_type = blend; n.inputs[0].default_value = fac
    return n, n.inputs[0], n.inputs[6], n.inputs[7], n.outputs[2]

def make_materials(img):
    out = {}
    for name, (c1, c2, sc, bump, kind, ex) in MATS.items():
        m = bpy.data.materials.new(name)
        bs = principled(m)
        nt = m.node_tree; N = nt.nodes; L = nt.links
        bs.inputs['Roughness'].default_value = 0.85
        tc = N.new('ShaderNodeTexCoord'); mp = N.new('ShaderNodeMapping'); mp.inputs['Scale'].default_value = sc
        L.new(tc.outputs['Object'], mp.inputs['Vector'])
        nz = N.new('ShaderNodeTexNoise'); nz.inputs['Scale'].default_value = 1.0; nz.inputs['Detail'].default_value = 6.0; nz.inputs['Roughness'].default_value = 0.62
        L.new(mp.outputs['Vector'], nz.inputs['Vector'])
        rp = N.new('ShaderNodeValToRGB'); rp.color_ramp.elements[0].position = 0.3; rp.color_ramp.elements[1].position = 0.72
        rp.color_ramp.elements[0].color = lin(c1); rp.color_ramp.elements[1].color = lin(c2)
        L.new(nz.outputs[0], rp.inputs[0])
        col = rp.outputs[0]; height = nz.outputs[0]
        # 大尺度髒污
        big = N.new('ShaderNodeTexNoise'); big.inputs['Scale'].default_value = 0.55; big.inputs['Detail'].default_value = 4.0
        L.new(tc.outputs['Object'], big.inputs['Vector'])
        mul, mulF, mulA, mulB, mulO = mixrgb(N, 'MULTIPLY', 0.2 if name.startswith('stone') else 0.36 if name in ('plaster', 'ochre') else 0.55)
        gr = N.new('ShaderNodeValToRGB'); gr.color_ramp.elements[0].position = 0.35; gr.color_ramp.elements[1].position = 0.7
        gr.color_ramp.elements[0].color = (0.45, 0.45, 0.45, 1); gr.color_ramp.elements[1].color = (1, 1, 1, 1)
        L.new(big.outputs[0], gr.inputs[0])
        def wetband(col):   # 水線：一道看得出來的潮濕帶（邊緣不齊）、貼水的青苔、線上一圈乾掉的水垢
            sp2 = N.new('ShaderNodeSeparateXYZ'); L.new(tc.outputs['Object'], sp2.inputs[0])
            wn = N.new('ShaderNodeTexNoise'); wn.inputs['Scale'].default_value = 3.1; wn.inputs['Detail'].default_value = 4.0; wn.inputs['Roughness'].default_value = 0.6
            L.new(tc.outputs['Object'], wn.inputs['Vector'])
            wz0 = N.new('ShaderNodeMath'); wz0.operation = 'MULTIPLY_ADD'; wz0.inputs[1].default_value = -0.2
            L.new(wn.outputs[0], wz0.inputs[0]); L.new(sp2.outputs['Z'], wz0.inputs[2])     # z − noise·0.2：水線高度約 0.3–0.45 m
            dmp_ = N.new('ShaderNodeMapping'); dmp_.inputs['Scale'].default_value = (8.0, 8.0, 0.45); L.new(tc.outputs['Object'], dmp_.inputs['Vector'])
            dn_ = N.new('ShaderNodeTexNoise'); dn_.inputs['Scale'].default_value = 1.0; dn_.inputs['Detail'].default_value = 2.0; L.new(dmp_.outputs[0], dn_.inputs['Vector'])
            wz = N.new('ShaderNodeMath'); wz.operation = 'MULTIPLY_ADD'; wz.inputs[1].default_value = -0.13
            L.new(dn_.outputs[0], wz.inputs[0]); L.new(wz0.outputs[0], wz.inputs[2])        # 再減一層直向拉長的雜訊：潮濕帶的上緣有往上爬的水痕
            def band(lo, hi, to0, to1):
                mr = N.new('ShaderNodeMapRange'); mr.inputs['From Min'].default_value = lo; mr.inputs['From Max'].default_value = hi
                mr.inputs['To Min'].default_value = to0; mr.inputs['To Max'].default_value = to1; L.new(wz.outputs[0], mr.inputs['Value']); return mr.outputs[0]
            scum, sF, sA, sB, sO = mixrgb(N, 'MIX', 0.0); sB.default_value = (0.2, 0.2, 0.185, 1)      # 水垢：線上方 3 cm 微微泛白
            sc_ = N.new('ShaderNodeMath'); sc_.operation = 'MULTIPLY'; L.new(band(0.2, 0.235, 0.0, 0.3), sc_.inputs[0]); L.new(band(0.235, 0.29, 1.0, 0.0), sc_.inputs[1])
            L.new(sc_.outputs[0], sF); L.new(col, sA); col = sO
            damp, dF, dA, dB, dO = mixrgb(N, 'MIX', 0.5); dA.default_value = (0.011, 0.013, 0.014, 1)
            L.new(band(0.15, 0.2, 0.3, 1.0), dF); L.new(col, dB); col = dO                             # 潮濕帶：暗一半以上，邊界只有 4–5 cm
            alg, aF, aA, aB, aO = mixrgb(N, 'MIX', 0.5); aA.default_value = (0.02, 0.04, 0.016, 1)
            pn_ = N.new('ShaderNodeTexNoise'); pn_.inputs['Scale'].default_value = 1.3; pn_.inputs['Detail'].default_value = 4.0; L.new(tc.outputs['Object'], pn_.inputs['Vector'])
            pr_ = N.new('ShaderNodeMapRange'); pr_.inputs['From Min'].default_value = 0.38; pr_.inputs['From Max'].default_value = 0.6; pr_.inputs['To Min'].default_value = 0.2; pr_.inputs['To Max'].default_value = 1.0
            L.new(pn_.outputs[0], pr_.inputs['Value'])
            om1 = N.new('ShaderNodeMath'); om1.operation = 'SUBTRACT'; om1.inputs[0].default_value = 1.0; L.new(band(-0.04, 0.09, 0.2, 1.0), om1.inputs[1])
            om2 = N.new('ShaderNodeMath'); om2.operation = 'MULTIPLY'; L.new(om1.outputs[0], om2.inputs[0]); L.new(pr_.outputs[0], om2.inputs[1])
            om3 = N.new('ShaderNodeMath'); om3.operation = 'SUBTRACT'; om3.inputs[0].default_value = 1.0; L.new(om2.outputs[0], om3.inputs[1])
            L.new(om3.outputs[0], aF); L.new(col, aB); col = aO                                           # 貼水的青苔：一段有一段沒有
            return col
        def streaks(col, z0, z1, amt, sc_xy=6.0):   # 由上往下的雨痕：越靠近 z1 越明顯
            sp4 = N.new('ShaderNodeSeparateXYZ'); L.new(tc.outputs['Object'], sp4.inputs[0])
            smp = N.new('ShaderNodeMapping'); smp.inputs['Scale'].default_value = (sc_xy, sc_xy, 0.32)
            L.new(tc.outputs['Object'], smp.inputs['Vector'])
            sn_ = N.new('ShaderNodeTexNoise'); sn_.inputs['Scale'].default_value = 1.0; sn_.inputs['Detail'].default_value = 3.0
            L.new(smp.outputs[0], sn_.inputs['Vector'])
            sr = N.new('ShaderNodeValToRGB'); sr.color_ramp.elements[0].position = 0.4; sr.color_ramp.elements[1].position = 0.6
            sr.color_ramp.elements[0].color = (1 - amt, 1 - amt, 1 - amt * 0.9, 1); sr.color_ramp.elements[1].color = (1, 1, 1, 1)
            L.new(sn_.outputs[0], sr.inputs[0])
            mk = N.new('ShaderNodeMapRange'); mk.inputs['From Min'].default_value = z0; mk.inputs['From Max'].default_value = z1; L.new(sp4.outputs['Z'], mk.inputs['Value'])
            stk, kF, kA, kB, kO = mixrgb(N, 'MULTIPLY', 1.0)
            L.new(mk.outputs[0], kF); L.new(col, kA); L.new(sr.outputs[0], kB)
            return kO
        if kind == 'stone':   # 石材：細的花崗岩顆粒 + 淡淡的色斑 + 幾塊地衣；凹凸來自中尺度的鑿痕
            fn = N.new('ShaderNodeTexNoise'); fn.inputs['Scale'].default_value = ex.get('fine', 36.0); fn.inputs['Detail'].default_value = 8.0; fn.inputs['Roughness'].default_value = 0.72
            L.new(tc.outputs['Object'], fn.inputs['Vector'])
            fr = N.new('ShaderNodeValToRGB'); fr.color_ramp.elements[0].position = 0.36; fr.color_ramp.elements[1].position = 0.66
            fr.color_ramp.elements[0].color = lin(c1); fr.color_ramp.elements[1].color = lin(c2); L.new(fn.outputs[0], fr.inputs[0])
            mn = N.new('ShaderNodeTexNoise'); mn.inputs['Scale'].default_value = 5.0; mn.inputs['Detail'].default_value = 3.0
            L.new(tc.outputs['Object'], mn.inputs['Vector'])
            mr_ = N.new('ShaderNodeValToRGB'); mr_.color_ramp.elements[0].position = 0.32; mr_.color_ramp.elements[1].position = 0.7
            mr_.color_ramp.elements[0].color = (0.74, 0.75, 0.78, 1); mr_.color_ramp.elements[1].color = (1, 1, 1, 1); L.new(mn.outputs[0], mr_.inputs[0])
            mm, mF, mA, mB, mO = mixrgb(N, 'MULTIPLY', 1.0); L.new(fr.outputs[0], mA); L.new(mr_.outputs[0], mB)
            ln = N.new('ShaderNodeTexNoise'); ln.inputs['Scale'].default_value = 2.6; ln.inputs['Detail'].default_value = 6.0; ln.inputs['Roughness'].default_value = 0.75
            L.new(tc.outputs['Object'], ln.inputs['Vector'])
            lr = N.new('ShaderNodeValToRGB'); lr.color_ramp.elements[0].position = 0.61; lr.color_ramp.elements[1].position = 0.66
            lr.color_ramp.elements[0].color = (0, 0, 0, 1); lr.color_ramp.elements[1].color = (0.4, 0.4, 0.4, 1); L.new(ln.outputs[0], lr.inputs[0])
            lc_, lF, lA, lB, lO = mixrgb(N, 'MIX', 0.0); lB.default_value = (0.17, 0.185, 0.15, 1); L.new(lr.outputs[0], lF); L.new(mO, lA)
            col = lO
            hh_ = N.new('ShaderNodeMath'); hh_.operation = 'MULTIPLY_ADD'; hh_.inputs[1].default_value = 0.45
            L.new(fn.outputs[0], hh_.inputs[0]); L.new(mn.outputs[0], hh_.inputs[2]); height = hh_.outputs[0]
            if ex.get('moss'):   # 青苔：一片一片，越靠近水越多
                sp6 = N.new('ShaderNodeSeparateXYZ'); L.new(tc.outputs['Object'], sp6.inputs[0])
                on = N.new('ShaderNodeTexNoise'); on.inputs['Scale'].default_value = 1.7; on.inputs['Detail'].default_value = 6.0; on.inputs['Roughness'].default_value = 0.7
                L.new(tc.outputs['Object'], on.inputs['Vector'])
                orp = N.new('ShaderNodeValToRGB'); orp.color_ramp.elements[0].position = 0.5; orp.color_ramp.elements[1].position = 0.63
                orp.color_ramp.elements[0].color = (0, 0, 0, 1); orp.color_ramp.elements[1].color = (0.7, 0.7, 0.7, 1); L.new(on.outputs[0], orp.inputs[0])
                oh = N.new('ShaderNodeMapRange'); oh.inputs['From Min'].default_value = 0.25; oh.inputs['From Max'].default_value = 0.95; oh.inputs['To Min'].default_value = 1.0; oh.inputs['To Max'].default_value = 0.3
                L.new(sp6.outputs['Z'], oh.inputs['Value'])
                om = N.new('ShaderNodeMath'); om.operation = 'MULTIPLY'; L.new(orp.outputs[0], om.inputs[0]); L.new(oh.outputs[0], om.inputs[1])
                mo, oF, oA, oB, oO = mixrgb(N, 'MIX', 0.0); oB.default_value = (0.028, 0.046, 0.02, 1); L.new(om.outputs[0], oF); L.new(col, oA); col = oO
            if ex.get('streak'):
                col = streaks(col, 0.45, 1.05, 0.34)
                emp = N.new('ShaderNodeMapping'); emp.inputs['Scale'].default_value = (9.0, 9.0, 0.6); L.new(tc.outputs['Object'], emp.inputs['Vector'])
                en_ = N.new('ShaderNodeTexNoise'); en_.inputs['Scale'].default_value = 1.0; en_.inputs['Detail'].default_value = 3.0; L.new(emp.outputs[0], en_.inputs['Vector'])
                er_ = N.new('ShaderNodeValToRGB'); er_.color_ramp.elements[0].position = 0.63; er_.color_ramp.elements[1].position = 0.74
                er_.color_ramp.elements[0].color = (0, 0, 0, 1); er_.color_ramp.elements[1].color = (0.3, 0.3, 0.3, 1); L.new(en_.outputs[0], er_.inputs[0])
                ef, eF, eA, eB, eO = mixrgb(N, 'MIX', 0.0); eB.default_value = (0.24, 0.24, 0.22, 1); L.new(er_.outputs[0], eF); L.new(col, eA); col = eO   # 白華：石縫滲出來的白色水垢
            if ex.get('wet'): col = wetband(col)
        if kind in ('brickwall', 'brickfront', 'pave'):
            br = N.new('ShaderNodeTexBrick')
            br.inputs['Scale'].default_value = ex['scale']; br.inputs['Brick Width'].default_value = ex['bw']; br.inputs['Row Height'].default_value = ex['rh']
            br.inputs['Mortar Size'].default_value = ex.get('mortar', 0.012); br.inputs['Mortar Smooth'].default_value = 0.4
            br.inputs['Color1'].default_value = lin(c1); br.inputs['Color2'].default_value = lin(c2); br.inputs['Mortar'].default_value = (0.05, 0.05, 0.055, 1)
            if kind in ('brickwall', 'brickfront'):
                sp = N.new('ShaderNodeSeparateXYZ'); cb = N.new('ShaderNodeCombineXYZ')
                L.new(tc.outputs['Object'], sp.inputs[0]); L.new(sp.outputs['Y' if kind == 'brickwall' else 'X'], cb.inputs['X']); L.new(sp.outputs['Z'], cb.inputs['Y']); L.new(sp.outputs['X' if kind == 'brickwall' else 'Y'], cb.inputs['Z'])
                L.new(cb.outputs[0], br.inputs['Vector'])
            else:
                L.new(tc.outputs['Object'], br.inputs['Vector'])
            fine = N.new('ShaderNodeTexNoise'); fine.inputs['Scale'].default_value = 14.0; fine.inputs['Detail'].default_value = 5.0
            L.new(tc.outputs['Object'], fine.inputs['Vector'])
            mx, mF, mA, mB, mO = mixrgb(N, 'OVERLAY', 0.6)
            L.new(br.outputs['Color'], mA); L.new(fine.outputs[1], mB)
            col = mO
            h = N.new('ShaderNodeMath'); h.operation = 'SUBTRACT'; L.new(fine.outputs[0], h.inputs[0]); L.new(br.outputs['Fac'], h.inputs[1])
            height = h.outputs[0]
            if kind in ('brickwall', 'brickfront'): col = wetband(streaks(col, 0.3, 3.0, 0.3))
        elif kind in ('tile', 'bands'):
            wv = N.new('ShaderNodeTexWave'); wv.wave_type = 'BANDS'
            wv.bands_direction = 'Z' if kind == 'tile' else ex['dir']
            wv.inputs['Scale'].default_value = 9.0 if kind == 'tile' else ex['scale']; wv.inputs['Distortion'].default_value = 0.0
            L.new(tc.outputs['Object'], wv.inputs['Vector'])
            h = N.new('ShaderNodeMath'); h.operation = 'ADD'; L.new(wv.outputs[0], h.inputs[0])
            m2 = N.new('ShaderNodeMath'); m2.operation = 'MULTIPLY'; m2.inputs[1].default_value = 0.35; L.new(nz.outputs[0], m2.inputs[0]); L.new(m2.outputs[0], h.inputs[1])
            height = h.outputs[0]
            if kind == 'bands':
                mx, mF, mA, mB, mO = mixrgb(N, 'MULTIPLY', 0.6)
                L.new(col, mA); L.new(wv.outputs[0], mB); col = mO
        if kind == 'noise' and name in WALL_MATS:   # 牆面：簷下流下來的雨痕、牆腳濺起的髒污
            col = streaks(col, Y0 + 0.2, Y0 + 5.0, 0.3, sc_xy=4.5)
            sp5 = N.new('ShaderNodeSeparateXYZ'); L.new(tc.outputs['Object'], sp5.inputs[0])
            gm = N.new('ShaderNodeMapRange'); gm.inputs['From Min'].default_value = Y0 + 0.25; gm.inputs['From Max'].default_value = Y0 + 0.95; gm.inputs['To Min'].default_value = 0.6; gm.inputs['To Max'].default_value = 1.0
            L.new(sp5.outputs['Z'], gm.inputs['Value'])
            gx, gF, gA, gB, gO = mixrgb(N, 'MULTIPLY', 1.0); L.new(col, gA); L.new(gm.outputs[0], gB); col = gO
        if kind == 'noise' and ex.get('damp'):   # 吃水線以下的深色水痕
            z0_, z1_, dc = ex['damp']
            sp3 = N.new('ShaderNodeSeparateXYZ'); L.new(tc.outputs['Object'], sp3.inputs[0])
            mr3 = N.new('ShaderNodeMapRange'); mr3.inputs['From Min'].default_value = z0_; mr3.inputs['From Max'].default_value = z1_
            L.new(sp3.outputs['Z'], mr3.inputs['Value'])
            dmp, dF, dA, dB, dO = mixrgb(N, 'MIX', 0.5); dA.default_value = dc
            L.new(mr3.outputs[0], dF); L.new(col, dB); col = dO
        L.new(gr.outputs[0], mulB); L.new(col, mulA)
        L.new(mulO, bs.inputs['Base Color'])
        if bump > 0:
            bp = N.new('ShaderNodeBump'); bp.inputs['Strength'].default_value = bump; bp.inputs['Distance'].default_value = 0.02
            L.new(height, bp.inputs['Height']); L.new(bp.outputs['Normal'], bs.inputs['Normal'])
        if kind == 'emit':
            bs.inputs['Emission Color'].default_value = lin(ex['color']); bs.inputs['Emission Strength'].default_value = ex['strength']
        tex = N.new('ShaderNodeTexImage'); tex.image = img; N.active = tex; m['_tex'] = tex.name
        out[name] = m
    return out

# ------------------------------------------------------------------ pack
def pack(D, atlas):
    """D = texel/m。回傳是否放得下；結果寫回各 patch 的 rect。
    發光的面片（窗紙、提燈）另外排在貼圖最後、彼此間距加大：縮小的 mip 層會把相鄰面片混在一起，
    亮的燈色一旦排在只有幾個 texel 高的暗面片旁邊，遠看就是牆上一條條發亮的短線"""
    PAD = 3; x = y = PAD; rowh = 0
    for emis_, pad in ((False, PAD), (True, 8)):
        items = []
        for p in P:
            if p['atlas'] != atlas or bool(p['emis']) != emis_: continue
            w = min(max(int(round(p['w'] * D * p['dens'])), 4), ATLAS - 2 * PAD - 2); h = min(max(int(round(p['h'] * D * p['dens'])), 4), ATLAS // 2)
            items.append((h, w, p))
        items.sort(key=lambda t: -t[0])
        if emis_: x = pad; y += rowh + 20; rowh = 0
        for h, w, p in items:
            if x + w + pad > ATLAS:
                x = pad; y += rowh + pad; rowh = 0
            if y + h + pad > ATLAS: return False
            p['rect'] = (x, y, w, h); x += w + pad; rowh = max(rowh, h)
    return True

# 近看細節：材質 → (細節貼圖通道 0木紋 1石 2灰泥 3織紋, 每公尺重複數, 強度 0–1, 板縫)
DET = {'wood_v': (0, 1.6, 0.85, 1), 'wood_v2': (0, 1.6, 0.85, 1), 'door': (0, 1.8, 0.7, 1), 'wood_post': (0, 2.2, 0.75, 0), 'wood_h': (0, 2.2, 0.75, 0),
       'wood_under': (0, 2.0, 0.6, 1), 'signboard': (0, 2.4, 0.7, 0), 'boat_hull': (0, 2.6, 0.7, 1), 'boat_in': (0, 2.6, 0.65, 0), 'boat_deck': (0, 3.2, 0.7, 0),
       'boat_rail': (0, 3.6, 0.6, 0), 'boat_cap': (0, 3.6, 0.65, 0), 'boat_roof': (0, 1.6, 0.9, 1), 'boat_roof_under': (0, 1.8, 0.6, 1), 'oar': (0, 2.6, 0.6, 0),
       'bamboo': (0, 3.0, 0.4, 0), 'bamboo_pole': (0, 3.0, 0.35, 0), 'sudare': (3, 9.0, 0.22, 0), 'straw': (3, 5.0, 0.6, 0), 'rope': (3, 9.0, 0.6, 0), 'rope_pale': (3, 9.0, 0.6, 0),
       'stone_block': (1, 2.6, 0.5, 0), 'bark': (1, 3.4, 0.65, 0),
       'stone_wall': (1, 1.7, 0.32, 0), 'stone_front': (1, 1.7, 0.32, 0), 'stone_base': (1, 1.7, 0.3, 0), 'stone_cope': (1, 2.0, 0.34, 0), 'stone_pave': (1, 1.7, 0.32, 0),
       'stone_bridge': (1, 1.7, 0.32, 0), 'stone_soffit': (1, 1.7, 0.3, 0), 'stone_vous': (1, 2.0, 0.34, 0), 'tile': (1, 2.2, 0.5, 0), 'pot': (1, 3.0, 0.5, 0),
       'interior': (2, 0.9, 0.3, 0), 'lantern_off': (2, 3.0, 0.25, 0),
       'plaster': (2, 0.9, 0.42, 0), 'ochre': (2, 0.9, 0.42, 0), 'paper_dim': (2, 1.5, 0.3, 0), 'plant': (2, 4.0, 0.8, 0),
       'noren_indigo': (3, 14.0, 0.1, 0), 'noren_peach': (3, 6.0, 0.5, 0), 'noren_mauve': (3, 6.0, 0.5, 0), 'noren_cream': (3, 6.0, 0.5, 0), 'felt': (3, 7.0, 0.4, 0),
       'tatami': (3, 8.0, 0.5, 0), 'tatami_heri': (3, 8.0, 0.3, 0), 'copper': (1, 3.0, 0.3, 0)}
FORCE_V = {'wood_v', 'wood_v2', 'door'}
OBJX = {}
def build_object(name, mats, origin=(0, 0, 0)):
    names = list(MATS.keys())
    verts, faces, uv, mi, sm = [], [], [], [], []
    uv2, cls, grids = [], [], []
    for p in P:
        if p['obj'] != name: continue
        b = len(verts); nu, nv = p['nu'], p['nv']; x0, y0, w, h = p['rect']
        grids += [nu, nv]
        ch, dsc, dst, seam = DET.get(p['mat'], (1, 1.5, 0.0, 0))
        swap = p['mat'] not in FORCE_V and p['w'] > p['h']   # 紋理順著長邊走；牆板一律直紋
        ox, oy = RC.random() * 4, RC.random() * 4; cb = ch + 4 * int(round(dst * 15)) + 64 * seam
        for j in range(nv + 1):
            for i in range(nu + 1):
                x, y, z = p['pts'][j * (nu + 1) + i]
                verts.append((x - origin[0], -(z - origin[2]), y - origin[1]))
                uv.append(((x0 + w * i / nu) / ATLAS, (y0 + h * j / nv) / ATLAS))
                um, vm = i / nu * p['w'] * dsc, j / nv * p['h'] * dsc
                if p['planar']: uv2.append(((x - origin[0]) * dsc + 8, (z - origin[2]) * dsc + 16))   # 甲板：以平面位置當細節 UV，梯形面片也不會扭
                else: uv2.append((vm + ox, um + oy) if swap else (um + ox, vm + oy))
                cls.append(cb)
        for j in range(nv):
            for i in range(nu):
                a = b + j * (nu + 1) + i
                faces.append((a, a + 1, a + nu + 2, a + nu + 1)); mi.append(names.index(p['mat'])); sm.append(p['smooth'])
    me = bpy.data.meshes.new(name); me.from_pydata(verts, [], faces); me.update()
    for n in names: me.materials.append(mats[n])
    me.polygons.foreach_set('material_index', mi); me.polygons.foreach_set('use_smooth', sm)
    uvl = me.uv_layers.new(name='UVMap')
    vi = np.zeros(len(me.loops), dtype=np.int32); me.loops.foreach_get('vertex_index', vi)
    uvl.data.foreach_set('uv', np.array(uv, dtype=np.float32)[vi].ravel())
    ob = bpy.data.objects.new(name, me); bpy.context.collection.objects.link(ob)
    ob.location = (origin[0], -origin[2], origin[1])
    OBJX[name] = (np.array(uv2, dtype=np.float16), np.array(cls, dtype=np.uint8), np.array(grids, dtype=np.uint8))
    print(name, 'verts', len(verts), 'quads', len(faces))
    return ob

def helper_box(name, c, s, color):
    bpy.ops.mesh.primitive_cube_add(size=1, location=(c[0], -c[2], c[1]))
    ob = bpy.context.active_object; ob.name = name; ob.scale = (s[0], s[2], s[1])
    m = bpy.data.materials.new(name)
    bs = principled(m); bs.inputs['Base Color'].default_value = color; bs.inputs['Roughness'].default_value = 0.6
    ob.data.materials.append(m)
    return ob

# ------------------------------------------------------------------ quay outlets
# 護岸上的出水口：陶管從石縫裡伸出幾公分，下方一道往水面淌的濕漬（濕漬畫在石材上，見 render_plates.py 的 outlet_stain）。
# (岸, z, 管心離水高, 半徑)；避開右岸石階凹口與橋。
QUAY_OUTLETS = [(-1, 2.3, 0.58, 0.065), (1, -3.6, 0.50, 0.055), (-1, -6.4, 0.66, 0.07), (1, -10.2, 0.47, 0.06),
                (-1, -16.8, 0.55, 0.065), (1, -22.6, 0.62, 0.06), (-1, -39.5, 0.50, 0.06), (1, -44.0, 0.60, 0.065)]
def quay_outlets():
    if os.environ.get('OUTLETS', '1') != '1': return
    for s, z, y, r in QUAY_OUTLETS:
        ATL[0] = 0 if z > -9.5 else 1
        # A section through the ceramic socket: barrel, thickened bell, rounded
        # cut edge and the return into the bore. Keep the inner face shaded.
        profile = ((-.20, r), (.054, r), (.067, 1.13*r), (.078, 1.15*r),
                   (.083, 1.06*r), (.081, .79*r), (.076, .74*r), (-.11, .74*r))
        count = 24
        rings = []
        for distance, radius in profile:
            ring = []
            for i in range(count + 1):
                theta = -s * math.tau * i / count
                irregular = .011 * math.sin(3*theta + z) + .008 * math.cos(5*theta - y)
                rr = radius * (1.0 + irregular)
                ring.append((s * (CANAL - distance), y - .006 + rr*math.cos(theta), z + rr*math.sin(theta)))
            rings.append(ring)
        # Five connected turns share the same clay across the face of the lip.
        lip = [vertex for ring in rings[:7] for vertex in ring]
        grid(lip, count, 6, 'pot', math.tau*r, .31, smooth=True, dens=.8)
        grid(rings[-2] + rings[-1], count, 1, 'smoked_clay', math.tau*r*.74, .19, smooth=True, dens=.7)
        box((s * (CANAL + .1), y, z), (.02, r*1.7, r*1.7), 'iron', dens=.5)
    ATL[0] = 0

# ------------------------------------------------------------------ main
bpy.ops.wm.read_factory_settings(use_empty=True)
lamp_pos, LAMPS = boat()
prow()
street()
quay_outlets()
if os.environ.get('MODE') == 'plates':   # 離線底圖：同一份幾何，換掃描材質做完整算圖（見 render_plates.py）
    exec(compile(open(os.path.join(ROOT, 'blender', 'render_plates.py'), encoding='utf-8').read(), 'render_plates.py', 'exec'))
    sys.exit(0)
DENS = []
for a in (0, 1, 2):
    D = 600.0
    while not pack(D, a): D *= 0.95
    ar = sum(p['rect'][2] * p['rect'][3] for p in P if p['atlas'] == a)
    DENS.append(round(D, 1)); print('atlas', a, 'patches', sum(1 for p in P if p['atlas'] == a), 'texel/m', round(D, 1), 'used %', round(ar / ATLAS / ATLAS * 100, 1))

mats = make_materials(None)
OB = {n: build_object(n, mats, origin=o) for n, o in (('street0', (0, 0, 0)), ('street5', (0, 0, 0)), ('boat', BOAT_POS), ('prow', PROW_POS), ('street3', (0, 0, 0)), ('street4', (0, 0, 0)), ('street1', (0, 0, 0)), ('street6', (0, 0, 0)), ('street2', (0, 0, 0)), ('street7', (0, 0, 0)))}
obs = list(OB.values()); OB_ATLAS = dict(street0=0, street5=0, boat=0, prow=0, street3=2, street4=2, street1=1, street6=1, street2=1, street7=1)
# 不匯出的輔助：水面與屋後遮擋
helper_box('water', (0, -0.06, -30), (CANAL * 2, 0.1, 90), (0.02, 0.022, 0.03, 1))
helper_box('water2', (0, -0.06, 41), (30, 0.1, 40), (0.02, 0.022, 0.03, 1))
for s in (-1, 1):
    helper_box('block%d' % s, (s * (FX + 6.45), 2.5, -30), (10, 7.5, 90), (0.02, 0.02, 0.02, 1))   # 留出二樓房間的進深
    helper_box('bank%d' % s, (s * (CANAL + 5.02), Y0 / 2 - 0.06, -30), (10, Y0, 90), (0.1, 0.1, 0.1, 1))

sc = bpy.context.scene
w = bpy.data.worlds.new('dawn'); sc.world = w
try: w.use_nodes = True
except Exception: pass
bg = next((n for n in w.node_tree.nodes if n.type == 'BACKGROUND'), None)
if bg is None:
    bg = w.node_tree.nodes.new('ShaderNodeBackground'); wo = w.node_tree.nodes.new('ShaderNodeOutputWorld'); w.node_tree.links.new(bg.outputs[0], wo.inputs[0])
# 破曉前的天光：天頂暗藍、運河遠端的地平線偏暖、其餘地平線冷灰紫
NW = w.node_tree.nodes; LW = w.node_tree.links
tcw = NW.new('ShaderNodeTexCoord'); spw = NW.new('ShaderNodeSeparateXYZ'); LW.new(tcw.outputs['Generated'], spw.inputs[0])
mry = NW.new('ShaderNodeMapRange'); mry.inputs['From Min'].default_value = -0.2; mry.inputs['From Max'].default_value = 1.0; LW.new(spw.outputs['Y'], mry.inputs['Value'])
pwy = NW.new('ShaderNodeMath'); pwy.operation = 'POWER'; pwy.inputs[1].default_value = 2.0; LW.new(mry.outputs[0], pwy.inputs[0])
hz = NW.new('ShaderNodeMix'); hz.data_type = 'RGBA'; hz.blend_type = 'MIX'
hz.inputs[6].default_value = (0.095, 0.112, 0.19, 1); hz.inputs[7].default_value = (0.3, 0.33, 0.47, 1); LW.new(pwy.outputs[0], hz.inputs[0])
mrz = NW.new('ShaderNodeMapRange'); mrz.inputs['From Min'].default_value = 0.0; mrz.inputs['From Max'].default_value = 0.55; LW.new(spw.outputs['Z'], mrz.inputs['Value'])
skm = NW.new('ShaderNodeMix'); skm.data_type = 'RGBA'; skm.blend_type = 'MIX'
skm.inputs[7].default_value = (0.03, 0.05, 0.14, 1); LW.new(hz.outputs[2], skm.inputs[6]); LW.new(mrz.outputs[0], skm.inputs[0])
LW.new(skm.outputs[2], bg.inputs['Color']); bg.inputs['Strength'].default_value = 1.0
sun = bpy.data.lights.new('dawn', 'SUN'); sun.energy = 0.1; sun.color = (0.72, 0.8, 1.0); sun.angle = math.radians(40)
so = bpy.data.objects.new('dawn', sun); sc.collection.objects.link(so)
so.rotation_euler = (math.radians(-74), 0, math.radians(8))   # 從運河遠端低角度照來

sc.render.engine = 'CYCLES'; sc.cycles.device = 'CPU'; sc.cycles.samples = SPP
sc.cycles.use_denoising = True
sc.cycles.max_bounces = 4; sc.cycles.diffuse_bounces = 3
try: sc.cycles.use_light_tree = True
except Exception: pass
sc.render.bake.margin = 4
try: sc.cycles.use_auto_tile = True; sc.cycles.tile_size = 1024   # 分塊算與降噪，壓低記憶體峰值
except Exception: pass
CACHE = os.environ.get('BAKE_CACHE')
def bake(ob, clear):
    for o in bpy.data.objects: o.select_set(False)
    ob.select_set(True); bpy.context.view_layer.objects.active = ob
    t = time.time()
    bpy.ops.object.bake(type='COMBINED', pass_filter={'EMIT', 'DIRECT', 'INDIRECT', 'DIFFUSE'}, margin=4, use_clear=clear)
    print('baked', ob.name, round(time.time() - t, 1), 's')
def use_image(im):
    for m in mats.values():
        n = m.node_tree.nodes[m['_tex']]; n.image = im; m.node_tree.nodes.active = n
def grab(im):   # 讀回像素後立刻釋放 Blender 端的浮點影像
    a = np.empty(ATLAS * ATLAS * 4, dtype=np.float32); im.pixels.foreach_get(a)
    return a.reshape(ATLAS, ATLAS, 4)[:, :, :3].copy()
PX = [None, None, None]; ONE = bool(CACHE and os.environ.get('BAKE_ONE'))
cpath = lambda a: os.path.join(CACHE, 'px%d_%d_%d.npy' % (a, ATLAS, SPP)) if CACHE else None
ppath = lambda a, k: os.path.join(CACHE, 'part%d_%d_%d_%d.npy' % (a, k, ATLAS, SPP))
for a, names in ((0, ('street0', 'street5', 'boat', 'prow')), (2, ('street3', 'street4')), (1, ('street1', 'street6', 'street2', 'street7'))):
    # 一次只留一張浮點影像在記憶體裡。設了 BAKE_CACHE：每張貼圖烘完存檔，中斷後可接續（程式沒改才有效）。
    # 再設 BAKE_ONE=1：每個行程只烘一個物件就存檔結束——Cycles 的記憶體會越疊越高，分開跑才壓得住；同一行指令重複跑到印出 done 為止
    if CACHE and os.path.exists(cpath(a)): print('atlas', a, 'cached'); continue
    im = bpy.data.images.new('atlas%d' % a, ATLAS, ATLAS, alpha=False, float_buffer=True); use_image(im); k0 = 0
    if CACHE:
        for k in range(len(names) - 1, 0, -1):
            if os.path.exists(ppath(a, k)): im.pixels.foreach_set(np.load(ppath(a, k))); im.update(); k0 = k; print('atlas', a, 'resumed after', k, 'objects'); break
    for i, n in enumerate(names):
        if i < k0: continue
        bake(OB[n], i == 0)
        if ONE and i < len(names) - 1:
            buf = np.empty(ATLAS * ATLAS * 4, dtype=np.float32); im.pixels.foreach_get(buf); os.makedirs(CACHE, exist_ok=True); np.save(ppath(a, i + 1), buf)
            if i > 0 and os.path.exists(ppath(a, i)): os.remove(ppath(a, i))
            print('BAKE_ONE: saved after', n, '- run again'); sys.exit(0)
    PX[a] = grab(im); bpy.data.images.remove(im)
    if CACHE:
        os.makedirs(CACHE, exist_ok=True); np.save(cpath(a), PX[a])
        for k in range(1, len(names)):
            if os.path.exists(ppath(a, k)): os.remove(ppath(a, k))
    if ONE and a != 1: print('BAKE_ONE: atlas', a, 'cached - run again'); sys.exit(0)
for a in range(3):
    if PX[a] is None: PX[a] = np.load(cpath(a))   # 快取的貼圖到最後才載入，烘焙時不佔記憶體

# ------------------------------------------------------------------ post：曝光、窗紙上色、輸出
LW_ = np.array([0.2126, 0.7152, 0.0722], dtype=np.float32)
vals = []
for p in P:
    if p['atlas'] == 0 and p['mat'] in ('stone_wall', 'stone_pave', 'stone_cope') and p['rect'][2] > 8 and p['rect'][3] > 8:
        x0, y0, w_, h_ = p['rect']; vals.append((PX[0][y0 + 2:y0 + h_ - 2:3, x0 + 2:x0 + w_ - 2:3] @ LW_).ravel())
if not vals: l_ = (PX[0] @ LW_).ravel()[::7]; vals = [l_[l_ > 1e-5]]
med = float(np.median(np.concatenate(vals)))
TARGET = float(os.environ.get('STONE_TARGET', 0.03))   # 近景石材的中位亮度（線性）；曝光以它為準，燈光自然成為亮部
EXP = float(os.environ.get('EXPOSURE', 0)) or -math.log(1 - TARGET) / med
print('stone median', med, 'exposure', EXP)

# 每個構件自己的色差、木石構件磨亮的邊
for p in P:
    if p['emis']: continue
    px = PX[p['atlas']]; x0, y0, w_, h_ = p['rect']; m = 3
    if p['tone'] != 1.0: px[max(y0 - m, 0):y0 + h_ + m, max(x0 - m, 0):x0 + w_ + m] *= p['tone']
    if p['edge'] and w_ >= 8 and h_ >= 8:
        bwid = min(max(1, int(round(0.014 * DENS[p['atlas']] * p['dens']))), min(w_, h_) // 4)
        yy, xx = np.mgrid[0:h_, 0:w_]
        dist = np.minimum(np.minimum(xx, w_ - 1 - xx), np.minimum(yy, h_ - 1 - yy))
        nz_ = np.sin(xx * 0.37 + yy * 0.11 + x0) * np.sin(yy * 0.29 + xx * 0.07 + y0) * 0.5 + 0.5
        px[y0:y0 + h_, x0:x0 + w_] *= (1 + (0.13 if p['mat'].startswith('stone') else 0.32) * (dist < bwid) * (0.3 + 0.7 * nz_))[..., None].astype(np.float32)
PX = [1.0 - np.exp(-a * EXP) for a in PX]

RAMPS = {'a': ([1.0, 0.70, 0.40], [0.88, 0.45, 0.18], [0.40, 0.17, 0.06]), 'b': ([1.0, 0.86, 0.62], [0.98, 0.60, 0.29], [0.55, 0.27, 0.10]),
         'c': ([1.0, 0.94, 0.80], [1.0, 0.78, 0.52], [0.66, 0.42, 0.20]), 'red': ([1.0, 0.84, 0.56], [0.97, 0.56, 0.27], [0.56, 0.23, 0.09]),
         'washi': ([1.0, 0.93, 0.74], [0.96, 0.68, 0.38], [0.50, 0.29, 0.13])}
def sstep(a, b, x): t = np.clip((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t)
FONT_DIR = os.path.join(ROOT, 'blender', 'fonts')
try: GMAP = json.load(open(os.path.join(FONT_DIR, 'glyphmap.json'), encoding='utf-8'))
except Exception: GMAP = {}
_FC = {}
def text_mask(txt, w, h):
    """用毛筆字型（Yuji Boku，OFL）把直書的字畫成 h×w 的遮罩（列 0 在下）；缺字型或缺字時回傳 None，改用假筆畫"""
    if not txt or w < 6 or h < 6 or not all(ch in GMAP for ch in txt): return None
    try:
        from PIL import Image, ImageDraw, ImageFont
        n = len(txt); S_ = 4; cell = min(w * 0.9, h * 0.92 / n) * S_
        im = Image.new('L', (w * S_, h * S_), 0); d = ImageDraw.Draw(im)
        for i, ch in enumerate(txt):
            key = (GMAP[ch], int(cell)); f = _FC.get(key) or ImageFont.truetype(os.path.join(FONT_DIR, GMAP[ch]), max(int(cell), 4)); _FC[key] = f
            d.text((w * S_ / 2, (h * S_ - n * cell) / 2 + (i + 0.5) * cell), ch, font=f, fill=255, anchor='mm')
        return np.asarray(im.resize((w, h), Image.LANCZOS), dtype=np.float32)[::-1] / 255.0
    except Exception as ex_:
        print('text_mask failed', ex_); return None
def glyph(x, y, rr):
    """一個像漢字的筆畫組合（不是任何真的字）：橫、豎、撇捺、口、點；x,y 為 0–1 的格內座標"""
    m = np.zeros_like(x)
    def seg(x0, y0, x1, y1, wd):
        dx, dy = x1 - x0, y1 - y0; t = np.clip(((x - x0) * dx + (y - y0) * dy) / (dx * dx + dy * dy + 1e-9), 0, 1)
        d = np.hypot(x - (x0 + t * dx), y - (y0 + t * dy)); ww_ = wd * (1.2 - 0.45 * t)
        return sstep(ww_, ww_ * 0.55, d)
    ys = sorted(rr.uniform(0.16, 0.88) for _ in range(rr.choice([2, 3, 3])))
    for yy in ys:
        a_, b_ = rr.uniform(0.08, 0.3), rr.uniform(0.7, 0.94); m = np.maximum(m, seg(a_, yy, b_, yy + rr.uniform(-0.03, 0.04), 0.05))
    for _ in range(rr.choice([1, 2])):
        xx = rr.uniform(0.3, 0.7); m = np.maximum(m, seg(xx, rr.uniform(0.82, 0.96), xx + rr.uniform(-0.03, 0.03), rr.uniform(0.04, 0.3), 0.055))
    q = rr.random()
    if q < 0.5:
        cy_ = rr.uniform(0.45, 0.65); m = np.maximum(m, seg(0.5, cy_, rr.uniform(0.1, 0.2), rr.uniform(0.05, 0.15), 0.06)); m = np.maximum(m, seg(0.5, cy_, rr.uniform(0.8, 0.92), rr.uniform(0.04, 0.12), 0.065))
    elif q < 0.85:
        x0_, x1_, y0_, y1_ = rr.uniform(0.2, 0.34), rr.uniform(0.62, 0.8), rr.uniform(0.08, 0.2), rr.uniform(0.4, 0.5)
        for a_ in ((x0_, y0_, x1_, y0_), (x0_, y1_, x1_, y1_), (x0_, y1_, x0_, y0_), (x1_, y1_, x1_, y0_)): m = np.maximum(m, seg(*a_, 0.045))
    for _ in range(rr.choice([0, 1, 2])):
        dx_, dy_ = rr.uniform(0.15, 0.85), rr.uniform(0.15, 0.9); m = np.maximum(m, seg(dx_, dy_, dx_ + 0.05, dy_ - 0.07, 0.05))
    return m
def decal(p):
    """畫在烘好的表面上的東西：看板的墨字、暖簾的紋、簾子的竹條。以倍率疊上去，保留烘焙的光影"""
    px = PX[p['atlas']]; x0, y0, w, h = p['rect']; mk = p['mark']; rr = random.Random(mk['seed']); k = mk['kind']
    uu, vv = np.meshgrid((np.arange(w) + 0.5) / w, (np.arange(h) + 0.5) / h)
    m = np.zeros_like(uu); g = mk.get('gain', 0.15)
    tm = text_mask(mk.get('text'), int(w * 0.8), int(h * 0.86)) if k == 'sign' else None
    if tm is not None:   # 真的字：直書，置中
        ox, oy = (w - tm.shape[1]) // 2, (h - tm.shape[0]) // 2; m[oy:oy + tm.shape[0], ox:ox + tm.shape[1]] = tm
    elif k == 'sign':
        n = mk.get('n', 2)
        for i in range(n):
            ch = 0.84 / n; cy0 = 0.08 + ch * (n - 1 - i)
            gx, gy = (uu - 0.16) / 0.68, (vv - cy0 - ch * 0.06) / (ch * 0.88)
            m = np.maximum(m, glyph(gx, gy, rr) * ((gx >= -0.05) & (gx <= 1.05) & (gy >= -0.05) & (gy <= 1.05)))
    elif k == 'crest':   # 丸に○○：一個圈，裡面一個簡單的圖形
        wm, hm = mk['wm'], mk['hm']; xm, ym = (uu - 0.5) * wm, (vv - 0.56) * hm; rr_ = np.hypot(xm, ym); R_ = min(wm, hm) * 0.3
        m = sstep(R_ * 0.2, R_ * 0.13, np.abs(rr_ - R_ * 0.9))
        q = rr.random()
        if q < 0.35: m = np.maximum(m, sstep(R_ * 0.5, R_ * 0.42, rr_) * sstep(R_ * 0.1, R_ * 0.17, np.abs(xm)))                 # 左右兩瓣
        elif q < 0.7:
            for a_ in (0.0, 2.094, 4.189): m = np.maximum(m, sstep(R_ * 0.3, R_ * 0.23, np.hypot(xm - R_ * 0.36 * math.sin(a_), ym - R_ * 0.36 * math.cos(a_))))   # 三顆圓
        else: m = np.maximum(m, sstep(R_ * 0.16, R_ * 0.1, np.abs(ym)) * (np.abs(xm) < R_ * 0.55) + sstep(R_ * 0.16, R_ * 0.1, np.abs(xm)) * (np.abs(ym) < R_ * 0.55))   # 十字
        m = np.clip(m, 0, 1)
    elif k == 'slats':   # 竹簾：一根根橫的細竹、幾道直的編繩
        wm, hm = mk['wm'], mk['hm']
        m = 0.55 * (((vv * hm / 0.019) % 1.0) < 0.3)
        for uc in (0.12, 0.5, 0.88): m = np.maximum(m, 0.8 * (np.abs(uu - uc) * wm < 0.006))
    elif k == 'strips':  # 犬矢來：一根根直的竹片、兩道橫的綁繩
        n = mk.get('n', 20); fr = np.abs((uu * n) % 1.0 - 0.5)
        m = np.maximum(0.9 * (fr > 0.36), 0.5 * ((np.abs(vv - 0.3) < 0.012) | (np.abs(vv - 0.78) < 0.012)))
        px[y0:y0 + h, x0:x0 + w] *= (0.86 + 0.28 * np.sin(np.floor(uu * n) * 12.9898) ** 2)[..., None].astype(np.float32)   # 每片竹子的色差
    elif k == 'ribs':    # 沒點的提燈：紙色上的骨圈
        m = 0.5 + 0.5 * np.cos(vv * math.pi * 30); g = 0.86
    px[y0:y0 + h, x0:x0 + w] *= (1 + m * (g - 1))[..., None].astype(np.float32)
def washi_absorption(u, v):
    """Pigment and folded fibres attenuate both emitted and reflected light."""
    du = lambda a: (a + .5) % 1.0 - .5
    x, y = du(u-.790)/.091, (v-.575)/.17
    aa = .028
    hull = (1.0-sstep(.09,.09+aa,np.abs(y+.25-.29*x*x))) * (1-sstep(.64,.96,np.abs(x)))
    mast = (1.0-sstep(.065,.065+aa,np.abs(x+.18-.29*y))) * sstep(-.10,.02,y) * (1-sstep(.74,.89,y))
    sail = (1.0-sstep(.065,.065+aa,np.abs(y-.62+.96*(x+.06)))) * sstep(-.14,-.06,x) * (1-sstep(.36,.48,x))
    wake = (1.0-sstep(.055,.055+aa,np.abs(y+.62+.11*np.sin(3*x)))) * (1-sstep(.48,.71,np.abs(x+.14)))
    ink = np.maximum.reduce([hull,mast,sail,wake])
    lap = du(u - (.694+.006*np.sin(7*v)+.002*np.sin(31*v)))
    folded = sstep(-.006,.002,lap) * (1-sstep(.033,.041,lap))
    return (1-.32*folded[...,None]) * (1-ink[...,None]*np.array([.967,.964,.947]))

def paint(p):
    px = PX[p['atlas']]
    x0, y0, w, h = p['rect']; e = p['emis']; rr = random.Random(e['seed'])
    m = 2   # 小於面片間距，免得燈色滲到隔壁的面片
    xa, xb, ya, yb = max(x0 - m, 0), min(x0 + w + m, ATLAS), max(y0 - m, 0), min(y0 + h + m, ATLAS)
    uu, vv = np.meshgrid((np.arange(xa, xb) + 0.5 - x0) / w, (np.arange(ya, yb) + 0.5 - y0) / h)
    k = e['kind']; wm, hm = e.get('wm', w / max(h, 1)), e.get('hm', 1.0)
    core, mid, edge = [np.array(c) for c in RAMPS['red' if k == 'chochin' else 'c' if k == 'chochin_cream' else e.get('var', 'b')]]
    if k == 'ember':   # 炭火：暗紅的炭塊間幾點亮橘
        g_ = np.sin(uu * 23 + 1.3) * np.sin(vv * 19 + 0.4) * 0.5 + 0.5; rim = sstep(1.0, 0.75, np.hypot(uu - 0.5, vv - 0.5) * 2)
        col = np.array([0.16, 0.035, 0.02]) + np.array([0.84, 0.42, 0.1]) * (sstep(0.55, 0.85, g_) * rim)[..., None]
        px[ya:yb, xa:xb] = np.clip(col * rim[..., None] + np.array([0.02, 0.012, 0.01]), 0, 1); return
    if k == 'chochin_washi':   # 鏡頭船的紙燈：米白的和紙，燭火在中段偏下是一團亮芯，往上下口收暗；骨圈是一圈圈細暗線
        gn = e.get('gain', 1.0); u0 = e.get('u0', 0.5); core, mid, edge = [np.array(c) for c in RAMPS['washi']]
        if e.get('flat'): px[ya:yb, xa:xb] = np.clip(core * e['flat'] * gn, 0, 1); return
        # An overlapping sheet is thick enough to read at the final phone size.
        def wrap(u):
            return (u + .5) % 1.0 - .5
        angle = math.tau * uu
        front = e['u0']
        wick = np.exp(-.5 * ((wrap(uu - front) / .124) ** 2 + ((vv - .39) / .15) ** 2))
        field = np.exp(-((vv - .46) / .48) ** 2) * (.39 + .13 * np.cos(angle - front * math.tau))
        light = np.clip(field + .52 * wick, 0, 1)[..., None]
        col = np.where(light > .62, mid + (core-mid)*(light-.62)/.38, edge + (mid-edge)*light/.62)
        rib_pos = washi_hoops(uu, vv, e['ribs'])
        dist = np.abs(wrap(rib_pos))
        hoop = np.exp(-(dist / .103) ** 2)
        lap = wrap(uu - (.699 + .007 * np.sin(7 * vv) + .002 * np.sin(31 * vv)))
        overlap = sstep(-.005, .002, lap) * (1.0 - sstep(.027, .032, lap))
        # Sparse long kozo fibres cross a larger, uneven pulp formation.
        cloud = np.sin(3*angle + 2.0*np.sin(7*vv)) * np.sin(13*vv + .7*np.sin(2*angle))
        fibres = np.zeros_like(uu)
        for _ in range(95):
            u, v = rr.random(), rr.random()
            dy = (vv-v) / rr.uniform(.022,.082)
            dx = (wrap(uu-u) - dy*rr.uniform(-.012,.012)) / rr.uniform(.0015,.0048)
            fibres += np.exp(-dx*dx-dy*dy) * rr.uniform(.07,.25)
        col *= (1.0 + .105*cloud - .29*overlap - .3*hoop - np.minimum(.32,fibres))[..., None]
        rim = .32*sstep(.83,1.,vv) + .28*sstep(.15,0.,vv)
        px[ya:yb,xa:xb] = np.clip(col*gn*(1.0-rim[...,None]),0,1); return
    if k in ('chochin', 'chochin_cream'):   # 提燈：燭火在中下段，往上下收暗；細細的骨圈、紙的接縫；有的寫一個字
        gn = e.get('gain', 1.0); u0 = e.get('u0', rr.random())
        f = np.clip(1.05 - ((vv - 0.38) / 0.47) ** 2 * 1.3, 0.0, 1.0) ** 1.35
        f = f * (0.86 + 0.14 * np.cos((uu - u0) * 2 * math.pi))                            # 燭火不在正中，一側略亮
        f = np.clip(f * (0.74 + 0.42 * np.exp(-((vv - 0.36) / 0.21) ** 2)), 0, 1)             # 燭火那一段是亮芯，往上下口明顯收暗（原本整顆一樣亮）
        f = f[..., None]
        col = np.where(f > 0.6, mid + (core - mid) * (f - 0.6) / 0.4, edge + (mid - edge) * f / 0.6)
        if 'ribs' in e:
            phase = e['seed'] * math.tau
            bend = 0.11 * np.sin(-math.tau * uu + phase + vv * 2.1) * np.sin(math.pi * vv)
            hoop = (0.5 + 0.5 * np.cos(math.tau * (vv * e['ribs'] + bend))) ** 4
            fibres = 0.035 * np.sin(uu * math.tau * 13 + 1.2 * np.sin(vv * 11 + phase))
            col *= (1 - (0.13 + 0.07 * math.sin(phase * 3.1)) * hoop ** 2 + fibres)[..., None]
        else:
            col *= (0.8 + 0.2 * np.cos(vv * math.pi * 22))[..., None]
        seam = np.minimum((uu * 6 + u0 * 6) % 1.0, 1 - (uu * 6 + u0 * 6) % 1.0)
        col = col * (1 - 0.08 * sstep(0.05, 0.015, seam))[..., None]                        # 紙的接縫
        tw_, th_ = int(w * 0.2), int(h * 0.5); tm = text_mask(e.get('text'), tw_, th_) if not e.get('plain') else None
        if tm is not None:   # 朝水路那一面寫一個字
            cx_ = int(round(x0 + u0 * w)); cy_ = int(round(y0 + 0.5 * h)); ys = cy_ - th_ // 2
            for dx_ in range(tw_):
                xx_ = x0 + ((cx_ - tw_ // 2 + dx_ - x0) % w)
                if xa <= xx_ < xb and ys >= ya and ys + th_ <= yb: col[ys - ya:ys - ya + th_, xx_ - xa] *= (1 - 0.82 * tm[:, dx_])[..., None]
        px[ya:yb, xa:xb] = np.clip(col * 0.9 * gn, 0, 1); return
    cx, cy = rr.uniform(0.15, 0.85), rr.uniform(0.2, 0.5)                      # 屋裡的燈不在正中
    d = np.sqrt(((uu - cx) * max(wm / hm, 0.6) * 0.8) ** 2 + (vv - cy) ** 2)
    f = np.clip(1.14 - d * 1.95, 0.0, 1.0)[..., None]                          # 光源附近亮、往四角明顯收暗
    col = np.where(f > 0.5, mid + (core - mid) * (f - 0.5) * 2, edge + (mid - edge) * f * 2)
    col = col * 0.78 * (0.72 + 0.28 * e['gain'])
    if k in ('shoji', 'bars'):
        col = col * (0.7 + 0.3 * sstep(0.2, 0.34, vv))[..., None]                # 下三分之一的腰板較暗
        col = col * (1 - 0.3 * sstep(0.78, 1.0, vv))[..., None]                   # 上緣在簷下的陰影裡
        nx, ny = max(2, round(wm / 0.3)), max(2, round(hm / 0.24))               # 組子：依實際尺寸
        pv = np.array([rr.uniform(0.68, 1.05) for _ in range(nx + 2)])[np.clip((uu * nx).astype(int), 0, nx + 1)]   # 每扇紙門的透光不同
        col = col * pv[..., None]
        dx = np.minimum((uu * nx) % 1.0, 1 - (uu * nx) % 1.0) * (w / nx); dy = np.minimum((vv * ny) % 1.0, 1 - (vv * ny) % 1.0) * (h / ny)
        lw = max(0.7, 0.008 * w / wm)
        col = np.where(((dx < lw) | (dy < lw))[..., None], col * 0.36, col)
        col = col * (0.94 + 0.06 * np.sin(uu * 91 + rr.random() * 9) * np.sin(vv * 67))[..., None]
        col = col * (0.86 + 0.14 * (0.5 + 0.5 * np.sin(uu * wm * 5.1 + rr.random() * 6) * np.sin(vv * hm * 4.3 + rr.random() * 6)))[..., None]   # 舊紙的深淺
        if k == 'shoji' and wm > 0.8 and hm > 0.8:
            xm, ym = uu * wm, vv * hm; q = rr.random(); sh = np.zeros_like(uu)
            if q < 0.2:       # 坐著的人影
                sx = rr.uniform(0.3, 0.7) * wm
                sh = np.maximum(sstep(0.13, 0.09, np.hypot(xm - sx, ym - 0.5)), sstep(1.0, 0.82, np.hypot((xm - sx) / 0.27, (ym - 0.14) / 0.26)))
            elif q < 0.42:    # 花瓶與一枝
                sx = rr.uniform(0.2, 0.8) * wm; dr = rr.choice([-1, 1])
                sh = sstep(1.0, 0.8, np.hypot((xm - sx) / 0.06, (ym - 0.1) / 0.1))
                for t in np.linspace(0, 1, 26):
                    bx_, by_ = sx + dr * (0.05 * t + 0.22 * t * t), 0.18 + 0.5 * t
                    sh = np.maximum(sh, sstep(0.016, 0.006, np.hypot(xm - bx_, ym - by_)))
                    if int(t * 25) % 5 == 4: sh = np.maximum(sh, sstep(0.05, 0.02, np.hypot(xm - bx_ - dr * 0.04, ym - by_ - 0.02)))
            col = col * (1 - 0.5 * sh)[..., None]
    if k == 'andon':   # 行燈：木框與一道橫桟
        fr_ = (np.minimum(uu, 1 - uu) < 0.09) | (np.minimum(vv, 1 - vv) < 0.07) | (np.abs(vv - 0.62) < 0.025)
        col = np.where(fr_[..., None], col * 0.16, col * (0.8 + 0.2 * np.sin(vv * 3.0 + 0.6))[..., None])
    if k == 'bars':
        nb = max(4, round(wm / 0.075))
        col = np.where((((uu * nb) % 1.0) < 0.42)[..., None], col * 0.16, col)
    px[ya:yb, xa:xb] = np.clip(col, 0, 1)

for p in P:
    if p['emis']: paint(p)
    elif p.get('mark') and p['rect'][2] >= 6 and p['rect'][3] >= 6: decal(p)

from PIL import Image
for ai, tag in ((0, 'a'), (1, 'b'), (2, 'c')):
    px = PX[ai]
    srgb = np.where(px <= 0.0031308, px * 12.92, 1.055 * np.power(np.clip(px, 1e-6, 1), 1 / 2.4) - 0.055)
    im = Image.fromarray((np.clip(srgb, 0, 1) * 255 + 0.5).astype(np.uint8)[::-1])  # 上下翻轉成影像座標
    im.save(os.path.join(OUT, 'street-%s-%d.jpg' % (tag, ATLAS)), quality=88, subsampling=0)
    if ATLAS >= 4096:
        im.resize((2048, 2048), Image.LANCZOS).save(os.path.join(OUT, 'street-%s-2048.jpg' % tag), quality=86, subsampling=0)

# ------------------------------------------------------------------ export
import base64
def mesh_json(ob):
    # 精簡格式：位置量化成 Int16（附範圍）、烘焙 UV 為 Uint16、細節 UV 為 Float16；索引不存，由每塊面片的格數在執行時重建
    me = ob.data; n = len(me.vertices)
    co = np.empty(n * 3, dtype=np.float32); me.vertices.foreach_get('co', co); co = co.reshape(n, 3)
    pos = np.stack([co[:, 0], co[:, 2], -co[:, 1]], axis=1)                 # Blender Z-up → three Y-up
    vi = np.zeros(len(me.loops), dtype=np.int32); me.loops.foreach_get('vertex_index', vi)
    luv = np.empty(len(me.loops) * 2, dtype=np.float32); me.uv_layers[0].data.foreach_get('uv', luv)
    uv = np.zeros((n, 2), dtype=np.float32); uv[vi] = luv.reshape(-1, 2); uv[:, 1] = 1.0 - uv[:, 1]   # 影像座標（flipY=false）
    lo = pos.min(axis=0); span = np.maximum(pos.max(axis=0) - lo, 1e-6)
    qpos = np.round((pos - lo) / span * 65535 - 32768).astype(np.int16)
    quv = np.round(np.clip(uv, 0, 1) * 65535).astype(np.uint16)
    b = lambda a, t: base64.b64encode(np.ascontiguousarray(a, dtype=t).tobytes()).decode()
    l = ob.location; x2, c2, g2 = OBJX[ob.name]
    return dict(name=ob.name, atlas=OB_ATLAS[ob.name], position=[l[0], l[2], -l[1]], min=[float(v) for v in lo], span=[float(v) for v in span],
                pos=b(qpos, np.int16), uv=b(quv, np.uint16), uv2=b(x2, np.float16), cls=b(c2, np.uint8), grids=b(g2, np.uint8))
with open(os.path.join(OUT, 'street.json'), 'w') as f:
    json.dump(dict(meshes=[mesh_json(o) for o in obs]), f, separators=(',', ':'))
bow = bw((0, 0, -BL / 2 * 0.8)); stern = bw((0, 0, BL / 2 * 0.8))
for c, size, gain in LAMPS: GLOWS.append([c[0], c[1], c[2], size, gain])
data = dict(willow=[[round(v, 3) for v in a_] for a_ in WILLOW], kettle=[round(v, 3) for v in KETTLE], prowLamp=[round(v, 3) for v in PROW_LAMP], glows=[[round(float(v), 3) for v in g] for g in GLOWS], boat=dict(pos=BOAT_POS, yaw=BOAT_YAW, bow=[round(float(v), 3) for v in bow], stern=[round(float(v), 3) for v in stern]),
            texelPerMeter=DENS, samples=SPP)
with open(os.path.join(DATA_DIR, 'street-data.js'), 'w') as f:
    f.write('// 由 blender/build_street.py 產生\nexport const STREET = ' + json.dumps(data, separators=(',', ':')) + ';\n')
print('done', round(time.time() - T0, 1), 's', os.path.getsize(os.path.join(OUT, 'street.json')) // 1024, 'KB json')
