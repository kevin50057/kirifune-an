#!/usr/bin/env python3
"""下載離線算圖用的掃描材質與天空（ambientCG，CC0 1.0，經 GitHub 鏡像 zuujis-cc0，鎖定 commit）。
用法：python3 blender/textures/fetch.py [目的資料夾，預設 blender/textures/cache]
之後算圖時設 TEX_DIR=<目的資料夾>/tex（天空在 <目的資料夾>/hdri/Day027.exr）。只在離線算圖時用，網頁不載入這些檔案。"""
import os, sys, urllib.request
RAW = 'https://raw.githubusercontent.com/zuujis-cc0/'
MAPS = ('Color', 'Roughness', 'NormalGL')
ASSETS = {
    'LeafSet013': ('ambientcg-atlases', '1e7b01d26d85826f562a70e8de57afcf7142a4fb'),
    'Bark001': ('ambientcg-materials-bark', '0d3e299eb2fe563a83a94cd5cc3fb0a43e0a8dd0'),
    'PaintedPlaster011': ('ambientcg-materials-painted-plaster', 'bb2de33f7c1f1c6ef99db3403e956233f9176754'),
    'PaintedPlaster012': ('ambientcg-materials-painted-plaster', 'bb2de33f7c1f1c6ef99db3403e956233f9176754'),
    'PaintedPlaster017': ('ambientcg-materials-painted-plaster', 'bb2de33f7c1f1c6ef99db3403e956233f9176754'),
    'PavingStones002': ('ambientcg-materials-paving-stones', 'da62ac0b2a4186f7498a96b3d510bdbad06cb685'),
    'Planks024A': ('ambientcg-materials-planks-2', '1e8ec28fdff7a8f7dd9b4096f486251c2268edda'),
    'Planks025A': ('ambientcg-materials-planks-2', '1e8ec28fdff7a8f7dd9b4096f486251c2268edda'),
    'Planks027B': ('ambientcg-materials-planks-2', '1e8ec28fdff7a8f7dd9b4096f486251c2268edda'),
    'Rock002': ('ambientcg-materials-rock', '0e7d720233d02bc13228acd2a88e401654b6899a'),
    'Rock020': ('ambientcg-materials-rock', '0e7d720233d02bc13228acd2a88e401654b6899a'),
    'Rock031': ('ambientcg-materials-rock-2', 'efd99f3196da3a8edf0511ab3c91033465ec30be'),
    'Rock032': ('ambientcg-materials-rock-2', 'efd99f3196da3a8edf0511ab3c91033465ec30be'),
    'RoofingTiles013A': ('ambientcg-materials-roofing-tiles', 'ba81f654dd32b1537b5f3c6263ce1d081c9b9ea5'),
    'Wood016': ('ambientcg-materials-wood', '570ac46375400284215a535b863f34044aa6acde'),
    'Wood028': ('ambientcg-materials-wood', '570ac46375400284215a535b863f34044aa6acde'),
}
HDRI = ('ambientcg-hdris', 'f5b7b65d61ac3462172eb919a5b8ca596f638e4a', 'DayEnvironmentHDRI027/2K/DayEnvironmentHDRI027_2K_HDR.exr')
out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), 'cache')
def get(url, path):
    if os.path.exists(path) and os.path.getsize(path) > 10000: return
    os.makedirs(os.path.dirname(path), exist_ok=True); print(path); urllib.request.urlretrieve(url, path)
for a, (repo, sha) in ASSETS.items():
    for m in MAPS + (('Opacity',) if a.startswith('LeafSet') else ()):
        get(f'{RAW}{repo}/{sha}/{a}/2K-JPG/{a}_2K-JPG_{m}.jpg', os.path.join(out, 'tex', a, f'{a}_{m}.jpg'))
get(f'{RAW}{HDRI[0]}/{HDRI[1]}/{HDRI[2]}', os.path.join(out, 'hdri', 'Day027.exr'))
print('done')
