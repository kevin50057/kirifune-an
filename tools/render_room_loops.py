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
        water = mask([(.27,1),(.20,.65),(.28,.53),(.46,.46),(.79,.405),
                     (.82,.436),(.94,.435),(1,.41),(1,1)])
        # Waves spread from the boat, with the strongest slope just behind the hull.
        wake = np.hypot((U-.86)*1.45, (V-.405)*.82)
        def frame(t):
            phase = TAU*wake*11 - 2*t + 2*np.sin(8*U+4*V)
            dy = water*(1.8*np.sin(phase)+1.15*np.sin(20*V+6*U-t))
            dx = water*(1.25*np.cos(phase)+.6*np.sin(22*V-t))
            return warp(rgb,dx,dy)
    elif name == 'hokage':
        ceiling = mask([(0,0),(.93,0),(.65,.13),(.39,.26),(.27,.39),(0,.28)])
        color = rgb.astype(np.float32)
        source = np.maximum(color-cv2.GaussianBlur(color,(0,0),8),0)
        glow = source * ceiling[:,:,None] * np.clip((color[:,:,0:1]-75)/70,0,1)
        def frame(t):
            dx = 4.8*np.sin(t+V*8)+2.5*np.sin(2*t+12*U)
            dy = 2.7*np.cos(t+11*U)+1.3*np.sin(2*t+V*14)
            moved = warp(glow,dx,dy)
            return np.clip(color + .86*(moved-glow),0,255).astype(np.uint8)
    elif name == 'ishine':
        water = mask([(.24,1),(.52,.32),(.63,.025),(1,0),(1,1)])
        rx, ry = U-.578, (V-.628)*1.92
        radius = np.hypot(rx,ry)
        def frame(t):
            age=(t/TAU-radius*2.35) % 1
            ring=np.sin(age*TAU*3)*np.exp(-((age-.19)/.13)**2)
            slope=water*ring*np.exp(-2.7*radius)*np.minimum(radius*50,1)
            f=warp(rgb, 2.7*slope*rx/(radius+.005), 2.1*slope*ry/(radius+.005))
            return np.clip(f.astype(np.float32)+slope[:,:,None]*10,0,255).astype(np.uint8)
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
