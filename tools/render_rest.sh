#!/bin/bash
# 手機那一組與四張近景（桌面的 a1 另外先算）
cd /home/claude/tools
O=/home/claude/plj
./plates.sh m390 864x1872 48 $O hero a1 b0 b1 b2 b3 b4 b5 b6 c1 c2 c3 c4 prow
./plates.sh desk 1728x1080 64 $O boat left right water
./plates.sh m390 864x1872 48 $O hero a1 b0 b1 b2 b3 b4 b5 b6 c1 c2 c3 c4 prow
./plates.sh desk 1728x1080 48 $O hero a1 b0 b1 b2 b3 b4 b5 b6 c1 c2 prow
./plates.sh desk 1728x1080 64 $O boat left right water
echo RENDER-REST-DONE
