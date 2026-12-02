# 場景佈置：把 Poly Haven 的掃描模型（CC0）放進街景。由 render_plates.py 在材質與石牆建好之後 exec（共用它的全域）
rd = random.Random(2718); HP = math.pi / 2
# ---- 樹：掃描的老樹取代自製的柳樹（左岸近處一棵、左岸中段一棵、右岸橋頭一棵）
put('island_tree_01', (-3.2, Y0 - 0.03, 0.9), yaw=2.2, scale=1.12, origin='model', solid=True)
put('island_tree_01', (3.25, Y0 - 0.03, -23.6), yaw=3.7, scale=1.04, origin='model', solid=True)   # 原本那棵的樹幹太光滑，像一根管子
put('island_tree_01', (-3.25, Y0 - 0.03, -15.5), yaw=5.1, scale=0.92, origin='model', solid=True)

# ---- 門前：每一格擺一組不同的東西
occ = {-1: [0.9, -15.5], 1: [-23.6]}
for p in P:
    c = np.array(p['pts'], dtype=float).mean(0); sd = 1 if c[0] > 0 else -1
    if FX - 0.95 < abs(c[0]) < FX + 0.05 and Y0 - 0.05 < c[1] < Y0 + 1.1 and p['mat'] in ('felt', 'pot', 'glow_lantern', 'door', 'noren_indigo', 'noren_peach', 'noren_mauve', 'noren_cream'): occ[sd].append(float(c[2]))
def free(sd, z, r=0.8):
    if sd > 0 and NZ0 - 1.2 < z < NZ1 + 1.2: return False
    if -32.5 < z < -27.5: return False
    return all(abs(z - o) > r for o in occ[sd])
def at(sd, depth, z, dy=0.0): return (sd * (FX - depth), Y0 + dy, z)
def g_barrels(sd, z):
    put('wine_barrel_01', at(sd, 0.42, z - 0.33), yaw=rd.uniform(0, 6.28), scale=0.78); put('wine_barrel_01', at(sd, 0.4, z + 0.33), yaw=rd.uniform(0, 6.28), scale=0.78)
    if rd.random() < 0.6: put('wooden_bucket_01', at(sd, 0.85, z + rd.uniform(-0.2, 0.2)), yaw=rd.uniform(0, 6.28))
def g_crates(sd, z):
    put('wooden_crate_01', at(sd, 0.38, z), yaw=HP + rd.uniform(-0.1, 0.1)); put('wooden_crate_01', at(sd, 0.38, z, 0.355), yaw=HP + rd.uniform(-0.25, 0.25), scale=0.92)
    put('wicker_basket_02', at(sd, 0.4, z + 0.72), yaw=rd.uniform(0, 6.28), scale=1.5)
def g_plants(sd, z):
    put('planter_box_01', at(sd, 0.36, z), yaw=HP)
    for k in range(3): put('fern_02', at(sd, 0.36, z - 0.28 + 0.28 * k, 0.36), yaw=rd.uniform(0, 6.28), scale=rd.uniform(0.45, 0.6), parts=[rd.choice(sorted(load_model('fern_02')))])
    put('potted_plant_02', at(sd, 0.42, z + 0.95), yaw=rd.uniform(0, 6.28), scale=0.8)
    if rd.random() < 0.7: put('watering_can_metal_01', at(sd, 0.75, z - 0.75), yaw=rd.uniform(0, 6.28))
def g_tall(sd, z):
    put('potted_plant_01', at(sd, 0.4, z), yaw=rd.uniform(0, 6.28), scale=0.95); put('planter_pot_clay', at(sd, 0.42, z + 0.55), yaw=rd.uniform(0, 6.28), scale=1.3)
    put('shrub_03', at(sd, 0.42, z + 0.55, 0.2), yaw=rd.uniform(0, 6.28), scale=0.7, parts=[rd.choice(sorted(load_model('shrub_03')))])
def g_ladder(sd, z):
    put('wooden_ladder', at(sd, 0.45, z), yaw=-sd * HP + rd.uniform(-0.15, 0.15)); put('wooden_broom', at(sd, 0.2, z + 0.75, 0.1), yaw=-sd * HP, tilt=(0.0, sd * 0.14))
def g_bench(sd, z):
    put('wooden_crate_01', at(sd, 0.36, z), yaw=HP); put('wicker_basket_01', at(sd, 0.36, z + 0.05, 0.355), yaw=rd.uniform(0, 6.28))
    if rd.random() < 0.6: put('wooden_lantern_01', at(sd, 0.4, z - 0.85), yaw=rd.uniform(0, 6.28))
def g_tub(sd, z):
    put('wooden_bucket_02', at(sd, 0.45, z), yaw=rd.uniform(0, 6.28)); put('folding_wooden_stool', at(sd, 0.45, z + 0.75), yaw=rd.uniform(0, 6.28), scale=0.85)
    put('wooden_bucket_01', at(sd, 0.4, z - 0.6), yaw=rd.uniform(0, 6.28))
kinds = [g_barrels, g_crates, g_plants, g_tall, g_ladder, g_bench, g_tub, g_plants]; nprop = 0
for sd in (-1, 1):
    z = 5.4 - rd.uniform(0, 1.2); last = None
    while z > -27.0:
        if free(sd, z):
            k = rd.choice([q for q in kinds if q is not last]); k(sd, z); last = k; occ[sd].append(z); nprop += 1
        z -= rd.uniform(2.2, 4.2)

# ---- 石牆上：石縫裡長出來的蕨與草（朝運河斜斜伸出去），貼水處多、往上少
ferns = sorted(load_model('fern_02')); weeds = sorted(load_model('weed_plant_02')); nett = sorted(load_model('nettle_plant')); nwall = 0
for sd in (-1, 1):
    z = 7.0
    while z > -34.0:
        z -= rd.uniform(0.5, 2.6)
        if sd > 0 and NZ0 - 0.3 < z < NZ1 + 0.3: continue
        y = 0.12 + 0.75 * rd.random() ** 1.8; kind = rd.random()
        nm_, part, sc_ = ('fern_02', rd.choice(ferns), rd.uniform(0.28, 0.5)) if kind < 0.6 else ('weed_plant_02', rd.choice(weeds), rd.uniform(0.7, 1.1)) if kind < 0.85 else ('nettle_plant', rd.choice(nett), rd.uniform(0.6, 0.9))
        put(nm_, (sd * (CANAL - 0.035), y, z), yaw=rd.uniform(-0.5, 0.5), scale=sc_, parts=[part], tilt=(rd.uniform(-0.25, 0.25), -sd * rd.uniform(0.9, 1.25))); nwall += 1
    # 壓頂石的縫與欄杆柱腳：幾叢雜草
    z = 7.0
    while z > -27.0:
        z -= rd.uniform(0.8, 3.2)
        if sd > 0 and NZ0 - 0.5 < z < NZ1 + 0.5: continue
        nm_, part = rd.choice((('weed_plant_02', rd.choice(weeds)), ('grass_medium_01', rd.choice(sorted(load_model('grass_medium_01')))), ('dandelion_01', rd.choice(sorted(load_model('dandelion_01'))))))
        put(nm_, (sd * (CANAL + rd.uniform(0.05, 0.3)), Y0, z), yaw=rd.uniform(0, 6.28), scale=rd.uniform(0.5, 0.9), parts=[part]); nwall += 1

# ---- 屋形船上：真的茶具、靠墊、提燈、水桶與竹籃
if BOATK:
    ty, tz, zA, zM, zB = (BOATK[k] for k in ('ty', 'tz', 'zA', 'zM', 'zB')); by = -BOAT_YAW
    put('tea_set_01', tuple(bw((0.0, ty + 0.266, tz))), yaw=by + HP, scale=0.42)
    put('wooden_lantern_01', tuple(bw((0.3, ty + 0.01, zB + 0.25))), yaw=by + 0.4)
    put('wooden_bucket_01', tuple(bw((-0.28, ty + 0.01, zB + 0.1))), yaw=by + 1.1, scale=0.85)
    put('wicker_basket_01', tuple(bw((0.26, ty + 0.01, zA + 0.75))), yaw=by + 0.2)
print('dress: occupied', {k: len(v) for k, v in occ.items()})
print('dress: props', nprop, 'wall plants', nwall, 'objects', len(bpy.data.objects))

# This crown projects into the water's reflection behind the opening in the stone arch.
put('island_tree_01', (2.76, Y0 - 0.12, -41.8), yaw=0.20, tilt=(0.08, -0.39), scale=1.12, origin='model', solid=True)

# The left-bank crown crosses the reflected sky above the bend.
put('island_tree_01', (-2.88, Y0-.08, -47.5), yaw=.8, tilt=(.07,.42), scale=1.26, origin='model', solid=True)

# The left-bank crown breaks the sky reflected through the stone arch.
put('island_tree_01', (-2.98, Y0-.08, -39.5), yaw=-0.42, tilt=(.07,0.38), scale=1.14, origin='model', solid=True)
