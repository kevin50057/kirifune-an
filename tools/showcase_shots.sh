#!/bin/bash
# 技術展示評審用的截圖 → out/lt-*.png（之後由 make_round.py 收進 review/roundN/showcase）
cd /home/claude/tools
Q="document.querySelector"
./serve.sh python3 lt.py desk \
  "tod-1-night-scene:0,0,0:0" "tod-2-predawn-scene:0,0,0:0.3" "tod-3-dawn-scene:0,0,0:0.7" "tod-4-sunrise-scene:0,0,0:1" \
  "tod-slider-ui:0,0,0:0.82:ui:js=$Q('#tod-btn').click():js=(()=>{const r=$Q('#tod-range');r.value=82;r.dispatchEvent(new Event('input'))})()" \
  "lab-depth-grid-ui:0,0,0:auto:ui:js=$Q('#tod-auto').click():js=$Q('#tod-btn').click():js=$Q('#lab-btn').click():js=$Q('[data-view=\"1\"]').click():js=$Q('#lab-wire').click()" \
  "lab-water-mask-ui:0,0,0:auto:ui:js=$Q('#lab-wire').click():js=$Q('[data-view=\"2\"]').click()" \
  "lab-ripple-sim-ui:0,0,0:auto:ui:js=$Q('[data-view=\"3\"]').click():js=(()=>{for(let i=0;i<14;i++)setTimeout(()=>__canal.pointer(500+i*40,560+(i%3)*30,0.05),i*90)})()" \
  "lab-split-raw-vs-final-ui:0,0,0:auto:ui:js=$Q('[data-view=\"4\"]').click()" \
  "lab-final-ui:0,0,0:auto:ui:js=$Q('[data-view=\"0\"]').click()" \
  "lab-layer-sky-ui:0,0,0:auto:ui:js=$Q('[data-solo=\"sky\"]').click()" \
  "lab-layer-sun-ui:0,0,0:auto:ui:js=$Q('[data-solo=\"sun\"]').click()" \
  "lab-layer-lanterns-ui:0,0,0:auto:ui:js=$Q('[data-solo=\"lan\"]').click()" \
  "lab-layer-windows-ui:0,0,0:auto:ui:js=$Q('[data-solo=\"win\"]').click()" \
  "lab-sideshift-left-ui:0,0,0:auto:ui:js=$Q('[data-solo=\"\"]').click():js=$Q('#lab-wire').click():js=window.__ss=setInterval(()=>__canal.setView(Object.fromEntries([['view',0],['wire',true],['peek',true],['px',-1]])),200)" \
  "lab-sideshift-right-ui:0,0,0:auto:ui:js=clearInterval(window.__ss):js=window.__ss=setInterval(()=>__canal.setView(Object.fromEntries([['view',0],['wire',true],['peek',true],['px',1]])),200)" \
  "scroll-dawn-bridge-scene:1,1,1:auto:js=clearInterval(window.__ss):js=$Q('#lab-wire').click():js=$Q('#lab-btn').click()" \
  "rain-scene:1,0.12,0:auto:js=$Q('#rain-btn').click()" \
  "rain-ripple-buffer-ui:1,0.12,0:auto:ui:js=$Q('#lab-btn').click():js=$Q('[data-view=\"3\"]').click()"
./serve.sh python3 lt.py m390 \
  "tod-1-night-scene:0,0,0:0" "tod-4-sunrise-scene:0,0,0:1" \
  "tod-slider-ui:0,0,0:0.1:ui:js=$Q('#tod-btn').click():js=(()=>{const r=$Q('#tod-range');r.value=10;r.dispatchEvent(new Event('input'))})()" \
  "lab-depth-ui:0,0,0:auto:ui:js=$Q('#tod-auto').click():js=$Q('#tod-btn').click():js=$Q('#lab-btn').click():js=$Q('[data-view=\"1\"]').click()" \
  "lab-layer-lanterns-ui:0,0,0:auto:ui:js=$Q('[data-solo=\"lan\"]').click()" \
  "lab-expanded-panel-ui:0,0,0:auto:ui:js=$Q('[data-solo=\"\"]').click():js=$Q('#lab-min').click()"
