# Video worker of Private AI
#
# Copyright 2026 Nexterday (https://github.com/Nexterday)
# Licensed under the PolyForm Noncommercial License 1.0.0, see the file LICENSE of the worker.

"""Tests of the video worker. Run them with: python3 -m unittest discover -s worker/tests

Tests that make a real video need Firefox and FFmpeg. They are skipped when one of them is missing, unless VIDEOWORKER_FULL is set.
"""

import http.client
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import unittest.mock
import wave

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

import render  # noqa: E402
import server  # noqa: E402
import slides  # noqa: E402

BROWSER = os.environ.get('VIDEOWORKER_BROWSER', 'firefox-esr')
COMPLETE = bool(shutil.which(BROWSER) and shutil.which('ffmpeg'))
PNG = bytes.fromhex('89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c4890000000d49444154789c6360f8cfc0f01f0005000'
                    '1ff89993d1d0000000049454e44ae426082')


def scene(**changes):
    return {'type': 'slide', 'title': 'Rain', 'points': ['Sun', 'Sea'], 'drawing': None, 'image': None, 'clip': None, 'label': '',
            'sound': None, 'lead': 0.4, 'duration': 2.0, **changes}


def storyboard(*scenes, **changes):
    return {'version': 1, 'title': 'Rain', 'language': 'en', 'direction': 'ltr', 'scenes': list(scenes) or [scene()], **changes}


def items(count, text='Some words about it'):
    return [{'label': f'Item {i}', 'text': text, 'value': i} for i in range(count)]


def drawing(kind, count=4):
    points = [[i, i * i / 10] for i in range(12)] if kind == 'plot' else []
    return {'kind': kind, 'items': items(count), 'points': points, 'xlabel': 'Time', 'ylabel': 'Amount'}


def form(board, files=None, boundary='mark'):
    parts = [('storyboard', json.dumps(board).encode() if not isinstance(board, bytes) else board), *(files or {}).items()]
    body = b''.join(f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"; filename="{name}"\r\nContent-Length: '
                    f'{len(data)}\r\n\r\n'.encode() + data + b'\r\n' for name, data in parts)
    return body + f'--{boundary}--\r\n'.encode()


class Fake(render.Renderer):
    """Makes a file at once, or waits until it is cancelled."""

    waits = False

    def make(self, board, files):
        self.progress(50)
        while self.waits and not self.cancelled:
            time.sleep(0.01)
        if self.cancelled:
            raise render.Cancelled()
        if board['scenes'][0]['title'] == 'broken':
            raise render.RenderError('ffmpeg failed')
        path = self.folder / 'video.mp4'
        path.write_bytes(b'\0\0\0\x14ftypisom')
        return path


class ServerCase(unittest.TestCase):
    key = ''
    fake = True

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = pathlib.Path(folder.name)
        if self.fake:
            before = render.Renderer
            render.Renderer = Fake
            self.addCleanup(setattr, render, 'Renderer', before)
        self.addCleanup(setattr, Fake, 'waits', False)
        self.server = server.create_server('127.0.0.1', 0, folder.name, self.key, 200000)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def call(self, method, path, body=None, headers=None):
        connection = http.client.HTTPConnection('127.0.0.1', self.server.server_address[1], timeout=20)
        kind = {'Content-Type': 'multipart/form-data; boundary=mark'} if body is not None else {}
        connection.request(method, path, body, {**kind, **(headers or {})})
        answer = connection.getresponse()
        data = answer.read()
        connection.close()
        return answer.status, json.loads(data) if answer.headers['Content-Type'] == 'application/json' else data

    def add(self, board=None, files=None):
        status, data = self.call('POST', '/videos', form(board or storyboard(), files))
        self.assertEqual(200, status, data)
        return '/videos/' + data['id']

    def wait(self, path, *statuses, seconds=10):
        end = time.time() + seconds
        while time.time() < end:
            data = self.call('GET', path)[1]
            if data['status'] in (statuses or ('done', 'failed')):
                return data
            time.sleep(0.02)
        self.fail(f'Still {data}')


class InterfaceTest(ServerCase):
    def test_life_of_a_video(self):
        self.assertEqual((200, {'version': server.VERSION, 'renderers': ['slides', 'clips']}), self.call('GET', '/status'))
        path = self.add(files={'sound0': b'mp3', 'image1': PNG})
        self.assertEqual({'status': 'done', 'progress': 100, 'error': ''}, self.wait(path))
        status, data = self.call('GET', path + '/file')
        self.assertEqual((200, b'ftyp'), (status, data[4:8]))
        folder = self.folder / path.split('/')[-1]
        self.assertEqual(['video.mp4'], [entry.name for entry in folder.iterdir()])
        self.assertEqual(200, self.call('DELETE', path)[0])
        self.assertFalse(folder.exists())
        for method, address in (('GET', path), ('GET', path + '/file'), ('DELETE', path)):
            self.assertEqual(404, self.call(method, address)[0])

    def test_failure_is_reported(self):
        with self.assertLogs('videoworker', 'ERROR'):
            path = self.add(storyboard(scene(title='broken')))
            self.assertEqual({'status': 'failed', 'progress': 50, 'error': 'ffmpeg failed'}, self.wait(path))
        self.assertEqual(409, self.call('GET', path + '/file')[0])

    def test_cancel(self):
        Fake.waits = True
        first, second = self.add(), self.add()
        self.wait(first, 'working')
        self.assertEqual('queued', self.call('GET', second)[1]['status'])
        for path in (second, first):
            self.assertEqual(200, self.call('DELETE', path)[0])
        end = time.time() + 5
        while list(self.folder.iterdir()) and time.time() < end:
            time.sleep(0.02)
        self.assertEqual([], list(self.folder.iterdir()))
        Fake.waits = False
        self.assertEqual('done', self.wait(self.add())['status'])

    def test_old_videos_go(self):
        path = self.add()
        self.wait(path)
        self.server.studio.videos[path.split('/')[-1]]['time'] -= server.KEEP + 1
        self.add()
        self.assertEqual(404, self.call('GET', path)[0])

    def test_restart_removes_only_own_folders(self):
        (self.folder / ('a' * 32)).mkdir()
        (self.folder / 'something else').mkdir()
        server.Studio(self.folder)
        self.assertEqual(['something else'], [entry.name for entry in self.folder.iterdir()])

    def test_wrong_requests(self):
        wrong = [
            (400, form(b'{"version": 1')),
            (400, form(storyboard(version=2))),
            (400, form(storyboard(scenes=[]))),
            (400, form(storyboard(*[scene()] * (server.MAX_SCENES + 1)))),
            (400, form(storyboard(scene(type='script')))),
            (400, form(storyboard(scene(title=None)))),
            (400, form(storyboard(scene(duration='1')))),
            (400, form(storyboard(scene(duration=1e9)))),
            (400, form(storyboard(scene(sound='sound0')))),
            (400, form(storyboard(scene(sound=['x'])))),
            (400, form(storyboard(scene(type='image', image='image0')), {'image0': b'<svg onload="x">'})),
            (400, form(storyboard(scene(type='image', image='clip0')), {'clip0': b'\0\0\0\x14ftypisom'})),
            (400, form(storyboard(scene(type='clip', clip='clip0')), {'clip0': PNG})),
            (400, form(storyboard(scene(type='clip', clip=['clip0'])))),
            (400, form(storyboard(scene(type='diagram')))),
            (400, form(storyboard(scene(type='diagram', drawing={'kind': '__class__'})))),
            (400, form(storyboard(scene(type='diagram', drawing=drawing('cycle', 2))))),
            (400, form(storyboard(), {'../sound': b'x'})),
            (400, form(storyboard(), {'log.txt': b'x'})),
            (400, form(storyboard())[:-20]),
            (400, b'nonsense'),
            (413, b'x' * 200001),
        ]
        for expected, body in wrong:
            with self.subTest(body=body[:200]):
                self.assertEqual(expected, self.call('POST', '/videos', body)[0])
        self.assertEqual(411, self.call('POST', '/videos', b'{}', {'Content-Type': 'application/json'})[0])
        for path in ('/', '/videos', '/videos/../../etc/passwd', '/videos/' + 'a' * 32 + '/log.txt'):
            self.assertEqual(404, self.call('GET', path)[0], path)
        self.assertEqual([], list(self.folder.iterdir()))


class KeyTest(ServerCase):
    key = 'secret'

    def test_key(self):
        for headers in ({}, {'Authorization': 'Bearer wrong'}, {'Authorization': 'secret'}):
            self.assertEqual(401, self.call('GET', '/status', headers=headers)[0])
            self.assertEqual(401, self.call('POST', '/videos', form(storyboard()), headers)[0])
        self.assertEqual(200, self.call('GET', '/status', headers={'Authorization': 'Bearer secret'})[0])


class SlidesTest(unittest.TestCase):
    def test_texts_stay_texts(self):
        evil = '<script>alert(1)</script>"\'&'
        for kind in slides.DRAWINGS:
            raw = drawing(kind)
            raw.update(xlabel=evil, ylabel=evil, items=[{'label': evil, 'text': evil, 'value': 1}] * 3)
            checked = server.check_scene(scene(type='diagram', title=evil, drawing=raw), {})
            page = slides.sheet(slides.frames(checked, 'en', 'ltr'), 'en')
            self.assertNotIn('<script', page)
        page = slides.sheet(slides.frames(server.check_scene(scene(points=[evil]), {}), 'en', 'ltr'), 'en')
        self.assertNotIn('<script', page)
        self.assertIn('&lt;script&gt;', page)

    def test_frames(self):
        self.assertEqual(3, len(slides.frames(scene(), 'en', 'ltr')))
        self.assertEqual(1, len(slides.frames(scene(points=[]), 'en', 'ltr')))
        clip = slides.frames(scene(type='clip', label='<Made by AI>'), 'en', 'ltr')
        self.assertEqual(1, len(clip))
        self.assertIn('&lt;Made by AI&gt;', clip[0])
        for kind in slides.DRAWINGS:
            for count in (3, 7, 12):
                checked = server.check_drawing(drawing(kind, count))
                self.assertGreater(len(slides.frames(scene(type='diagram', drawing=checked), 'de', 'rtl')), 2, kind)

    def test_numbers(self):
        expected = {(1234567, 'en'): '1\u202f234\u202f567', (2.5, 'de'): '2,5', (2.5, 'en'): '2.5', (0, 'en'): '0',
                    (0.00001, 'en'): '0.00001', (1234.5, 'de'): '1\u202f234,5', (-3, 'en'): '-3'}
        for (value, language), result in expected.items():
            self.assertEqual(result, slides.number(value, language))
        self.assertEqual([0, 2, 4, 6, 8, 10], slides.ticks(0, 10))
        self.assertEqual([-1, -0.5, 0, 0.5, 1], slides.ticks(-1, 1))

    def test_lengths(self):
        for duration in (0.2, 1, 3.44, 61.08):
            for elements in (0, 1, 3, 7):
                lengths = render.frame_lengths(scene(duration=duration), elements)
                self.assertEqual(elements + 1, len(lengths))
                self.assertEqual(round(duration * render.FPS), sum(lengths))
                self.assertGreaterEqual(min(lengths), 0)


class BrowserTest(unittest.TestCase):
    def photograph(self, hangs):
        with tempfile.TemporaryDirectory() as name:
            folder = pathlib.Path(name)
            browser = folder / 'browser'
            # Counts its starts, and hangs with a child process as often as it should.
            browser.write_text('#!/bin/sh\necho x >> starts\n'
                               f'if [ $(wc -l < starts) -le {hangs} ]; then sleep 30 & wait; fi\n'
                               'while [ "$1" != --screenshot ]; do shift; done\necho > "$2"\n', encoding='utf-8')
            browser.chmod(0o755)
            (folder / 'page.html').touch()
            with unittest.mock.patch.dict(os.environ, VIDEOWORKER_BROWSER=str(browser)), \
                    unittest.mock.patch.object(render, 'BROWSER_SECONDS', 0.5):
                try:
                    render.Renderer(folder).photograph(folder / 'page.html', 1080)
                finally:
                    self.starts = len((folder / 'starts').read_text().split())

    def test_hanging_browser_gets_another_chance(self):
        begin = time.time()
        self.photograph(2)
        self.assertEqual(3, self.starts)
        with self.assertRaises(render.TooSlow):
            self.photograph(9)
        self.assertEqual(render.BROWSER_TRIES, self.starts)
        self.assertLess(time.time() - begin, 15, 'Programs that the browser started were not stopped.')


class SoundTest(unittest.TestCase):
    def test_scenes_and_sound_stay_together(self):
        with tempfile.TemporaryDirectory() as folder:
            renderer = render.Renderer(pathlib.Path(folder))
            renderer.run = lambda *_: b'\1\1' * render.RATE
            files = {'sound0': (pathlib.Path('sound0'), None)}
            renderer.sound([scene(duration=2, sound='sound0'), scene(duration=1), scene(duration=1.2, sound='sound0')], files)
            with wave.open(folder + '/sound.wav') as track:
                samples = track.readframes(track.getnframes())
        heard = [samples[2 * int(second * render.RATE)] for second in (0.39, 0.41, 1.39, 1.41, 2.5, 3.39, 3.41, 4.19)]
        self.assertEqual([0, 1, 1, 0, 0, 0, 1, 1], heard)
        self.assertEqual(int(4.2 * render.RATE), len(samples) // 2)


@unittest.skipUnless(COMPLETE or os.environ.get('VIDEOWORKER_FULL'), 'Firefox and FFmpeg are needed')
class VideoTest(ServerCase):
    fake = False

    def make(self, scenes, files):
        """Make a video and return a checksum for each of its frames."""
        path = self.add(storyboard(*scenes), files)
        self.assertEqual({'status': 'done', 'progress': 100, 'error': ''}, self.wait(path, seconds=240))
        video = self.folder / 'result.mp4'
        video.write_bytes(self.call('GET', path + '/file')[1])
        seconds = sum(entry['duration'] for entry in scenes)

        def decode(*options):
            command = ['ffmpeg', '-hide_banner', '-i', str(video), *options, 'pipe:1']
            return subprocess.run(command, check=True, capture_output=True)

        pictures = decode('-map', '0:v', '-f', 'framemd5')
        frames = [line.split(b',')[-1] for line in pictures.stdout.splitlines() if not line.startswith(b'#')]
        self.assertEqual(round(seconds * render.FPS), len(frames))
        for expected in (b'Video: h264', b'yuv420p', b'1920x1080', b'25 fps', b'Audio: aac'):
            self.assertIn(expected, pictures.stderr)
        sound = decode('-map', '0:a', '-f', 's16le', '-ac', '1', '-ar', '1000').stdout
        self.assertAlmostEqual(seconds, len(sound) / 2000, delta=0.05)
        keep = os.environ.get('VIDEOWORKER_KEEP')
        if keep:
            shutil.copy(video, pathlib.Path(keep) / f'{self._testMethodName}.mp4')
        return frames

    def test_real_video(self):
        # Silence as MP3: a frame of 96 bytes lasts 24 milliseconds.
        sound = b'\xff\xf3\x44\xc0'.ljust(96, b'\0') * 62
        scenes = [scene(duration=2.72, sound='sound0'), scene(type='image', image='image1', points=[], duration=1.0)]
        scenes += [scene(type='diagram', title=kind, drawing=drawing(kind), duration=1.2) for kind in slides.DRAWINGS]
        self.make(scenes, {'sound0': sound, 'image1': PNG})

    def test_clips(self):
        source = self.folder / 'source.mp4'
        subprocess.run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', 'testsrc=size=832x480:rate=16:duration=1', '-pix_fmt',
                        'yuv420p', str(source)], check=True)
        film = {'type': 'clip', 'clip': 'clip1', 'points': [], 'label': 'Film clip made by AI'}
        scenes = [scene(duration=1.0), scene(**film, duration=2.4), scene(**film, duration=0.6), scene(duration=1.48),
                  scene(**film, duration=0.2)]
        frames = self.make(scenes, {'clip1': source.read_bytes()})
        # The clip lasts one second, so it must go on moving after that.
        self.assertGreater(len(set(frames[55:80])), 8)
        self.assertLess(len(set(frames[104:134])), 30)


if __name__ == '__main__':
    unittest.main()
