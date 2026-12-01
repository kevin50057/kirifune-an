# FACTS — measured numbers and what was not tested (written by the author)

## Payload (bytes on disk, uncompressed transfer)
- Page code: 162 KB (HTML + CSS + two JS modules); three.js r187 single file: 731 KB; fonts (Latin subsets): 70 KB.
- Desktop set: 11 stations at 1728×1080. First paint needs one station: 261 KB (plate + distance map + water mask). Its four light layers: 510 KB, fetched after first paint. All stations: plates 3.0 MB, light layers 5.8 MB; light layers are only fetched for the two stations in view plus the next one.
- Phone (portrait) set: 13 stations at 864×1872. First paint needs one station: 204 KB (plate + distance map + water mask). Its four light layers: 408 KB, fetched after first paint. All stations: plates 2.5 MB, light layers 5.2 MB; light layers are only fetched for the two stations in view plus the next one.

## Scene numbers
- Depth mesh per station: desktop 240×150 quads = 72,000 triangles, phone 120×260 quads = 62,400 triangles; 1 draw call per plate (2 while two stations cross-fade), fireflies and rain add 1 each when visible (the camera-bow sprite is no longer drawn or fetched in this build).
- Ripple simulation: 128×512 half-float, fixed 1/50 s step, at most 4 steps per frame; an 8×8 read-back probe checks it for non-finite values every 2 s.
- Relight pass: one full-screen pass per visible station at plate resolution, only on frames where the light weights changed.
- Pixel-ratio governor: drops the canvas pixel ratio by 0.25 (floor 0.75) after two consecutive 45-frame windows averaging over 24 ms. Never raises it.

## Real GPU (one machine)
- Windows desktop, Chrome, NVIDIA GeForce RTX 3070 (from WEBGL_debug_renderer_info). Browser window 1568×756 CSS px, canvas 2545×1226 (pixel ratio about 1.62).
- IMPORTANT: the real-gpu-* screenshots and the readings below were taken on the PREVIOUS build (round 14), not this one. HUD at sunrise with relighting on: 60 fps, 16.7 ms per frame, 1 draw call, 72k triangles (real-gpu-4-hud-sunrise.png). An earlier build read 57-58 fps on the same machine. The display's refresh rate is not known, so 60 fps may simply be its vsync ceiling; there is no headroom measurement.
- This build's changes (reflections limited by the visible sky, sky-tinted fog, rain rings on the water, the raw|final split view, the blurred fill for torn quads, the stress toggle, removal of the bow sprite) have NOT been re-checked on that machine: it was unreachable when this evidence was assembled (screenshot requests timed out three times). Everything that shows those changes comes from the software rasteriser.
- The "stress x2" toggle in the stats panel (canvas doubled per side, four times the pixels) was added to measure headroom and to exercise the governor on real hardware. No reading from it exists yet.

## Not tested — treat as unproven
- No physical phone. Everything at 390 px comes from a software rasteriser at pixel ratio 2; it proves layout and function, not frame rate.
- Safari / iOS and Firefox: not run at all.
- Integrated or mobile GPUs: not run. The pixel-ratio governor has only been exercised under the software rasteriser.
- Memory use on phones (three stations of light layers ≈ 100 MB of textures on top of the plates) has not been measured.
- The sound cannot be shown in screenshots.

## Automated walkthrough (Playwright + software rasteriser)
Run on desktop 1440×900, phone 390×844 @2x, and phone with prefers-reduced-motion. Each run: hero → rooms → stay (FAQ opens) → room card pre-fills the form → invalid submit shows three errors and focuses the first → valid submit shows the confirmation → edit → back to top → every in-page link lands on its section → light slider to sunrise and night, back to auto, Esc closes → rain on/off (hidden under reduced motion) → breakdown: five views (the plate view is a raw|final split with a draggable divider), four light layers solo, expand the panel (it starts collapsed at 390 px), grid, Esc restores the final image. The no-WebGL fallback is shown in fallback-no-webgl-ui.png (WebGL context creation forced to fail): it is the same offline-rendered hero plate as a still image, with no water motion. No horizontal overflow. The ripple-sim probe stays finite throughout.
