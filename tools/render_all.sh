#!/bin/bash
# 全部底圖依序重算；已經有的站會跳過，中斷後重跑即可接續
cd /home/claude/tools
O=/home/claude/plj
./plates.sh desk 1728x1080 64 $O hero
./plates.sh desk 1728x1080 48 $O a1 b0 b1 b2 b3 b4 b5 b6 c1 c2 prow
./plates.sh m390 864x1872 48 $O hero a1 b0 b1 b2 b3 b4 b5 b6 c1 c2 c3 c4 prow
./plates.sh desk 1728x1080 64 $O boat left right water
echo RENDER-ALL-DONE
