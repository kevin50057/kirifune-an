# Handoff

目標：霧舟庵 Kirifune-an 單頁網站。兩份評分（Fable 5.2、Opus 5.5 各評一次）都要高：

- 真實感：`tools/review-prompt.txt`（只看靜態截圖，95 分以上的定義是「仔細看也分不出是照片」）
- 技術展示：`tools/review-prompt-showcase.txt`（互動、即時效果、效能證據、完成度）

專案說明與啟動在 `README.md`，逐輪紀錄在 `tools/PLAN-B.md`。

## 現況（2026-12-01）

- 網頁端已完成：分層打光（深夜到日出的滑桿、隨捲動天亮）、拆解面板、水面的皺紋與落葉、畫質自動調節。
- `blender/` 的模型已改（船篷與山牆、船頭、提燈的骨圈、橋的拱石、護岸的濕水線），算圖腳本會多輸出四層光。
- 底圖要全部重算才看得到上面兩項。`assets/plates/` 裡沒有 `-sky/-sun/-lan/-win.jpg` 的站，網頁會退回合成好的那張，光線滑桿不出現。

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
