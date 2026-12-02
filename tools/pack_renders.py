"""把一個算圖資料夾裡網站要用的檔案（不含 EXR）包成一個 zip，方便一次取回。  python tools/pack_renders.py render-jobs/r2"""
import sys, zipfile
from pathlib import Path
src = Path(sys.argv[1]); out = src.with_suffix('.zip'); n = 0
with zipfile.ZipFile(out, 'w', zipfile.ZIP_STORED) as z:
    for f in sorted(src.rglob('*')):   # 子資料夾（各站的船頭光層）也一起包，保留相對路徑
        if f.is_file() and f.suffix in ('.jpg', '.png', '.json', '.webp'): z.write(f, f.relative_to(src).as_posix()); n += 1
print('packed', n, 'files', out.stat().st_size >> 20, 'MB', out)
