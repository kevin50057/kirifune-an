#!/bin/bash
# usage: plates.sh <device> <res> <spp> <outdir> <stations...>   一站一個行程，記憶體不累積
cd /home/claude/kyoto-ryokan
dev=$1; res=$2; spp=$3; out=$4; shift 4
for st in "$@"; do
  if [ -f "$out/$dev-$st.jpg" ] || { [ "$st" = prow ] && [ -f "$out/$dev-prow.png" ]; }; then echo "skip $st"; continue; fi
  EXPOSURE=${EXPOSURE:-2.8} MODE=plates DEVICE=$dev PLATE_DIR=$out RES=$res RSPP=$spp STATIONS=$st AUTO=0.04 python3 blender/build_street.py 2048 6 2>&1 | grep -E "rendered|aux|exposure|Traceback|Error|error|dress|canal walls|Killed" 
done
echo ALLDONE
