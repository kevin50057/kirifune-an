# Route B（含 A）進度

決定：街景改成 Cycles 離線算圖的底圖（掃描材質 CC0）＋ 網頁端深度重投影與即時水面。
- [x] 掃描材質與天空：/home/claude/tex-src（專案內 blender/textures/cache 是指過去的連結；fetch.py 可重抓）
- [x] blender/render_plates.py（MODE=plates 由 build_street.py 交過去）：材質、霧、燈、柳葉、鏡頭、後製、距離圖、遮罩、船頭去背
- [x] src/plates.js：深度網格重投影、兩站疊化、停下來吸到最近一站、水面位移、燭火/霧、船頭貼圖
- [x] 低解析整組驗證（/tmp/plo，舊外觀）；Fable 預審 77 → 依意見改了霧、光比、燈的差異、柳、水線、道具、運河盡頭
- [ ] 正式算圖：/home/claude/tools/final.sh → /tmp/plf（EXPOSURE=2.8；背景指令 2 小時上限，被停就重跑，會跳過已完成的）
- [ ] assets/plates 換成 /tmp/plf 的內容（實體複製，不要連結）、刪掉舊的 street*.jpg/json、scene.js、street-data.js
- [ ] 走查（flow.py desk/m390/reduced）、20 張證據（review_shots.py + cam.py 四張近景 + UI 六張 + reduced）
- [ ] 評審：review/prompt.txt 的「限制」一段要改成現況（掃描材質、離線算圖底圖），評分標準不動
- [ ] README 數字（檔案大小、站數）核對、zip、發佈 artifact
工具：pl.py <dev> name:a,b,c[:nosnap]；plates.sh <dev> <res> <spp> <outdir> <stations…>

## 進度（11/27 深夜）
- [x] round 7 正式算圖 /tmp/plf → Fable 82 / Opus 79；已發佈
- [x] round 8：拿掉橋後的板、遠端屋頂剪影、水面雙層波＋落葉、濕水線調暗、柳枝、門前雜物、落水管；網頁端水面邊緣場（tEdge）＋依距離收振幅（不摺倒影）、船頭失焦壓暗壓低 → /tmp/plg
- [x] round 8（水面有撕裂的退步）Fable 78 / Opus 80；修掉後 round 8b Fable 80 / Opus 81；已發佈 artifact、zip 已重打
- 六次評審都落在 78–82：Route B 的平台。共同未解：水線看不出來（太暗反而像沒有）、石牆重複、樹幹與柳、船頭、屋形船太新、窗燈太均勻、街面沒有生活痕跡、兩站之間的重影（rooms-heading）
- 備份：tools/render_plates.round7.py、plates.round7.js、styles.round7.css、build_street.round7.py；round 7 底圖在 /tmp/plf

## 進度（11/28）
- [x] 掃描模型（Poly Haven 鏡像 zuujis-cc0/polyhaven-models-*、polyhaven-textures-*）：樹、桶箱盆栽、蕨草、茶具；護岸換成位移的 japanese_stone_wall。鏡像裡沒有小木船與日式立面。blender/dress.py、blender/models/fetch.py
- [x] round 9 底圖 /tmp/plh → Fable 78 / Opus 82；兩位頭號問題：水裡天空倒影有筆直的橫邊（遠處屋脊剪影的倒影）
- [x] round 9b：最長兩組波放寬（把直邊搖成波浪）
- 八次評審都在 78–82。剩下被點名的都是自製幾何：石橋（沒有拱石）、屋形船、鏡頭船頭、立面、提燈；另有遠端屋脊剪影太直（要重算才改得掉）

## 進度（11/28 傍晚）— 使用者：「模型可以／氛圍感可以加強／形象網站也可以增加」
- [x] round 10：光暈（底圖 mip 4/6 的暖色）、貼水漂的霧（fbm＋高度衰減）、水面暖色光帶、沿路偏暖（uDawn）、鳥鳴與木頭聲；網站加 緣起／晨舟／料理／交通與周邊、目錄、頁尾 → Fable 78 / Opus 79（底圖開 mip 後水邊冒碎屑）
- [x] round 10b：清楚的取樣一律 textureLod(…, 0.0)，光帶 7 次取樣、強度 0.17；三種走查通過；已發佈、zip 已重打
- 備份：tools/plates.round9b.js、index.round9b.html、main.round9b.js、styles.round9b.css
- [x] round 10b 評審：Fable 78 / Opus 78（水面 68–69：倒影輪廓一格一格、燈影太淡）
- [x] round 11（全在網頁端，不用重算）：
  - 底圖座標改成把每一點投回算圖相機去取（原本用頂點內插，近遠混在一個三角形裡會歪 → 所有輪廓上的 7px 鋸齒）
  - 水域的倒影距離糊開（移動時不再一階一階）；水裡的小東西跟著水走（不拉成針）
  - 倒影上下抹開 8 次取樣；暗水面的細波天光；tGlow（燈往下拖的小圖）當長光；霧多一層高一點的霧絲
  - 燭火明滅改連續雜訊（原本一格一格 → 燈籠、暖簾上的方格，被當成「貼圖解析度低」講了好幾輪）
  - 船頭：少糊一點、補冷色亮邊；窄螢幕標題墊羽化暗底
  - 截圖腳本等鏡頭靠站再拍（軟體算圖幀率低，固定等幾秒還在半路 → 之前的 UI 證據有重影）
  → Fable 80 / Opus 80（氛圍 87/86、水 71/76）
- 剩下被點名的都在底圖裡：屋形船船頭是階梯狀的方塊（評審當成破圖）、船篷像玻璃、橋沒有拱石、運河盡頭像台階、沒有水線、燈籠一模一樣、天空沒有雲。要動就是重算（約 4.5 小時）
- 備份：tools/plates.round10b.js、plates.round11b.js
- [x] round 11b（明滅改連續雜訊、長光的碎紋放粗）：Fable 77 / Opus 79；已發佈（1795863534-ec1f）、zip 已重打
- 兩位的頭號問題都變成「經過屋形船時船頭輪廓是階梯狀」——那是船頭模型本身的方塊（底圖裡就有，遮罩邊界跟著它走），不是重投影的破圖。要修得改模型重算

## 12/01 — 使用者連上 Windows 的 Chrome（不是電腦本身），說「繼續」
- 實機（真的 GPU，1538×756 寬螢幕）第一次看：首屏／緣起交界有橫線（.story 頂 .5 對 hero 底 .32）→ 已接上；捲動時整段疊化 → 改成只在 30%–70% 疊（layers() 回傳 t；到站前 A 一直墊底）；__canal.leg 給截圖腳本判斷靠站
- round 12 已發佈：1796082952-2f0f（plates.js、styles.css）
- 改模型（備份 tools/*.round11.py）：船梁齊平、水押收細無銅帽、山牆封板、拿掉平面簾子、封簷加厚、提燈骨圈 22 圈 ±20%、運河盡頭拿掉兩道出簷（水裡那條筆直橫帶的來源）、濕線粗糙度 0.2、船身濕線 0.16、WALLD 0.055、felt 壓暗、右岸樹換 island_tree_01、長凳換木箱、拱石調亮凸 9cm
- 重算：/tmp/pli，EXPOSURE=2.8 固定（之前沒固定時是第一站決定曝光）；batch1 = desk hero a1 b0–b6
- 之後：batch2 desk c1 c2 boat left right water prow；batch3 m390 hero a1 b0–b5；batch4 m390 b6 c1–c4 prow；然後 cp 到 assets/plates、走查、評審（round 13）、發佈 98 檔（底圖全換）、zip

## 12/01 中午 — 使用者：「這個 demo 是要展示我的火力」「想辦法做到 100 分的網站」
- 評分改成兩份都報：真實感（prompt-b.txt，不改）＋技術展示（review/prompt-showcase.txt）。
- round 13 做了：
  - 分層算光：render_plates.py 用 light groups 拆 sky／sun（新加的日出太陽，SUN_EL 7.5°、SUN_AZ 20°）／lan／win，合成節點各自降噪，編成 (x/(x+1))^(1/2.2) 的 JPEG；合成好的那張＝sky+lan+win。Blender 5.3 要 compositor_device='CPU'、File Output 一層一個節點才寫得出各層。
  - plates.js：relight pass（四層 → 權重 → 同一條底片曲線 → RT，alpha 存「燈光佔比」給水裡燈影與光暈用）、TOD_KEYS、隨捲動 0.35→0.62、只替眼前幾站載四層。
  - 拆解面板（深度＋鏡頭側移、水面遮罩、漣漪、單層光、網格、HUD）、畫質調節（像素倍率只降不升）。
  - 水面：一片平一片皺（ruf）、細紋（依像素足跡收掉）、落葉。水線那道線試過，遮罩邊界不在真正的水線上，看起來像描邊，拿掉了。
  - 標題逐行浮現。
- 算圖：/home/claude/plj，tools/render_all.sh（setsid nohup，可續算）。算圖時跑整套 flow.py 會把算圖行程擠爆（a1 就是這樣沒的）；單張截圖沒事。
- 實機：Windows Chrome、RTX 30 系列、畫布 2545×1226：58 fps、17.3 ms（舊底圖、未開分層）。手機仍沒有實測。
- 已發佈 1796101625-122d（舊底圖＋新程式）；GitHub main 6cc9d7c。
- 之後：桌面站算完 → cp 到 assets → 發佈；手機站 → 走查三種 → 20 張證據 + 展示證據 → 兩份評審 → README／FACTS／zip。
