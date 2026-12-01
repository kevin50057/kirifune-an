# FACTS — measured numbers and what was not tested (written by the author)

## Payload (bytes on disk, uncompressed transfer)
- Page code: 146 KB (HTML + CSS + two JS modules); three.js r187 single file: 731 KB; fonts (Latin subsets): 70 KB.
- Desktop set: 11 stations at 1728×1080. First paint needs one station: 261 KB (plate + distance map + water mask). Its four light layers: 510 KB, fetched after first paint. All stations: plates 3.0 MB, light layers 5.8 MB; light layers are only fetched for the two stations in view plus the next one. Camera-bow sprite: 56 KB.
- Phone (portrait) set: 13 stations at 864×1872. First paint needs one station: 204 KB (plate + distance map + water mask). Its four light layers: 408 KB, fetched after first paint. All stations: plates 2.5 MB, light layers 5.2 MB; light layers are only fetched for the two stations in view plus the next one. Camera-bow sprite: 94 KB.

## Scene numbers
- Depth mesh per station: 240×150 quads = 72,000 triangles, 1 draw call per plate (2 while two stations cross-fade), plus 1 for the bow sprite; fireflies and rain add 1 each when visible.
- Ripple simulation: 128×512 half-float, fixed 1/50 s step, at most 4 steps per frame; an 8×8 read-back probe checks it for non-finite values every 2 s.
- Relight pass: one full-screen pass per visible station at plate resolution, only on frames where the light weights changed.
- Pixel-ratio governor: drops the canvas pixel ratio by 0.25 (floor 0.75) after two consecutive 45-frame windows averaging over 24 ms. Never raises it.

## Real GPU (one machine)
- Windows desktop, Chrome, GPU string reported by WEBGL_debug_renderer_info: "ANGLE (NVIDIA, NVIDIA GeForce RTX 30…" (truncated in the HUD). Browser window 1568×756 CSS px, canvas 2545×1226 (pixel ratio about 1.62).
- HUD readings from that machine (screenshots real-gpu-*.png/jpg were taken from that browser, not the software rasteriser): 57–58 fps, 17.3–17.6 ms per frame with relighting on, at sunrise, with and without rain; 1–2 draw calls, 72k triangles.
- The light slider (night with fireflies, sunrise), rain, the breakdown panel (depth with grid and side-shift, ripple buffer) and scrolling through the journey were all exercised by hand on that machine.

## Not tested — treat as unproven
- No physical phone. Everything at 390 px comes from a software rasteriser at pixel ratio 2; it proves layout and function, not frame rate.
- Safari / iOS and Firefox: not run at all.
- Integrated or mobile GPUs: not run. The pixel-ratio governor has only been exercised under the software rasteriser.
- Memory use on phones (three stations of light layers ≈ 100 MB of textures on top of the plates) has not been measured.
- The sound cannot be shown in screenshots.

## Automated walkthrough (Playwright + software rasteriser)
Run on desktop 1440×900, phone 390×844 @2x, and phone with prefers-reduced-motion. Each run: hero → rooms → stay (FAQ opens) → room card pre-fills the form → invalid submit shows three errors and focuses the first → valid submit shows the confirmation → edit → back to top → every in-page link lands on its section → light slider to sunrise and night, back to auto, Esc closes → rain on/off (hidden under reduced motion) → breakdown: five views, four light layers solo, grid, Esc restores the final image. No horizontal overflow. The ripple-sim probe stays finite throughout.
