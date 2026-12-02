"""Run the site's opt-in, top-level browser benchmark on a desktop or phone."""
import argparse
import functools
import hashlib
import io
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from serve import SiteHandler, SiteServer


RESOURCES = Path(__file__).resolve().with_name('device-check')
SITE = RESOURCES.parent.parent


class DeviceCheckHandler(SiteHandler):
    def diagnostic_page(self, body):
        self.send_response(200)
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        return io.BytesIO(body)

    def send_head(self):
        url = urlsplit(self.path)
        if url.path == '/__device-check/':
            return self.diagnostic_page((RESOURCES / 'start.html').read_bytes())
        if url.path != '/' or parse_qs(url.query).get('device-check') != ['1']:
            return super().send_head()
        root = Path(self.directory)
        doc = (root / 'index.html').read_bytes()
        marker = b'</body>'
        if marker not in doc:
            self.send_error(500, 'Missing site body')
            return None
        script = (RESOURCES / 'measure.js').read_bytes()
        scene = root / 'src' / 'plates.js'
        fingerprints = f'data-html-sha256="{hashlib.sha256(doc).hexdigest()}"'
        if scene.is_file():
            fingerprints += f' data-scene-sha256="{hashlib.sha256(scene.read_bytes()).hexdigest()}"'
        injection = f'<script {fingerprints}>\n'.encode() + script + b'\n</script>\n'
        return self.diagnostic_page(doc.replace(marker, injection + marker, 1))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('port', type=int, nargs='?', default=8080)
    parser.add_argument('--directory', type=Path, default=SITE)
    parser.add_argument('--bind', default='127.0.0.1')
    args = parser.parse_args()
    handler = functools.partial(DeviceCheckHandler, directory=str(args.directory.resolve()))
    with SiteServer((args.bind, args.port), handler) as server:
        print(f'http://{args.bind}:{server.server_port}/__device-check/', flush=True)
        server.serve_forever()
