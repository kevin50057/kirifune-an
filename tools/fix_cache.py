"""Windows 上 git 會把 cache 這兩個符號連結取出成純文字檔，下載腳本就建不了資料夾：把那兩個小檔案拿掉。"""
from pathlib import Path
root = Path(__file__).resolve().parents[1]
for name in ('textures', 'models'):
    p = root / 'blender' / name / 'cache'
    if p.is_file() and p.stat().st_size < 200:
        p.unlink(); print('removed placeholder', p)
    p.mkdir(exist_ok=True); print('ready', p)
