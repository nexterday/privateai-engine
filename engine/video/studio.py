# Private AI Engine
#
# Copyright 2026 Nexterday (https://github.com/Nexterday)
# Licensed under the PolyForm Noncommercial License 1.0.0, see the file LICENSE.

"""Takes storyboards and makes one video after the other. Needs Firefox and FFmpeg."""

import json
import logging
import math
import mmap
import pathlib
import queue
import re
import secrets
import shutil
import threading
import time

from ..errors import Refused, where
from . import render, slides

# Version of the interface below /videos, and what it can put into a video.
VERSION = '1.1.0'
RENDERERS = ['slides', 'clips']
MAX_SCENES = 60
MAX_SECONDS = 600
MAX_JSON = 4 * 1024 * 1024
MAX_PICTURE = 50 * 1024 * 1024
CLIP = 'video/mp4'
MAX_WAITING = 50
KEEP = 24 * 3600
ID = re.compile(r'[A-Za-z0-9_-]{32}')
NAME = re.compile(r'[a-z]{1,20}[0-9]{1,4}')

log = logging.getLogger('engine.video')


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
        raise Refused(400, 'The engine needs a storyboard of version 1')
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
            log.error('Video failed: %s', error.summary)
            outcome = {'status': 'failed', 'error': str(error)[:500]}
        except Exception as error:  # The next video must not suffer from this one.
            log.error('Video failed: %s', where(error))
            outcome = {'status': 'failed', 'error': 'Unexpected error, see the log of the engine'}
        with self.lock:
            video.update(outcome, time=time.time(), storyboard=None, files=None)
            known = videoid in self.videos
        for path in folder.iterdir() if known else [folder]:
            if path != outcome.get('file'):
                shutil.rmtree(path, ignore_errors=True) if path.is_dir() else path.unlink(missing_ok=True)
