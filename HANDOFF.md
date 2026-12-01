# Handoff (為接手的 Codex)

目標：霧舟庵 Kirifune-an 單頁網站，評審（Fable 5.2 / Opus 5.5）都給 >90 才算完成。目前約 78–80。
- 專案說明與啟動：README.md
- 進度與計畫：tools/PLAN-B.md；評審 prompt：tools/review-prompt.txt
- 評審常年扣分：水面像塗抹的鏡子、停泊船的構造（篷/屋頂/船頭）、拱橋倒影成亮菱形、燈籠/窗過於一致、橋石砌、運河盡頭像階梯、天空無特徵。
- blender/ 已改模型（船頭、船篷、燈籠肋、橋拱石、濕牆帶）但**新底圖尚未算完**：assets/plates 仍是舊底圖。
- 算圖：tools/plates.sh <dev> <res> <spp> <outdir> <stations…>（Blender 5.3 headless，EXPOSURE 固定 2.8，一個 station 一個 process；desk 1728x1080 / m390 864x1872）。
  剩餘：desk c1 c2 boat left right water prow、b2–b6（b1 前已完成），m390 全部。
