# Kyoto Ryokan 單頁網站 — 霧舟庵（示例）

[本分支第十五輪評分、畫面與錄影](review-15/README.md)

晨霧裡的京都石渠：河船停在水上，兩岸暖窗在水面留下被微波打斷的倒影。
HTML · Three.js · 自製 Water Shader。街景是 Blender Cycles 的離線算圖（掃描材質、體積霧、景深），
網頁端把算好的底圖攤成有深度的面，再即時疊上水面的漣漪。網頁端無建置步驟、無外部網路依賴。

## 啟動

ES module 需要經由 HTTP 提供（直接雙擊 `index.html` 會被瀏覽器擋下）：

```bash
cd kirifune-an
python3 tools/serve.py 8080
# 打開 http://localhost:8080
```

## 頁面結構

首幕 → 緣起（品牌故事、三個數字、窄螢幕的目錄）→ 客房（四種房型）→ 晨舟（招牌體驗）→ 料理（朝粥、京會席）→ 住宿說明（一日流程、規格、常見問題）→ 交通與周邊（路線、示意圖）→ 預約 → 頁尾。
頂欄在寬螢幕列出全部章節，窄螢幕留客房、住宿說明與主要操作；每個入口都落在對應章節（`tests/flow.py` 會逐一點過）。

在「晨舟」點「看晨舟近照」，可切換整艘船和船尾水面兩張照片。點照片上的提燈或外板即可在該處放大，以手指滑動或用滑鼠拖曳查看周圍。再點一下會還原。鍵盤可用「放大」「還原」按鈕，按 Esc 關閉後會回到原入口。

## 替換【品牌名稱】【主標】【主要操作】

在 `index.html` 開頭的設定區塊填入即可；留空字串就使用頁面內的原創示例。

```html
<script>
  window.SITE = { brand: "", headline: "", cta: "" };
</script>
```

- `brand` → 頂欄、頁尾、分頁標題
- `headline` → 首幕主標
- `cta` → 頂欄、首幕、表單送出鈕（三處同一個主要操作）

## 結構

```
index.html            內容、設定區塊、載入中或 WebGL 不可用時顯示同一站的實際算圖
src/styles.css        版面與色票（#0c0e16 #f7ecdd #ffae62 #f4b8a6 #c4abb8）
src/site.js           品牌文案、章節導覽及預約表單，獨立於 3D 模組載入
src/boat-photos.js    晨舟照片的切換、放大及載入回復，點開才載入
src/main.js           水路鏡頭的捲動進度、合成環境聲、光線滑桿與拆解面板
src/plates.js         Three.js：底圖的深度重投影、分層打光、漣漪模擬、水面著色器、顆粒與暗角、畫質調節
assets/plates/        算好的底圖。每一「站」七個檔：
  <裝置>-<站>.jpg       合成好的算圖（破曉前；桌面 1728×1080、手機直式 864×1872，各多算 8% 的邊）
  <裝置>-<站>-sky.jpg   四層線性光量：天光／-sun 日出的太陽／-lan 提燈／-win 紙窗（同一次算圖分出來的）
  <裝置>-<站>-d.png     距離圖（241×151 格，16 位元；水面存的是倒影裡那個東西的距離）
  <裝置>-<站>-m.png     水面遮罩（哪些像素是水）
  <裝置>-prow.png       鏡頭自己那艘船的船頭（去背）
  plates-<裝置>.json    每一站的鏡頭位置、視角、格數
  renders/            每個機位各有內容版本。一般螢幕機位支援完整四組光；512 spp 母圖另有 full/ 原尺寸
  lighting-v1.jpg     各正式機位資料夾中的四光源小圖。載入完整光層前可先調光，沿用已選的時段
blender/build_street.py   程序化建模（街屋、石橋、護岸、河船）；MODE=plates 時交給 render_plates.py
blender/hull.py           共用船殼截面，以及每個截面在水面高度的半寬
blender/render_plates.py  掃描材質、天空、霧、鏡頭與算圖、底圖後製、距離圖與遮罩
blender/textures/     掃描材質的來源說明與下載腳本（ambientCG，CC0；檔案本身不隨專案附上）
blender/models/       掃描模型的來源說明與下載腳本（Poly Haven，CC0；檔案本身不隨專案附上）
blender/dress.py      把掃描模型擺進街景：樹、門前的桶箱盆栽、石縫的蕨草、船上的茶具
blender/fonts/        看板與提燈上的毛筆字型子集（Yuji Boku，OFL；只在算圖時用）
vendor/               three.js r187（單檔、已壓縮）
fonts/                Instrument Serif、Zen Kaku Gothic New 拉丁子集（OFL）
tests/flow.py         Playwright 走查腳本（桌面／390px／減少動態）
```

## 這個場景是怎麼做的

**離線（Blender）**

- 建築與船的幾何由 `build_street.py` 程序化產生：町家立面（千本格子、出格子、虫籠窗、庇與瓦壟、暖簾、提燈、看板）、壓頂石、石階、石橋、電線桿與電線、和船做法的屋形船。
- 其餘用 Poly Haven 的掃描資產（CC0）：護岸是整面掃描的日式石牆，網格細到 2 cm、照位移圖真的推出凹凸；樹是掃描的整棵老樹；門前的酒桶、木箱、竹籃、花槽與盆栽、梯子、掃帚、長凳，石縫裡的蕨與雜草，船上的茶具、提燈、水桶都是掃描模型。鏡像裡沒有小木船與日式立面，這兩樣仍是自製幾何。
- 表面是掃描 PBR 材質（ambientCG 與 Poly Haven，CC0）：舊木板、焼杉、灰泥、瓦、杉皮；同一戶的木料同一個深淺，戶與戶之間不同。護岸貼水一段是濕的、長青苔，石面有往下流的水痕；水面漂著幾群落葉。運河盡頭是霧裡一排屋頂的剪影。
- 光：天空是一張陰天的實拍全景，調成破曉前的冷色，運河遠端低處留一點曙光；每盞提燈、行燈、每扇亮著的窗都是真的光源，亮度與色溫各自不同，約三成沒點。鏡頭直接看到的燈紙亮度另外控制，紙上的骨圈與字才看得到。
- 霧是體積霧：貼著水面半公尺濃、一團一團，往上是到處都有的薄霧，燈在霧裡自然有光暈。
- 鏡頭有景深（f/2.8），水面是真的反射。算完在線性空間做泛光、底片式曲線與調色，存成 JPEG。
- **分層算光**：同一次算圖用 Cycles 的 light groups 把光拆成四層——天光（全景天空加破曉前的冷色平行光）、日出（一盞很低的暖色太陽，從水路遠端偏左照過來）、提燈、紙窗。發光的面先從大網格裡拆成獨立物件才掛得上群組；每層各自降噪，以 `(x/(x+1))^(1/2.2)` 編成 8 位元 JPEG（暗部階數夠、燈芯不被切掉）。四層相加再過同一條底片曲線，就等於合成好的那張。
- 沿河每隔約 1–2 m 設一個機位。桌面有 12 個基本機位，直式有 14 個。加上開場穿過船柱時使用的中間機位，一般連線下全程可看到桌面 13 站、直式 16 站。這 29 站都另算了 12 公分右機位。桌面另有四張近景，兩種畫幅各有一張乘客船首。

**網頁端（Three.js）**

- 首頁打開「拆解」後可選「鏡頭右移 12 cm」。成品從同一場景已算好的側機位顯示原先被遮住的表面，HUD 會標示「右機位」。沒有對應算圖的站點會使用原機位的深度網格。切換到「深度」或勾選網格，可以直接觀察這個網格怎麼位移。
- **底圖有深度**：每一站附一張距離圖，載入時把底圖攤成一張 240 格寬的網格，每個頂點放在它實際的距離上。鏡頭在兩站之間時，兩張底圖都從目前的鏡頭位置重新投影，所以有視差而不是單純的疊化；兩張只在路程中間四成互相淡入，頭尾各靠一張撐著（整段都疊的話，近處的船和樁在捲動時會是雙重的影子）。 底圖座標不是用頂點內插的：片段著色器把每一點投回算圖那台相機去取，所以鏡頭停在一站上時，畫面和底圖逐點對齊，前景與倒影的輪廓上沒有網格造成的鋸齒。
- **即時打光**：鏡頭附近的站會另外載入四層光，著色器把它們解回線性、各乘上權重相加、過和離線端同一條底片曲線，畫進一張貼圖當底圖用。權重有變才重畫。右下角的滑桿可以從深夜（03:40）拖到日出（06:40）；不碰的時候跟著捲動走，沿水路越往前天越亮。重畫時順便把「這個像素有多少是燈直接照亮的」寫進 alpha，水裡的燈影與霧裡的光暈以它為準。霧的顏色、水面的天光、船頭的明暗都跟著環境光量走。記憶體 2 GB 以下的裝置、或還沒有分層底圖時，維持合成好的那張，滑桿不出現。
- **拆解面板**：右下角第二顆鈕。可以切到深度（鏡頭會慢慢側移或跟著指標移，看得出底圖是立體的面）、水面遮罩、漣漪模擬的高度場，或單看四層光的任何一層；可疊上深度網格（每四格一條線）。下方可查看幀率、幀間隔 P95、畫布像素、繪製呼叫與三角形數、目前機位、時段與顯示卡。面板開著時頁面文案退到幾乎透明，Esc 關閉並回到成品。
- **畫質調節**：連續量到每幀超過 24 毫秒，就把畫布的像素倍率降一級（最低 0.75），只降不升。
- **停下來就是一張完整的算圖**：捲動停住時，船會再滑一小段、停在最近的一站；靜止的畫面不是內插出來的。船身的微晃只轉不移（純轉動不產生視差）。
- **倒影跟著岸上的東西走**：水面像素存的是倒影的距離（視線到水面、再到被反射的東西），重新投影時倒影的位移才是對的。 水域內的距離先糊開（只在水裡取平均），移動時倒影是連續地滑過去，不會一格一格跳。
- **水面是即時的**：漣漪模擬固定 128×512 格、涵蓋 5×28 m 水域，與畫面像素無關（流動場與解析度分離）；水面斜了多少，倒影的取樣就偏多少——簷滴、船身起伏、捲動時船頭推出的水紋、滑鼠或手指劃過，都會打斷倒影。沒有人碰的時候另有幾組慢慢走的細波。位移有兩道限制：越靠近水的邊緣（石岸、船身、橋墩）越小、到邊上是零（載入時把水面遮罩糊開成一張小圖來判斷）；每一組波依距離各自收小振幅，掠角看遠處時不會把倒影摺成一排排鋸齒。
- **按時間增量推進**：所有動態吃 `dt`；模擬用 1/50 s 固定步長，每幀最多補 4 步，掉幀時丟棄積欠而不追趕。
- 有船殼截面資料時，網頁會將入水輪廓映到模擬格。船內沒有水，沿船側的流動會受到邊界約束，兩舷對微晃產生反向水波。512 spp 底圖保留 Cycles 算出的細反射，瀏覽器只疊較小幅度的位移與柔化。
- **表面連續性檢查**：`probe()` 把模擬縮減成 8×8 讀回，檢查非有限值與相鄰格落差；停留時每 2 秒一次，指標操作後 0.35 秒再查一次，不合格就清空重來。開發時可在 console 執行 `__canal.probe()`、`__canal.stats`。
- **倒影是被抹開的**：無數看不見的細波把倒影往上下推，合起來就是上下方向的一段柔化、左右仍然銳利——樁與燈影是清楚的，橋面、屋脊這些橫的邊化成柔和的過渡。水面一片平、一片皺：風吹到的地方波比較陡、抹得長，還有一道道橫向的細紋（細到小於一個像素就收掉，遠處不會閃）；旁邊平的地方幾乎是鏡子。另有零星的落葉漂在水上，靠岸多、順水慢慢走。暗的水面上有細波折回來的天光；每張底圖載入時算一張「燈往下拖」的小圖，燈與亮窗正下方的水面有一道被細波切碎的長光。
- **氛圍**：燈在霧裡有光暈（取底圖很糊的那幾級縮圖當光源）；貼著水面的霧一團一團慢慢飄，霧色跟著附近的燈；燈落在水裡被拉成一道斷斷續續的暖色光帶；越往前走色調越暖一點（破曉）；暖而亮的地方（燭火）各自微微明滅；底片顆粒與暗角。
- **運河方向**：鏡頭只沿 −z 前進；「緣起→客房→晨舟→料理」這一整段是同一趟航程，經過時靠左岸，到預約章節回到正中對著石橋。
- **窄螢幕**：畫面比 4:5 還窄時改用直式那一組底圖（視角較廣、鏡頭對準船身），390px 寬仍看得到整艘船。畫面比底圖還寬時把視角收窄到蓋得滿。
- **減少動態**：不啟動動畫迴圈，只畫一張帶微波的靜止首幕，鏡頭不隨捲動移動。
- **亮底章節蓋滿畫面時**停止繪製。
- **聲音**：拍岸的水聲、簷滴、破曉的鳥、船身碰到繫船樁的木頭聲、遠處的鐘，都是 WebAudio 即時合成，沒有音檔；預設關閉，由訪客開啟。
- **字體**：兩款參考字體只載入拉丁子集，漢字交給系統的繁中字型（Noto Serif/Sans TC、宋體-繁、蘋方、正黑體）。

## 重新算底圖（選用）

```bash
pip install bpy pillow numpy                 # Blender 5.3 的 Python 模組（分層算光用到 5.x 的合成節點 API）
python3 blender/textures/fetch.py            # 下載掃描材質與天空到 blender/textures/cache（約 150 MB）
python3 blender/models/fetch.py              # 下載掃描模型與另一批材質（Poly Haven，約 330 MB）
export TEX_DIR=blender/textures/cache/tex EXPOSURE=2.8

# 一站一個行程（記憶體不累積）。DEVICE=desk|m390；STATIONS 見 render_plates.py 的 STN
MODE=plates DEVICE=desk RES=1728x1080 RSPP=48 STATIONS=hero python3 blender/build_street.py 2048 6
MODE=plates DEVICE=m390 RES=864x1872  RSPP=48 STATIONS=hero python3 blender/build_street.py 2048 6
# 快速看光線與造型（每張約 1.5 分鐘）：
MODE=plates PLATE_DIR=/tmp/look RES=864x540 RSPP=24 STATIONS=hero,b1 python3 blender/build_street.py 2048 6
```

要補算某站的右機位，可在同一版場景分開輸出並匯入。這組圖包含合成畫面、距離、水面遮罩和四組燈光，訪客按下側移時才下載。保持側移繼續捲動時，攝影機維持在右側 12 公分。相鄰機位的實體圖仍在載入時，面板會標出深度投影參與過渡。用 `python3 tests/right_travel.py` 可重現延遲、取消、折返及回位。

```bash
python3 tools/render_all.py --gpu METAL --right-view --scale 1 --spp 96 --only m390 hero --out /tmp/kirifune-right
python3 tools/install_plates.py /tmp/kirifune-right --right-view
```

輸出到 `assets/plates/`（或 `PLATE_DIR`）。2 核 CPU 上正式解析度每張 10–14 分鐘，全部 30 張約 5.5 小時；`tools/render_all.sh` 會依序全算，已經有的站跳過，中斷後重跑即可接續。
日出那盞太陽的方向：`SUN_EL`（仰角，預設 7.5°）、`SUN_AZ`（偏離水路的角度，預設 20°）、`SUNRISE`（強度）。四層的權重在網頁端調（`src/plates.js` 的 `TOD_KEYS`），不必重算。
`python3 tools/relight_preview.py <底圖目錄> desk hero out.jpg 0,0.35,0.7,1 layers` 可以離線合出幾個時段對照。
常用的環境變數：`SKY`（天光）、`KLIT`（燈照亮周圍的強度）、`KCAM`（鏡頭看到的燈紙亮度）、`FOG`、`FOGLOW`（貼水那層霧）、`FSTOP`、`BLOOM`、`EXPOSURE`。
鏡頭路線的公式在 `render_plates.py` 的 `pose()` 與 `src/plates.js` 的 `computePose()`，兩邊要一致。
`build_street.py` 不帶 `MODE` 時是舊的烘焙流程（把光照烘成貼圖給即時場景用），現在的網頁不使用。

## 走查

```bash
pip install playwright        # 使用系統的 Chrome
python3 -m http.server 8765 &
python3 tests/flow.py         # 參數可選 desk / m390 / reduced
```

腳本會走：首幕 → 客房 → 住宿說明（展開問答）→ 從客房卡片帶房型到表單 → 錯誤驗證 → 送出 → 修改 → 回頁首 → 每個頁內連結 → 光線滑桿（日出、深夜、回自動、Esc）→ 拆解面板（四種檢視、四層光、網格、鏡頭側移與復位、Esc）。

用 `python3 tests/scene_startup.py` 可驗證開場資料暫時失效、恢復連線，以及旋轉裝置時回應晚到的情況。等待期間可以繼續填預約，恢復後保留已輸入的資料。

在「拆解」裡點「鏡頭右移 12 cm」，可直接用成品或深度圖比較船柱和遠橋的視差，再點一次回到原位。減少動態模式只在操作時更新。

在手機開啟「拆解」再點「展開解說」，即可觀察這台裝置的幀率與「幀間隔 P95」。例如 P95 為 24 ms，表示最近取樣中有 95% 的畫格間隔在 24 ms 以內。面板在累積 20 個連續間隔後開始顯示，最多保留最近 120 個。收合數據、切到背景或改用靜止模式會清空取樣。可用 `python3 tests/frame_timing.py` 驗證這些狀態與長幀讀值。

要在裝置上記錄全程，執行 `python3 tools/device_check.py 8080` 並開啟 [本機測量頁](http://127.0.0.1:8080/__device-check/)。選擇原視角或全程右移 12 公分，保持分頁在前景。每趟會往返整條運河，三趟約兩分鐘，二十趟約十二分鐘。完成後可下載 JSON，內含首幕就緒時間、逐趟幀間隔、實際顯示的機位及繪圖資源數。首頁 HTML 和伺服器上場景程式的 SHA-256 也會一併記錄，方便核對量到的版本。裝置類別由操作人選擇。要讓同一區網的手機連入，可用 `--bind` 指定電腦的區網 IP，並在手機以同一 IP 開啟測量頁。一般首頁維持原本的訪客體驗。

啟用省流量或連線較慢時，有提供輕量版的機位會優先載入 AVIF 光圖。一般連線與大圖可使用原始 JPEG。以 `python3 tests/compact_lights.py` 檢查選圖及單層載入失敗的回復，`python3 tests/boat_photos.py` 可檢查兩種瀏覽器的近照操作。兩支測試接受 `SITE_URL` 指定測試網址。

另可執行 `python3 tests/booking_without_scene.py`，在 Chrome 與 WebKit 阻擋 Three.js 下載，驗證房型預填、錯誤提示、確認與修改。

## 前景船首的光線

捲到橋下後，開啟「拆解」，輪流點「提燈」和「天光」。可以看到船首的木板與纜樁從不同方向受光。「調晨光」沿用街景相同的四組光源和底片曲線。船首使用一台固定的參考攝影機算光，靠近橋洞時，前景影像的位置會跟著訪客的攝影機移動。

若要重算，在已能執行 Cycles 的環境下，以同一個輸出目錄算兩種畫幅及安裝。新版影像按需下載，暫時載不到時會使用原來的破曉圖並重試。

```sh
PROW_LIGHTS=1 python3 tools/render_all.py --spp 96 --only m390 prow --out /tmp/kirifune-prow
PROW_LIGHTS=1 python3 tools/render_all.py --spp 96 --only desk prow --out /tmp/kirifune-prow
python3 tools/install_plates.py /tmp/kirifune-prow --prow-lights
SITE_URL=http://localhost:8080 python3 tests/prow_lights.py
```

## 開場兩個機位之間的船棚與纜樁

開場的 `hero` 和 `a0` 之間可以加入一台攝影機 `a00`。它在兩站正中央單獨拍攝建築、船、遮罩、深度與四組光。安裝器會核對三台攝影機的位置、注視點和視角。瀏覽器只在前後兩站都屬於同一版場景時使用這張圖；中途下載失敗就沿用前後兩站，捲動可以繼續。

一般連線可看到新機位。啟用省流量、偵測到慢速連線，或瀏覽器回報裝置記憶體在 2 GB 以下（含）時，會沿用原路線，省去額外的圖片請求。

網站已有同版兩端時，用算兩端時的 Blender 場景和曝光設定補算中點。以下用直式畫幅示範。

```sh
python3 tools/render_all.py --spp 96 --out /tmp/kirifune-mid --only m390 a00
python3 tools/install_plates.py /tmp/kirifune-mid --midpoints
SITE_URL=http://localhost:8080 python3 tests/opening_midpoint.py
```

## 已知限制

- 預約示例在 `src/site.js` 完成本機驗證與確認。HTML 的 `form-action` 限制會防止表單把示例資料傳出。
- 品牌、地址、房型與價格皆為虛構示例。
- 街景是預先算好的：樹葉不會動、屋形船不會起伏；會動的只有水面、燭火的明滅、霧的起伏與鏡頭。
- 兩站之間（捲動途中）的畫面是兩張底圖重新投影後疊起來的，前景輪廓附近看得到拉伸與重影；停下來就回到完整的算圖。
- 先載首幕；移動時依鏡頭和捲動目的地預載鄰近幾站，離開後釋放網格和貼圖。減少動態模式只需靜止機位。
- 已在 macOS Chrome 的 Apple M2 Pro GPU 上實測直式首幕的四層調光、深度網格及水面互動，並以 macOS WebKit 驗證預約表單。390 px 為模擬視窗，實體手機幀時間與記憶體仍待量測。
- `__canal.debugCam([x,y,z],[tx,ty,tz],fov)` 會切到最接近的一張近景底圖（供檢查用）；傳 `null` 還原。


### 船經過岸燈

沿河捲動時，近景船首會經過五個實際測光位置。每個位置獨立保存天空、日光、燈籠及窗光。可在「拆解」單看燈籠，從乘船段一路滑到橋前，看繩圈和兩側舷緣的亮度變化。資料節約或 3G 連線使用單一位置的四光圖。

已有 Blender 掃描素材時，可重製直式前景。桌面版將 `m390` 換成 `desk`。

```sh
python3 tools/render_travel_prow.py --device m390 --laid-rope --gpu METAL --out ../prow-renders
python3 tools/install_travel_prow.py ../prow-renders --device m390
```

目前的乘客船使用三股纜繩。安裝五個位置的四光圖時會一併準備相同材質的單位置省流量圖，若已有同版、同鏡頭的校準圖則可沿用。

網站開在 8769 埠時，以 `python3 tests/travel_prow.py` 驗證實際捲動、單光切換、低流量與檔案載入失敗。另以 `python3 tests/prow_lights.py` 驗證單一位置的四光、舊版圖檔與裝置旋轉。兩支測試均支援 `SITE_URL`。

### 重製已發布的開場水面

直式開場把霧體底面移到水面以下 12 cm，船內隔板依船殼內寬裁切。首幕及下一個主要機位使用二倍尺寸、512 spp，中間移動站與右機位使用原生尺寸、96 spp。以下指令從專案根目錄執行，使用與安裝 Blender Python、掃描素材時相同的環境。

```sh
python3 tools/render_all.py --scene fitted-hull --only m390 hero a0 --scale 2 --spp 512 --gpu METAL --out ../opening-masters
python3 tools/render_all.py --scene fitted-hull-midpoints --only m390 a00 a75 --spp 96 --gpu METAL --out ../opening-midpoints
python3 tools/render_all.py --scene fitted-hull-midpoints --only m390 a00 a75 --right-view --spp 96 --gpu METAL --out ../opening-midpoints-right
```

一般拍攝與中間攝影機各有自己的場景指紋，重跑會核對尺寸、取樣和各張圖檔。中間站記錄與兩端場景的關係，供 `tools/install_plates.py --midpoints` 辨識。可加 `--dry` 先看待拍的機位。圖形裝置暫時遺失時，網站會顯示靜態照片，使用者填寫的預約資料會保留；可執行 `python3 tests/context_recovery.py` 驗證中斷與還原。

桌面首幕另含左岸石牆的補砌段，重製時選 `--scene repaired-quay --only desk hero a0`，中間機位選 `--scene repaired-quay-midpoints --only desk a00`。

### 重製「晨舟近照」

主站相簿的屋形船與船尾水面使用依船腹內寬裁切的艏、艉隔板。貼近水面的木板保留木紋，由燈光照出附著水膜的反射。兩張照片皆為 1728 × 1080、96 spp，網頁同時備有清單版本與獨立照片。

```sh
python3 tools/render_all.py --scene wet-hull --only desk boat water --spp 96 --gpu METAL --out ../gallery-photos
python3 tools/install_plates.py ../gallery-photos --screen
```

水面與深度拆解使用遠岸建物的實際網格。安裝本專案已核對場景的圖片時，會一併把橋後房屋的表面與倒影寫入對應的輔助圖。桌面、直式及右移攝影機各自投影，瀏覽器沿用原來的圖層載入方式。可執行 `python3 tests/far_bank_maps.py` 檢查同一面牆的直接視線、鏡射視線及近物遮擋。

### 重製橋洞中的河霧

`channel-fog` 場景包含轉彎的石岸，以及在航道中央散開、靠岸較厚的體積霧。這兩條指令分別拍攝直式末兩站的中央高解析照片與原生右機位。

```sh
python3 tools/render_all.py --scene channel-fog --only m390 c3 c4 --scale 2 --spp 512 --gpu METAL --out ../bridge-fog-masters
python3 tools/render_all.py --scene channel-fog --only m390 c3 c4 --right-view --spp 96 --gpu METAL --out ../bridge-fog-right
```
