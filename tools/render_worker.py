#!/usr/bin/env python3
"""桌機算圖工作站：盯著 render-jobs/ 資料夾，有新的工作單就照做，把紀錄和結果留在同一個資料夾。

只會執行這個專案資料夾裡的 Python 腳本（以及用 pip 安裝工作單列出的套件）。關掉視窗就停。
工作單 job-<id>.json：{"steps": [{"pip": ["bpy"]} | {"script": "tools/x.py", "args": [...], "env": {...}}]}
"""
import json, os, platform, subprocess, sys, time, traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
JOBS = ROOT / 'render-jobs'
JOBS.mkdir(exist_ok=True)


def write(path, data):
    tmp = path.with_suffix(path.suffix + '.tmp')
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding='utf-8')
    os.replace(tmp, path)


def capture(cmd, timeout=60):
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, encoding='utf-8', errors='replace')
        return (r.stdout + r.stderr).strip()[-4000:]
    except Exception as e:
        return f'{type(e).__name__}: {e}'


def probe():
    info = {'python': sys.version, 'executable': sys.executable, 'platform': platform.platform(), 'cpus': os.cpu_count(), 'root': str(ROOT)}
    info['nvidia'] = capture(['nvidia-smi', '--query-gpu=name,memory.total,driver_version', '--format=csv,noheader'])
    info['git'] = capture(['git', '-C', str(ROOT), 'log', '--oneline', '-1'])
    info['bpy'] = capture([sys.executable, '-c', 'import bpy;print(bpy.app.version_string)'], 120)
    info['pillow'] = capture([sys.executable, '-c', 'import PIL, numpy;print(PIL.__version__, numpy.__version__)'])
    return info


def run_job(file):
    job_id = file.stem
    log = JOBS / f'{job_id}.log'
    results = []
    job = json.loads(file.read_text(encoding='utf-8'))
    with open(log, 'a', encoding='utf-8', errors='replace') as out:
        for step in job.get('steps', []):
            if 'pip' in step:
                cmd = [sys.executable, '-m', 'pip', 'install', '--disable-pip-version-check', *map(str, step['pip'])]
            else:
                script = (ROOT / step['script']).resolve()
                if ROOT not in script.parents or script.suffix != '.py' or not script.is_file():
                    results.append({'step': step, 'error': 'script must be a .py file inside the project'})
                    break
                cmd = [sys.executable, '-u', str(script), *map(str, step.get('args', []))]
            env = dict(os.environ, PYTHONUTF8='1', PYTHONIOENCODING='utf-8', **{k: str(v) for k, v in step.get('env', {}).items()})
            out.write(f'\n=== {time.strftime("%H:%M:%S")} {" ".join(cmd)}\n'); out.flush()
            print('>>', ' '.join(cmd), flush=True)
            started = time.time()
            code = subprocess.run(cmd, cwd=ROOT, env=env, stdout=out, stderr=subprocess.STDOUT).returncode
            results.append({'cmd': cmd[1:], 'code': code, 'seconds': round(time.time() - started, 1)})
            out.write(f'=== exit {code} after {results[-1]["seconds"]} s\n'); out.flush()
            if code != 0 and not step.get('continue'):
                break
    write(JOBS / f'{job_id}.done.json', {'results': results, 'finished': time.strftime('%Y-%m-%d %H:%M:%S')})


def main():
    print('霧舟庵算圖工作站已啟動。這個視窗開著就會自動接工作；要停就關掉視窗。')
    print('資料夾：', JOBS)
    write(JOBS / 'status.json', probe())
    while True:
        pending = sorted(f for f in JOBS.glob('job-*.json') if not f.name.endswith('.done.json') and not (JOBS / f'{f.stem}.done.json').exists())
        write(JOBS / 'heartbeat.json', {'time': time.time(), 'clock': time.strftime('%Y-%m-%d %H:%M:%S'), 'pending': [f.name for f in pending]})
        for file in pending[:1]:
            write(JOBS / 'heartbeat.json', {'time': time.time(), 'clock': time.strftime('%Y-%m-%d %H:%M:%S'), 'running': file.name})
            try:
                run_job(file)
            except Exception:
                write(JOBS / f'{file.stem}.done.json', {'error': traceback.format_exc()})
            print('完成', file.name, flush=True)
        time.sleep(4)


if __name__ == '__main__':
    main()
