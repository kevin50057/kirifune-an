# FACTS — measured numbers and what was not tested (written by the author)

## Payload (bytes on disk, uncompressed transfer)
- Page code: 165 KB (HTML + CSS + two JS modules); three.js r187 single file: 731 KB; fonts (Latin subsets): 70 KB.
- Desktop set: 11 stations at 1728×1080. First paint needs one station: 297 KB (plate + distance map + water mask). Its four light layers: 512 KB, fetched after first paint. All stations: plates 3.5 MB, light layers 5.8 MB; light layers are only fetched for the two stations in view plus the next one.
- Phone (portrait) set: 13 stations at 864×1872. First paint needs one station: 232 KB (plate + distance map + water mask). Its four light layers: 388 KB, fetched after first paint. All stations: plates 3.0 MB, light layers 4.9 MB; light layers are only fetched for the two stations in view plus the next one.

## Scene numbers
- Depth mesh per station: desktop 480×300 quads = 288,000 triangles, phone 240×520 quads = 249,600 triangles (the distance map was doubled per side in this build to halve the error at silhouettes); 1 draw call per plate (2 while two stations cross-fade), fireflies and rain add 1 each when visible (the camera-bow sprite is no longer drawn or fetched in this build).
- Ripple simulation: 128×512 half-float, fixed 1/50 s step, at most 4 steps per frame; an 8×8 read-back probe checks it for non-finite values every 2 s.
- Relight pass: one full-screen pass per visible station at plate resolution, only on frames where the light weights changed.
- Pixel-ratio governor: drops the canvas pixel ratio by 0.25 (floor 0.75) after two consecutive 45-frame windows averaging over 24 ms. Never raises it.

## Real GPU (one machine) — all measured on this build
- Windows desktop, Chrome, NVIDIA GeForce RTX 3070 (from WEBGL_debug_renderer_info). Browser viewport 1538×784 CSS px, canvas 2545×1260 (pixel ratio about 1.65). Every real-gpu-* file was captured from that browser on this build; they are screenshots relayed through a browser-automation tool, so they are JPEG/PNG at reduced size, not lossless full-resolution frames.
- Normal: 58 fps, 17.3 ms per frame, 1 draw call, 288k triangles, relighting on (real-gpu-1-hud-normal.png).
- Stress x2 (canvas doubled per side, 5090×2520 = 12.8 megapixels, four times the pixels): 58 fps, 17.4 ms (real-gpu-2-hud-stress-x2-5090x2520.png). The governor did not step down.
- The same two readings on the two previous builds (72k-triangle mesh) were 60/60 fps and 58/57 fps. So neither quadrupling the pixels nor quadrupling the triangles moves the frame rate: on this card the scene is display-bound, not GPU-bound. Why the counter sits at 58 in some sessions and 60 in others is not known (display refresh and compositor timing were not inspected); there is no GPU-timer measurement of the actual frame cost.
- Exercised by hand on this build: raw|final split (real-gpu-3), depth view (4), night end with fireflies and their streaked reflections (5, zoom in 6), sunrise end (7), rain with impact rings (8), scrolling the journey (9, grabbed while the page was still scrolling), and a navigation link landing on its section (10).
- There is no screen recording: the capture tool returns stills only.

## Not tested — treat as unproven
- No physical phone. Everything at 390 px comes from a software rasteriser at pixel ratio 2; it proves layout and function, not frame rate.
- Safari / iOS and Firefox: not run at all.
- Integrated or mobile GPUs: not run. The pixel-ratio governor has only been seen stepping down under the software rasteriser; on the RTX machine it never needed to.
- Memory use on phones (three stations of light layers ≈ 100 MB of textures on top of the plates) has not been measured.
- The sound cannot be shown in screenshots.

## Automated walkthrough (Playwright + software rasteriser)
Run on desktop 1440×900, phone 390×844 @2x, and phone with prefers-reduced-motion. Each run: hero → rooms → stay (FAQ opens) → room card pre-fills the form → invalid submit shows three errors and focuses the first → valid submit shows the confirmation → edit → back to top → every in-page link lands on its section → light slider to sunrise and night, back to auto, Esc closes → rain on/off (hidden under reduced motion) → breakdown: five views (the plate view is a raw|final split with a draggable divider), four light layers solo, expand the panel (it starts collapsed at 390 px), grid, Esc restores the final image. The no-WebGL fallback is shown in fallback-no-webgl-ui.png (WebGL context creation forced to fail): it is the same offline-rendered hero plate as a still image, with no water motion. No horizontal overflow. The ripple-sim probe stays finite throughout.
