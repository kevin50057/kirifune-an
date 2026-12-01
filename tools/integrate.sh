#!/bin/bash
# usage: integrate.sh desk|m390   把 /home/claude/plj 裡這個裝置的新底圖換進專案（舊的整組拿掉）
dev=$1; A=/home/claude/kyoto-ryokan/assets/plates; S=/home/claude/plj
[ -f $S/plates-$dev.json ] || { echo "no meta for $dev"; exit 1; }
mkdir -p /home/claude/tools/plates-old && cp -n $A/$dev-* $A/plates-$dev.json /home/claude/tools/plates-old/ 2>/dev/null
rm -f $A/$dev-*
cp $S/$dev-*.jpg $S/$dev-*.png $A/ && cp $S/plates-$dev.json $A/
python3 - "$dev" <<'PY'
import json, sys, os
dev = sys.argv[1]; A = '/home/claude/kyoto-ryokan/assets/plates'
m = json.load(open(f'{A}/plates-{dev}.json')); miss = []
for st in m['stations']:
    for suf in ['.jpg', '-d.png', '-m.png'] + ['-%s.jpg' % g for g in m.get('layers', [])]:
        if not os.path.exists(f'{A}/{dev}-{st}{suf}'): miss.append(f'{dev}-{st}{suf}')
print(dev, 'stations', list(m['stations']), 'prow', 'prow' in m and os.path.exists(f'{A}/{dev}-prow.png'), 'missing', miss)
PY
ls $A | wc -l; du -sh $A | cut -f1
