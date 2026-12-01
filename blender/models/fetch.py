#!/usr/bin/env python3
"""下載離線算圖用的掃描模型與材質（Poly Haven，CC0，經 GitHub 鏡像 zuujis-cc0，鎖定 commit）。
用法：python3 blender/models/fetch.py
模型放到 blender/models/cache/<名稱>/（glTF），材質放到 blender/textures/cache/tex/<名稱>/（與 ambientCG 的檔名規則相同）。
只在離線算圖時用，網頁不載入這些檔案。"""
import os, sys, json, urllib.request
RAW = 'https://raw.githubusercontent.com/zuujis-cc0/'
SHA = {
    "polyhaven-models-containers-and-storage": "d5b900ef8a16297616e54fd936b0c04f0c196027",
    "polyhaven-models-decor-and-art": "8866727e5d1805b3d20bda7e35baee72dd71f079",
    "polyhaven-models-food-and-kitchen": "c757b6c7e9d7e62dfd7d4bfb7f5f03fe198cace0",
    "polyhaven-models-furniture": "0690e2bccd36ce8182c2407966d357f056661804",
    "polyhaven-models-lighting": "143a8c762561dbaef8277be489ae048106150f66",
    "polyhaven-models-nature": "a0af8f0b684e532dc7ebbbbf7438c68f9cbc772f",
    "polyhaven-models-nature-2": "7de8424ff49fe79da040f26a7305e86ac846ab2e",
    "polyhaven-models-nature-3": "8f8715a856da80d4fe083896c1a3ee4dabf52a99",
    "polyhaven-models-nature-5": "b5896b2bfeb022f27a6215a72e7452505dc95fea",
    "polyhaven-models-tools-and-equipment": "5e7047e3ba19828364411a458e3486ddf952d50c",
    "polyhaven-textures-brick-and-block-2": "013b5fb83ffbd348e47fc11a0f5b272fee5a1bf8",
    "polyhaven-textures-stone-2": "58b6d0dc907e4e5f137801a59c2a12709a56b99d",
    "polyhaven-textures-stone-4": "76baa16421e3102fbd8a4c0009d9a569205a81f9",
    "polyhaven-textures-wood": "f05c7edfe1f7c7a88ede052ad82093f87498b760",
    "polyhaven-textures-wood-2": "a6394e320168c8dc6dd5b69386483dc3645e7da5",
    "polyhaven-textures-wood-3": "208f39d27b7abf79417849e0a599b229f82e6198",
    "polyhaven-textures-wood-4": "dfaba436304d13c09172e7246c6e05480a50bee9"
}
MODELS = {
    "island_tree_01": (
        "polyhaven-models-nature-2",
        "2k"
    ),
    "island_tree_02": (
        "polyhaven-models-nature-2",
        "2k"
    ),
    "wine_barrel_01": (
        "polyhaven-models-containers-and-storage",
        "1k"
    ),
    "wooden_bucket_01": (
        "polyhaven-models-containers-and-storage",
        "1k"
    ),
    "wooden_bucket_02": (
        "polyhaven-models-containers-and-storage",
        "1k"
    ),
    "wooden_crate_01": (
        "polyhaven-models-containers-and-storage",
        "1k"
    ),
    "wicker_basket_01": (
        "polyhaven-models-containers-and-storage",
        "1k"
    ),
    "wicker_basket_02": (
        "polyhaven-models-containers-and-storage",
        "1k"
    ),
    "planter_box_01": (
        "polyhaven-models-containers-and-storage",
        "1k"
    ),
    "fern_02": (
        "polyhaven-models-nature",
        "1k"
    ),
    "potted_plant_01": (
        "polyhaven-models-nature-5",
        "1k"
    ),
    "potted_plant_02": (
        "polyhaven-models-nature-5",
        "1k"
    ),
    "watering_can_metal_01": (
        "polyhaven-models-tools-and-equipment",
        "1k"
    ),
    "planter_pot_clay": (
        "polyhaven-models-decor-and-art",
        "1k"
    ),
    "shrub_03": (
        "polyhaven-models-nature-5",
        "1k"
    ),
    "wooden_ladder": (
        "polyhaven-models-tools-and-equipment",
        "1k"
    ),
    "wooden_broom": (
        "polyhaven-models-tools-and-equipment",
        "1k"
    ),
    "painted_wooden_bench": (
        "polyhaven-models-furniture",
        "1k"
    ),
    "wooden_lantern_01": (
        "polyhaven-models-lighting",
        "1k"
    ),
    "folding_wooden_stool": (
        "polyhaven-models-furniture",
        "1k"
    ),
    "weed_plant_02": (
        "polyhaven-models-nature-5",
        "1k"
    ),
    "nettle_plant": (
        "polyhaven-models-nature-3",
        "1k"
    ),
    "grass_medium_01": (
        "polyhaven-models-nature-2",
        "1k"
    ),
    "dandelion_01": (
        "polyhaven-models-nature",
        "1k"
    ),
    "tea_set_01": (
        "polyhaven-models-food-and-kitchen",
        "1k"
    )
}   # 名稱: (鏡像 repo, 貼圖解析度)
TEXTURES = {
    "japanese_stone_wall": "polyhaven-textures-brick-and-block-2",
    "stone_wall_04": "polyhaven-textures-stone-4",
    "mossy_cobblestone": "polyhaven-textures-stone-2",
    "weathered_planks": "polyhaven-textures-wood-3",
    "old_planks_02": "polyhaven-textures-wood-2",
    "black_painted_planks": "polyhaven-textures-wood",
    "weathered_brown_planks": "polyhaven-textures-wood-3",
    "wood_planks_dirt": "polyhaven-textures-wood-4",
    "japanese_cedar_bark": "polyhaven-textures-wood-2"
}
HERE = os.path.dirname(os.path.abspath(__file__)); MOUT = os.path.join(HERE, 'cache'); TOUT = os.path.join(HERE, '..', 'textures', 'cache', 'tex')
def get(url, out):
    if os.path.exists(out) and os.path.getsize(out) > 200: return
    os.makedirs(os.path.dirname(out), exist_ok=True); print(' ', os.path.relpath(out, HERE)); urllib.request.urlretrieve(url, out)
_man = {}
def manifest(repo):
    if repo not in _man:
        t = urllib.request.urlopen(RAW + repo + '/' + SHA[repo] + '/MANIFEST.tsv').read().decode()
        _man[repo] = [l.split('\t')[0] for l in t.split('\n')[1:] if l]
    return _man[repo]
for name, (repo, res) in MODELS.items():
    for p in manifest(repo):
        if p.startswith('%s/%s/' % (name, res)): get(RAW + repo + '/' + SHA[repo] + '/' + p, os.path.join(MOUT, name, p.split('/', 2)[2]))
for name, repo in TEXTURES.items():
    for a, b in (('diff', 'Color'), ('rough', 'Roughness'), ('nor_gl', 'NormalGL'), ('disp', 'Displacement')):
        get(RAW + repo + '/' + SHA[repo] + '/%s/2k/%s_%s_2k.jpg' % (name, name, a), os.path.join(TOUT, name, '%s_%s.jpg' % (name, b)))
print('done')
