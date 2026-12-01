# 掃描模型與材質的來源

全部來自 [Poly Haven](https://polyhaven.com)，授權 CC0 1.0（公眾領域，可商用、不需標示）。
這裡經由 GitHub 鏡像 `zuujis-cc0/polyhaven-*` 下載並鎖定 commit（見 `fetch.py`）；原始檔與更高解析度在 polyhaven.com。

**模型（glTF）**：island_tree_01、island_tree_02、wine_barrel_01、wooden_bucket_01、wooden_bucket_02、wooden_crate_01、wicker_basket_01、wicker_basket_02、planter_box_01、fern_02、potted_plant_01、potted_plant_02、watering_can_metal_01、planter_pot_clay、shrub_03、wooden_ladder、wooden_broom、painted_wooden_bench、wooden_lantern_01、folding_wooden_stool、weed_plant_02、nettle_plant、grass_medium_01、dandelion_01、tea_set_01

**材質（2K）**：japanese_stone_wall、stone_wall_04、mossy_cobblestone、weathered_planks、old_planks_02、black_painted_planks、weathered_brown_planks、wood_planks_dirt、japanese_cedar_bark

只在離線算圖（`blender/render_plates.py`、`blender/dress.py`）時使用，網頁不載入這些檔案；`cache/` 不隨專案散布，執行 `python3 blender/models/fetch.py` 取得。
