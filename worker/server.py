# Video worker of Private AI
#
# Copyright 2026 Nexterday (https://github.com/Nexterday)
# Licensed under the PolyForm Noncommercial License 1.0.0, see the file LICENSE of the worker.

"""The video worker: a small HTTP server that takes storyboards and makes one video after the other.

It needs only Python, Firefox and FFmpeg. See README.md for the interface and the settings.
"""

import hmac
import json
import logging
import math
import mmap
import os
import pathlib
import queue
import re
import secrets
import shutil
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import render
import slides

VERSION = '1.1.0'
MAX_SCENES = 60
MAX_SECONDS = 600
MAX_JSON = 4 * 1024 * 1024
MAX_PICTURE = 50 * 1024 * 1024
CLIP = 'video/mp4'
MAX_WAITING = 50
KEEP = 24 * 3600
ID = re.compile(r'[A-Za-z0-9_-]{32}')
NAME = re.compile(r'[a-z]{1,20}[0-9]{1,4}')
FORM = re.compile(r'multipart/form-data; *boundary="?([A-Za-z0-9\'()+_,./:=?-]{1,70})"?')

log = logging.getLogger('videoworker')


class Refused(Exception):
    """A request that cannot be served."""

    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


def file_type(start):
    """Type of a picture or clip from its first bytes, None for anything else."""
    if start.startswith(b'\x89PNG\r\n\x1a\n'):
        return 'image/png'
    if start.startswith(b'\xff\xd8\xff'):
        return 'image/jpeg'
    if start[:6] in (b'GIF87a', b'GIF89a'):
        return 'image/gif'
    if start[:4] == b'RIFF' and start[8:12] == b'WEBP':
        return 'image/webp'
    if start[4:8] == b'ftyp':
        return CLIP
    return None


def text(value, length):
    """A plain text without control characters."""
    if not isinstance(value, str):
        raise Refused(400, 'A text is missing')
    return ''.join(c for c in value if c.isprintable())[:length]


def amount(value, low=-1e12, high=1e12):
    """A finite number in a range."""
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or not low <= value <= high:
        raise Refused(400, 'A number is missing or out of range')
    return float(value)


def rows(value, most, least=0):
    """A list with a limited length."""
    if not isinstance(value, list) or not least <= len(value) <= most:
        raise Refused(400, 'A list is missing or has a wrong length')
    return value


def check_drawing(raw):
    """A drawing with only what will be drawn."""
    if not isinstance(raw, dict) or raw.get('kind') not in slides.DRAWINGS:
        raise Refused(400, 'Unknown kind of drawing')
    kind = raw['kind']
    drawing = {'kind': kind, 'xlabel': text(raw.get('xlabel', ''), 80), 'ylabel': text(raw.get('ylabel', ''), 80),
               'items': [], 'points': []}
    if kind == 'plot':
        for point in rows(raw.get('points'), 200, 2):
            x, y = rows(point, 2, 2)
            drawing['points'].append((amount(x), amount(y)))
        drawing['points'].sort(key=lambda point: point[0])
        if drawing['points'][0][0] == drawing['points'][-1][0]:
            raise Refused(400, 'A curve needs different values of x')
        return drawing
    for item in rows(raw.get('items'), 12, 3 if kind == 'cycle' else 1):
        if not isinstance(item, dict):
            raise Refused(400, 'An item of a drawing is wrong')
        value = amount(item.get('value', 0), 0) if kind == 'bars' else 0
        drawing['items'].append({'label': text(item.get('label'), 100), 'text': text(item.get('text', ''), 300), 'value': value})
    return drawing


def check_scene(raw, files):
    """A scene with only what is used."""
    if not isinstance(raw, dict) or raw.get('type') not in ('slide', 'diagram', 'image', 'clip'):
        raise Refused(400, 'Unknown kind of scene')
    scene = {
        'type': raw['type'],
        'title': text(raw.get('title'), 200),
        'points': [text(point, 300) for point in rows(raw.get('points', []), 10)],
        'drawing': check_drawing(raw.get('drawing')) if raw['type'] == 'diagram' else None,
        'image': None,
        'clip': None,
        'label': text(raw.get('label', ''), 80),
        'sound': raw.get('sound'),
        'lead': amount(raw.get('lead', 0), 0, 10),
        'duration': amount(raw.get('duration'), 0.2, MAX_SECONDS),
    }
    if raw['type'] in ('image', 'clip'):
        name = raw.get(raw['type'])
        found = files.get(name, (None, None))[1] if isinstance(name, str) else None
        if found is None or (found == CLIP) != (raw['type'] == 'clip'):
            raise Refused(400, 'A picture or clip is missing, or is no PNG, JPEG, GIF, WebP or MP4')
        scene[raw['type']] = name
    if scene['sound'] is not None and (not isinstance(scene['sound'], str) or scene['sound'] not in files):
        raise Refused(400, 'A sound is missing')
    return scene


def check_storyboard(raw, files):
    """A storyboard with only what is used."""
    if not isinstance(raw, dict) or raw.get('version') != 1:
        raise Refused(400, 'This worker needs a storyboard of version 1')
    language = raw.get('language', '')
    return {
        'language': language if isinstance(language, str) and re.fullmatch('[a-z]{2,3}', language) else '',
        'direction': 'rtl' if raw.get('direction') == 'rtl' else 'ltr',
        'scenes': [check_scene(scene, files) for scene in rows(raw.get('scenes'), MAX_SCENES, 1)],
    }


def read_form(path, boundary, folder):
    """Read a form from a file without loading it into memory. Returns the storyboard and the files by name."""
    storyboard, files = None, {}
    mark = b'\r\n--' + boundary
    with open(path, 'rb') as source, mmap.mmap(source.fileno(), 0, access=mmap.ACCESS_READ) as data:
        # The first mark has no line break before it.
        if data[:len(mark) - 2] != mark[2:]:
            raise Refused(400, 'The form cannot be read')
        position = len(mark) - 2
        while data[position:position + 2] == b'\r\n':
            head_end = data.find(b'\r\n\r\n', position)
            end = data.find(mark, head_end + 4 - 2)
            if head_end < 0 or end < 0 or head_end - position > 4096:
                raise Refused(400, 'The form cannot be read')
            head = data[position:head_end].decode('utf-8', 'replace')
            found = re.search(r'(?i)content-disposition:[^\r\n]*?\bname="([^"\r\n]*)"', head)
            name, start = found.group(1) if found else '', head_end + 4
            if name == 'storyboard':
                if end - start > MAX_JSON:
                    raise Refused(413, 'The storyboard is too large')
                try:
                    storyboard = json.loads(data[start:end])
                except (ValueError, RecursionError) as error:
                    raise Refused(400, 'The storyboard is no JSON') from error
            elif NAME.fullmatch(name) and len(files) < 2 * MAX_SCENES and name not in files:
                mimetype = file_type(data[start:start + 16])
                if mimetype and end - start > MAX_PICTURE:
                    raise Refused(413, 'A picture or clip is too large')
                target = folder / name
                with open(target, 'wb') as output:
                    for at in range(start, end, 1 << 20):
                        output.write(data[at:min(end, at + (1 << 20))])
                files[name] = (target, mimetype)
            else:
                raise Refused(400, 'Unknown field in the form')
            position = end + len(mark)
        if data[position:position + 2] != b'--':
            raise Refused(400, 'The form cannot be read')
    return storyboard, files


class Studio:
    """Keeps the videos and makes them one after the other."""

    def __init__(self, folder):
        self.folder = pathlib.Path(folder).resolve()
        self.folder.mkdir(parents=True, exist_ok=True)
        self.videos = {}
        self.lock = threading.Lock()
        self.waiting = queue.Queue()
        # Nothing is remembered over a restart. Only folders this server made are removed.
        for old in self.folder.iterdir():
            if old.is_dir() and not old.is_symlink() and ID.fullmatch(old.name):
                shutil.rmtree(old, ignore_errors=True)

    def start(self):
        threading.Thread(target=self.work, daemon=True).start()

    def add(self, body, boundary):
        """Take a video from the form in a file."""
        self.clean()
        with self.lock:
            if sum(video['status'] in ('queued', 'working') for video in self.videos.values()) >= MAX_WAITING:
                raise Refused(503, 'Too many videos are waiting')
        videoid = secrets.token_urlsafe(24)
        folder = self.folder / videoid
        folder.mkdir()
        try:
            raw, files = read_form(body, boundary, folder)
            storyboard = check_storyboard(raw, files)
        except BaseException:
            shutil.rmtree(folder, ignore_errors=True)
            raise
        video = {'status': 'queued', 'progress': 0, 'error': '', 'time': time.time(), 'storyboard': storyboard, 'files': files}
        video['renderer'] = render.Renderer(folder, lambda percent: video.update(progress=percent))
        with self.lock:
            self.videos[videoid] = video
        self.waiting.put(videoid)
        return videoid

    def get(self, videoid):
        with self.lock:
            video = self.videos.get(videoid)
        if not video:
            raise Refused(404, 'There is no such video')
        return video

    def remove(self, videoid):
        """Forget a video. The folder of one that is being made is removed by the thread that makes it."""
        with self.lock:
            video = self.videos.pop(videoid, None)
            if not video:
                raise Refused(404, 'There is no such video')
            working = video['status'] == 'working'
            video['renderer'].cancel()
        if not working:
            shutil.rmtree(self.folder / videoid, ignore_errors=True)

    def clean(self):
        """Remove videos nobody fetched."""
        with self.lock:
            old = [videoid for videoid, video in self.videos.items()
                   if video['status'] in ('done', 'failed') and video['time'] < time.time() - KEEP]
        for videoid in old:
            try:
                self.remove(videoid)
            except Refused:
                pass

    def work(self):
        while True:
            videoid = self.waiting.get()
            with self.lock:
                video = self.videos.get(videoid)
                if not video:
                    continue
                video['status'] = 'working'
            self.make(videoid, video)

    def make(self, videoid, video):
        folder, begin = self.folder / videoid, time.time()
        try:
            result = video['renderer'].make(video['storyboard'], video['files'])
            outcome = {'status': 'done', 'progress': 100, 'file': result}
            log.info('Video finished after %d seconds', time.time() - begin)
        except render.Cancelled:
            outcome = {'status': 'failed', 'error': 'Cancelled'}
        except render.RenderError as error:
            log.error('Video failed: %s', error)
            outcome = {'status': 'failed', 'error': str(error)[:500]}
        except Exception:  # The next video must not suffer from this one.
            log.exception('Video failed')
            outcome = {'status': 'failed', 'error': 'Unexpected error, see the log of the worker'}
        with self.lock:
            video.update(outcome, time=time.time(), storyboard=None, files=None)
            known = videoid in self.videos
        for path in folder.iterdir() if known else [folder]:
            if path != outcome.get('file'):
                shutil.rmtree(path, ignore_errors=True) if path.is_dir() else path.unlink(missing_ok=True)


class Handler(BaseHTTPRequestHandler):
    """The HTTP interface."""

    protocol_version = 'HTTP/1.1'
    server_version = 'VideoWorker/' + VERSION
    sys_version = ''
    timeout = 60

    def answer(self, data, status=200):
        body = json.dumps(data).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(body)))
        if self.close_connection:
            self.send_header('Connection', 'close')
        self.end_headers()
        self.wfile.write(body)

    def serve(self, action):
        # A body that was not read would be taken for the next request.
        self.close_connection = True
        try:
            if self.path != '/status' or self.server.key:
                self.authorize()
            action()
        except Refused as error:
            self.answer({'error': str(error)}, error.status)
        except (ConnectionError, TimeoutError):
            log.info('The connection was lost')
        except Exception:
            log.exception('Request failed')
            self.answer({'error': 'Unexpected error, see the log of the worker'}, 500)

    def authorize(self):
        sent = self.headers.get('Authorization', '')
        if self.server.key and not hmac.compare_digest(sent.encode('utf-8'), b'Bearer ' + self.server.key.encode('utf-8')):
            raise Refused(401, 'The API key is wrong')

    def video_path(self, suffix=''):
        found = re.fullmatch('/videos/(' + ID.pattern + ')' + suffix, self.path)
        if not found:
            raise Refused(404, 'There is nothing at this address')
        return found.group(1)

    def do_GET(self):
        self.serve(self.get)

    def do_POST(self):
        self.serve(self.post)

    def do_DELETE(self):
        self.serve(self.delete)

    def get(self):
        if self.path == '/status':
            self.answer({'version': VERSION, 'renderers': ['slides', 'clips']})
        elif self.path.endswith('/file'):
            self.send_video(self.server.studio.get(self.video_path('/file')))
        else:
            video = self.server.studio.get(self.video_path())
            self.answer({key: video[key] for key in ('status', 'progress', 'error')})

    def post(self):
        if self.path != '/videos':
            raise Refused(404, 'There is nothing at this address')
        found = FORM.fullmatch(self.headers.get('Content-Type', ''))
        length = self.headers.get('Content-Length', '')
        if not found or self.headers.get('Transfer-Encoding') or not re.fullmatch('[0-9]{1,12}', length):
            raise Refused(411, 'A form with a known length is needed')
        left = int(length)
        if not 0 < left <= self.server.limit:
            raise Refused(413, 'The material is too large')
        with tempfile.NamedTemporaryFile(dir=self.server.studio.folder) as body:
            while left:
                piece = self.rfile.read(min(left, 1 << 20))
                if not piece:
                    raise ConnectionError()
                body.write(piece)
                left -= len(piece)
            body.flush()
            videoid = self.server.studio.add(body.name, found.group(1).encode('ascii'))
        self.answer({'id': videoid})

    def delete(self):
        self.server.studio.remove(self.video_path())
        self.answer({})

    def send_video(self, video):
        if video['status'] != 'done':
            raise Refused(409, 'The video is not finished')
        with open(video['file'], 'rb') as source:
            self.send_response(200)
            self.send_header('Content-Type', 'video/mp4')
            self.send_header('Content-Length', str(os.fstat(source.fileno()).st_size))
            self.send_header('Connection', 'close')
            self.end_headers()
            shutil.copyfileobj(source, self.wfile, 1 << 20)

    def log_message(self, format, *args):
        log.debug(format, *args)


def create_server(host, port, folder, key='', limit=512 * 1024 * 1024):
    """A server that is ready to run."""
    server = ThreadingHTTPServer((host, port), Handler)
    server.daemon_threads = True
    server.studio = Studio(folder)
    server.key = key
    server.limit = limit
    server.studio.start()
    return server


def main():
    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(message)s')
    setting = os.environ.get
    server = create_server(setting('VIDEOWORKER_HOST', '127.0.0.1'), int(setting('VIDEOWORKER_PORT', '8090')),
                           setting('VIDEOWORKER_DATA', '/tmp/videoworker'), setting('VIDEOWORKER_KEY', ''),
                           int(setting('VIDEOWORKER_MAX_MB', '512')) * 1024 * 1024)
    log.info('Video worker %s listens on %s:%d', VERSION, *server.server_address[:2])
    server.serve_forever()


if __name__ == '__main__':
    main()
