"""Serve the static site locally with the same gzip negotiation as a static host."""
import argparse
import datetime
import email.utils
import functools
import gzip
import io
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


@functools.lru_cache(maxsize=16)
def compressed(path, revision):
    # mtime and size change the cache key when a render updates its manifest.
    return gzip.compress(path.read_bytes(), compresslevel=5, mtime=0)


def accepts_gzip(header):
    weights = {}
    for item in header.lower().split(','):
        coding, _, parameters = item.strip().partition(';')
        try:
            weights[coding] = float(parameters.strip().removeprefix('q=')) if parameters else 1
        except ValueError:
            weights[coding] = 0
    return weights.get('gzip', weights.get('*', 0)) > 0


class SiteServer(ThreadingHTTPServer):
    # Each viewport can open six HTTP/1 connections as it moves to a new camera.
    request_queue_size = 128


class SiteHandler(SimpleHTTPRequestHandler):
    def send_head(self):
        path = Path(self.translate_path(self.path))
        if path.is_dir() and self.path.partition('?')[0].endswith('/'):
            path /= 'index.html'
        if path.suffix not in {'.js', '.css', '.html', '.json'} or not path.is_file():
            return super().send_head()
        if not accepts_gzip(self.headers.get('Accept-Encoding', '')):
            return super().send_head()
        try:
            stat = path.stat()
        except OSError:
            return super().send_head()
        last_modified = int(stat.st_mtime)
        tag = f'"{stat.st_mtime_ns:x}-{stat.st_size:x}-gzip"'
        etags = self.headers.get('If-None-Match')
        if etags is not None:
            matches = [v.strip().removeprefix('W/') for v in etags.split(',')]
            fresh = tag in matches or '*' in matches
        else:
            try:
                cached = email.utils.parsedate_to_datetime(self.headers.get('If-Modified-Since', ''))
                fresh = cached.tzinfo == datetime.timezone.utc and last_modified <= cached.timestamp()
            except (ValueError, TypeError, OverflowError):
                fresh = False
        if fresh:
            self.send_response(304)
            self.send_header('ETag', tag)
            self.end_headers()
            return None
        try:
            body = compressed(path, (stat.st_mtime_ns, stat.st_size))
        except OSError:
            return super().send_head()
        self.send_response(200)
        self.send_header('ETag', tag)
        self.send_header('Content-Type', self.guess_type(str(path)))
        self.send_header('Content-Encoding', 'gzip')
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Last-Modified', self.date_time_string(stat.st_mtime))
        self.end_headers()
        return io.BytesIO(body)

    def end_headers(self):
        self.send_header('Vary', 'Accept-Encoding')
        super().end_headers()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('port', type=int, nargs='?', default=8080)
    parser.add_argument('--bind', default='127.0.0.1')
    parser.add_argument('--directory', type=Path, default=Path(__file__).resolve().parents[1])
    args = parser.parse_args()
    handler = functools.partial(SiteHandler, directory=str(args.directory))
    with SiteServer((args.bind, args.port), handler) as server:
        print(f'http://{args.bind}:{args.port}/', flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
