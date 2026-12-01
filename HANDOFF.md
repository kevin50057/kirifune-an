# Handoff

目標：霧舟庵 Kirifune-an 單頁網站。兩份評分（Fable 5.2、Opus 5.5 各評一次）都要高：

- 真實感：`tools/review-prompt.txt`（只看靜態截圖，95 分以上的定義是「仔細看也分不出是照片」）
- 技術展示：`tools/review-prompt-showcase.txt`（互動、即時效果、效能證據、完成度）

專案說明與啟動在 `README.md`，逐輪紀錄在 `tools/PLAN-B.md`。

## 現況（2026-12-01，第 17 輪之後）

逐輪分數（Fable／Opus）：

| 輪 | 真實感 | 技術展示 | 這一輪做了什麼 |
|---|---|---|---|
| 13 | 77／78 | 82／81 | 分層打光、拆解面板、下雨、螢火蟲 |
| 14 | 82／82 | 82／83 | 霧改用平滑的距離圖（不再一階一階） |
| 15 | 81／82 | 82／82 | 倒影不比天亮、雨圈、底圖｜成品分界線、拿掉船頭 |
| 16 | 80／80 | 82／85 | 修深夜的黑水、RTX 3070 實測 60 fps（四倍像素也是） |
| 17 | 77／82 | 83／83 | 兩站之間改成 0.28 秒定時交接 |
| 18 | （見 PLAN-B） | （見 PLAN-B） | 底圖全部重算：日出順著水路照、護岸石牆、距離圖加倍 |

結論：網頁端（`src/`）再調已經推不動分數，五輪都在同一個區間。剩下的扣分全在底圖（模型與材質）和實測數據。

- `assets/plates/` 是第 18 輪重算的那一批（28 站，每站四層光）：護岸石牆改過、日出的太陽順著水路照（`SUN_EL=15 SUN_AZ=5`，腳本的預設值）、距離圖 480 格寬（`GRIDX=2`，預設值）。`src/plates.js` 的 `TOD_KEYS` 日出權重（0.45／1.3）是配這一批的。
- 實體 GPU 只有一台 Windows＋RTX 3070 的數據，見 `tools/FACTS.md`。

## 真實感再往上：用有顯卡的機器重算

這個專案是在 2 核 CPU、約 6 GB 記憶體的環境算的：48 取樣、桌面 1728×1080，一張 12 分鐘。
評審扣分最重的幾項（暗部降噪後一塊一塊、高密度螢幕上底圖是放大的）只能靠算力解決。

```bash
pip install bpy pillow numpy
python3 blender/textures/fetch.py
python3 blender/models/fetch.py
python3 tools/render_all.py --gpu OPTIX --scale 2 --spp 512     # 沒有 NVIDIA 顯卡就換 CUDA / HIP / METAL / ONEAPI
```

- 輸出直接進 `assets/plates/`；已經有的站會跳過，要整組重算先把舊檔移走。
- 網頁端不用改：底圖解析度由檔案本身決定。兩倍解析度時每站的檔案大約是現在的三到四倍。
- `--gpu` 這條路沒有實測過（寫的環境沒有顯卡）。失敗時腳本會印出原因並退回 CPU。
- 算完跑 `python3 tests/flow.py` 確認桌面、390px、減少動態三種情況的預約流程。

## 評審常年扣分的地方

水面像被抹開的鏡子、屋形船的構造、拱橋倒影成一塊亮菱形、提燈與窗太一致、橋的石砌、運河盡頭像階梯、天空看不出雲的結構。
其中模型相關的幾項已經改在 `blender/build_street.py`，重算之後要再送評一次才知道有沒有用。

## 工具

- `tools/plates.sh`、`tools/render_all.sh`：原本在 Linux 上用的算圖腳本（路徑寫死，參考用）；跨平台請用 `tools/render_all.py`。
- `tools/relight_preview.py`：離線把四層光合成幾個時段對照。
- `tools/lt.py`、`pl.py`、`cam.py`、`review_shots.py`：Playwright 截圖腳本（路徑寫死在 `/home/claude/tools`，參考用）。
