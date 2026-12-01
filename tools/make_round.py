# usage: make_round.py <N>   把這一輪的證據收進 review/roundN（真實感，20 張）與 review/roundN/showcase（技術展示），並產生兩份評審說明
import sys, os, shutil, glob
N = sys.argv[1]; T = '/home/claude/tools'; R = f'{T}/review/round{N}'; S = f'{R}/showcase'
os.makedirs(S, exist_ok=True)
real = {  # 目的檔名: 來源
    'boat-closeup.png': 'out/cam-boat-closeup.png', 'left-bank-closeup.png': 'out/cam-left-bank-closeup.png', 'right-bank-closeup.png': 'out/cam-right-bank-closeup.png', 'water-closeup.png': 'out/cam-water-closeup.png',
    'desk-hero-ui.png': 'review/desk-hero-ui.png', 'desk-hero-scene.png': 'review/desk-hero-scene.png', 'desk-pass-boat-scene.png': 'review/desk-pass-boat-scene.png', 'desk-mid-canal-scene.png': 'review/desk-mid-canal-scene.png', 'desk-bridge-scene.png': 'review/desk-bridge-scene.png',
    'm390-hero-ui.png': 'review/m390-hero-ui.png', 'm390-hero-scene.png': 'review/m390-hero-scene.png', 'm390-pass-boat-scene.png': 'review/m390-pass-boat-scene.png', 'm390-bridge-scene.png': 'review/m390-bridge-scene.png',
    'desk-rooms-heading-ui.png': 'out/desk-2rooms-head.png', 'desk-rooms-ui.png': 'out/desk-2rooms.png', 'desk-reserve-ui.png': 'out/desk-4reserve.png',
    'm390-rooms-heading-ui.png': 'out/m390-2rooms-head.png', 'm390-rooms-ui.png': 'out/m390-2rooms.png', 'm390-reserve-ui.png': 'out/m390-4reserve.png', 'm390-reduced-motion-hero-ui.png': 'out/reduced-1hero.png',
}
for dst, src in real.items(): shutil.copy(f'{T}/{src}', f'{R}/{dst}')
names = sorted(real)
p = open(f'{T}/review/prompt-b.txt').read().replace('__DIR__', R).replace('__FILES__', '\n'.join('- ' + n for n in names))
note = 'One fact about this build: the light advances as the visitor scrolls (earlier than pre-dawn at the hero, first light by the bridge), so later stations are intentionally brighter than the hero.\n'
p = p.replace('Files ending in -scene.png have the page UI hidden.', note + 'Files ending in -scene.png have the page UI hidden.')
open(f'{T}/review/prompt-round{N}.txt', 'w').write(p)
show = []
for f in sorted(glob.glob(f'{T}/out/lt-desk-tod-*.png') + glob.glob(f'{T}/out/lt-desk-lab-*.png') + glob.glob(f'{T}/out/lt-desk-rain-*.png') + glob.glob(f'{T}/out/lt-desk-scroll-*.png') + glob.glob(f'{T}/out/lt-desk-fallback-*.png') + glob.glob(f'{T}/out/lt-desk-hint-*.png')):
    d = 'desk-' + os.path.basename(f)[len('lt-desk-'):]; shutil.copy(f, f'{S}/{d}'); show.append(d)
for f in sorted(glob.glob(f'{T}/out/lt-m390-tod-*.png') + glob.glob(f'{T}/out/lt-m390-lab-*.png') + glob.glob(f'{T}/out/lt-m390-fallback-*.png')):
    d = 'm390-' + os.path.basename(f)[len('lt-m390-'):]; shutil.copy(f, f'{S}/{d}'); show.append(d)
for dst, src in {'desk-hero-ui.png': 'review/desk-hero-ui.png', 'm390-hero-ui.png': 'review/m390-hero-ui.png', 'desk-rooms-ui.png': 'out/desk-2rooms.png', 'm390-rooms-ui.png': 'out/m390-2rooms.png', 'm390-reduced-motion-night-ui.png': 'out/reduced-7night.png', 'desk-reserve-ui.png': 'out/desk-4reserve.png'}.items():
    if os.path.exists(f'{T}/{src}'): shutil.copy(f'{T}/{src}', f'{S}/{dst}'); show.append(dst)
for f in sorted(glob.glob(f'{T}/review/real-gpu-*.*')): shutil.copy(f, f'{S}/{os.path.basename(f)}'); show.append(os.path.basename(f))
if os.path.exists(f'{T}/review/FACTS.md'): shutil.copy(f'{T}/review/FACTS.md', f'{S}/FACTS.md'); show.append('FACTS.md')
q = open(f'{T}/review/prompt-showcase.txt').read().replace('__DIR__', S).replace('__FILES__', '\n'.join('- ' + n for n in show))
open(f'{T}/review/prompt-showcase-round{N}.txt', 'w').write(q)
print(len(names), 'realism files;', len(show), 'showcase files')
