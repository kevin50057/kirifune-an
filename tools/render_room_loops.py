"""Build the four silent room cinemagraphs from the room illustrations."""
import argparse
import math
from pathlib import Path
import subprocess

import cv2
import numpy as np
from PIL import Image

W, H = 720, 480
FPS, FRAMES = 24, 144
Y, X = np.mgrid[0:H, 0:W].astype(np.float32)
U, V = X / W, Y / H
TAU = 2 * math.pi

def mask(points, blur=6):
    matte = np.zeros((H, W), np.float32)
    cv2.fillPoly(matte, [(np.asarray(points, np.float32) * (W, H)).astype(np.int32)], 1)
    return cv2.GaussianBlur(matte, (0, 0), blur)

def warp(pixels, dx, dy):
    return cv2.remap(pixels, (X + dx).astype(np.float32),
                    (Y + dy).astype(np.float32), cv2.INTER_LINEAR,
                    borderMode=cv2.BORDER_REFLECT_101)

def effect(name, rgb):
    if name == 'funami':
        water = mask([(.29,1),(.226,.72),(.285,.61),(.331,.59),(.298,.513),
                     (.318,.445),(.57,.402),(.791,.350),(.809,.420),
                     (.919,.422),(.945,.340),(1,.337),(1,1)])
        hull = mask([(.795,.277),(.851,.241),(.943,.271),(.934,.285),
                     (.934,.344),(.943,.35),(.926,.395),(.895,.417),
                     (.821,.415),(.811,.382),(.815,.283)], 1.2)
        willow = mask([(.24,0),(.683,0),(.664,.135),(.57,.068),
                       (.503,.198),(.476,.084),(.451,.323),(.416,.102),
                       (.373,.148),(.349,.083),(.301,.239)], 2)
        def frame(t):
            # The boat waits at the landing. Its lamp and hull rise together.
            swell = np.sin(t + 7*(U-.86))
            dy = hull*(2.1*np.sin(t)+7*(U-.86)*np.cos(t))
            dy += water*(.65*swell+.4*np.sin(29*V+3*U)*np.cos(t))
            dx = hull*1.1*np.cos(t) + water*.6*np.sin(25*V+4*U)*np.sin(t)
            dx += willow*np.minimum(V*15,1)*1.5*np.sin(t+5*U)
            return warp(rgb,dx,dy)
    elif name == 'hokage':
        ceiling = mask([(0,0),(.93,0),(.65,.13),(.39,.26),(.27,.39),(0,.28)])
        color = rgb.astype(np.float32)
        source = np.maximum(color-cv2.GaussianBlur(color,(0,0),8),0)
        glow = source * ceiling[:,:,None] * np.clip((color[:,:,0:1]-75)/70,0,1)
        # Move the light in the water beneath the round window's fixed lattice.
        river = mask([(.55,.662),(.903,.678),(.886,.747),(.826,.816),
                      (.733,.875),(.637,.853),(.558,.779)], 2)
        gold = np.clip((color[:,:,0]-color[:,:,2]-12)/52,0,1)
        water_light = source*river[:,:,None]*gold[:,:,None]
        def frame(t):
            dx = 4.8*np.sin(t+V*8)+2.5*np.sin(2*t+12*U)
            dy = 2.7*np.cos(t+11*U)+1.3*np.sin(2*t+V*14)
            moved = warp(glow,dx,dy)
            shimmer = warp(water_light,1.4*np.sin(t+V*25),1.8*np.cos(t+V*39))
            return np.clip(color+.86*(moved-glow)+.75*(shimmer-water_light),0,255).astype(np.uint8)
    elif name == 'ishine':
        water = mask([(.233,1),(.335,.727),(.403,.557),(.472,.396),
                      (.493,.333),(.634,0),(1,0),(1,1)], 1.1)
        rx, ry = X-267, (Y-306)*1.95
        radius = np.hypot(rx,ry)
        direction = np.arctan2(ry,rx)
        travel = radius*(1+.031*np.sin(direction*3+.6)) + 1.4*np.sin(X*.039+Y*.022)
        reflection = .73+.27*np.sin(direction*4+X*.013)
        def frame(t):
            # Each packet travels into the canal and fades before the next lap.
            phase = (t/TAU+.18) % 1
            front = 3+246*phase
            envelope = np.sin(math.pi*phase)**1.35 * np.exp(-((travel-front)/19)**2)
            slope = water*envelope*reflection*np.cos((travel-front)*.47)
            f = warp(rgb, 3.8*slope*rx/(radius+1), 2.4*slope*ry/(radius+1))
            return np.clip(f.astype(np.float32)+slope[:,:,None]*23,0,255).astype(np.uint8)
    else:
        # Vapour rises from the left half of the bath and disperses below the shoji rail.
        steam = np.exp(-((U-.30)/.145)**2-((V-.46)/.25)**2)
        bath = mask([(.06,.72),(.25,.58),(.81,.62),(.39,.96),(.07,.98)],8)
        def frame(t):
            drift=np.sin(t+10*V+2*np.sin(7*U-t))
            veil=(.5+.5*np.sin(19*U+13*V+t+2.3*drift))**2
            water=warp(rgb, bath*.9*np.sin(33*V+t),bath*1.4*np.sin(50*V+8*U-t))
            a=(steam*(.016+.115*veil))[:,:,None]
            return np.clip(water*(1-a) + np.array([199,209,209],np.float32)*a,0,255).astype(np.uint8)
    return frame

if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--ffmpeg',default='ffmpeg')
    parser.add_argument('--rooms',type=Path,default=Path(__file__).resolve().parents[1]/'assets/rooms')
    args=parser.parse_args()
    for name in ('funami','hokage','ishine','asamoya'):
        source=np.asarray(Image.open(args.rooms/(name+'.webp')).convert('RGB').resize((W,H),Image.Resampling.LANCZOS))
        draw=effect(name,source)
        target=args.rooms/(name+'.mp4')
        cmd=[args.ffmpeg,'-hide_banner','-loglevel','error','-y','-f','rawvideo','-pix_fmt','rgb24','-s',f'{W}x{H}',
             '-r',str(FPS),'-i','pipe:0','-an','-c:v','libx264','-crf','23','-preset','medium',
             '-pix_fmt','yuv420p','-movflags','+faststart',str(target)]
        with subprocess.Popen(cmd,stdin=subprocess.PIPE) as proc:
            for i in range(FRAMES):
                proc.stdin.write(draw(TAU*i/FRAMES).tobytes())
            proc.stdin.close()
            if proc.wait():raise RuntimeError(f'Could not encode {name}')
        print(name,target.stat().st_size,flush=True)
