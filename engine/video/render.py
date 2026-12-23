# Private AI Engine
#
# Copyright 2026 Nexterday (https://github.com/Nexterday)
# Licensed under the PolyForm Noncommercial License 1.0.0, see the file LICENSE.

"""Turns a checked storyboard into an MP4 file with a headless browser and FFmpeg."""

import math
import os
import shutil
import signal
import subprocess
import wave

from . import slides

FPS = 25
RATE = 48000
FRAMES_PER_SHEET = 10
BROWSER_SECONDS = 60
BROWSER_TRIES = 3
CLIP_FILTER = (
    f'[1:v]fps={FPS},scale={slides.AREA_WIDTH}:{slides.AREA_HEIGHT}:force_original_aspect_ratio=decrease:force_divisible_by=2,'
    f'setsar=1[clip];[0:v][clip]overlay=x={slides.AREA_LEFT}+({slides.AREA_WIDTH}-w)/2:y={slides.AREA_TOP}+({slides.AREA_HEIGHT}-h)/2'
    ',format=yuv420p'
)

PREFERENCES = '''
user_pref("app.normandy.enabled", false);
user_pref("app.update.enabled", false);
user_pref("browser.shell.checkDefaultBrowser", false);
user_pref("datareporting.healthreport.uploadEnabled", false);
user_pref("datareporting.policy.dataSubmissionEnabled", false);
user_pref("network.captive-portal-service.enabled", false);
user_pref("network.connectivity-service.enabled", false);
user_pref("network.proxy.type", 1);
user_pref("network.proxy.http", "127.0.0.1");
user_pref("network.proxy.http_port", 9);
user_pref("network.proxy.ssl", "127.0.0.1");
user_pref("network.proxy.ssl_port", 9);
user_pref("toolkit.telemetry.enabled", false);
user_pref("layout.css.devPixelsPerPx", "1.0");
'''


class RenderError(Exception):
    """The video cannot be made. The message is meant for administrators. The summary holds nothing from the output of a program."""

    def __init__(self, message, summary=None):
        super().__init__(message)
        self.summary = summary or message


class TooSlow(RenderError):
    """A program did not end in time."""


class Cancelled(Exception):
    """Nobody wants the video any more."""


def browser():
    """Name or path of the browser."""
    return os.environ.get('ENGINE_BROWSER', 'firefox-esr')


def missing():
    """Programs that are needed for videos and are not installed."""
    return [name for name in (browser(), 'ffmpeg') if not shutil.which(name)]


class Renderer:
    """Makes one video in its own folder."""

    def __init__(self, folder, progress=lambda percent: None):
        self.folder = folder
        self.progress = progress
        self.process = None
        self.cancelled = False

    def cancel(self):
        """Stop as soon as possible. Called from another thread."""
        self.cancelled = True
        self.kill()

    def kill(self):
        """End the running program together with the programs it started, such as the parts of a browser."""
        process = self.process
        if process and process.poll() is None:
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass

    def run(self, command, timeout, capture=False):
        """Run a program without a shell."""
        if self.cancelled:
            raise Cancelled()
        environment = dict(os.environ, HOME=str(self.folder), MOZ_HEADLESS='1')
        with open(self.folder / 'log.txt', 'ab') as log:
            try:
                self.process = subprocess.Popen(command, cwd=self.folder, env=environment, stdin=subprocess.DEVNULL,
                                                stdout=subprocess.PIPE if capture else log, stderr=log,
                                                start_new_session=True)
            except FileNotFoundError as error:
                raise RenderError(f'{command[0]} is not installed') from error
            if self.cancelled:
                self.kill()
            try:
                output, _ = self.process.communicate(timeout=timeout)
            except subprocess.TimeoutExpired as error:
                self.kill()
                self.process.communicate()
                raise TooSlow(f'{command[0]} took too long') from error
        if self.cancelled:
            raise Cancelled()
        if self.process.returncode != 0:
            tail = (self.folder / 'log.txt').read_bytes()[-400:].decode('utf-8', 'replace').strip()
            raise RenderError(f'{command[0]} failed: {tail}', f'{command[0]} failed')
        return output

    def make(self, storyboard, files):
        """Make the video. Files holds paths, and for pictures also their type, by the names in the storyboard."""
        parts, lengths, clips = [], [], {}
        for scene in storyboard['scenes']:
            image = files[scene['image']] if scene['image'] else None
            pages = slides.frames(scene, storyboard['language'], storyboard['direction'], image)
            if scene['clip']:
                clips[len(parts)] = files[scene['clip']][0]
            parts += pages
            lengths += frame_lengths(scene, len(pages) - 1)
        shots = self.screenshots(parts, storyboard['language'])
        self.sound(storyboard['scenes'], files)
        self.progress(75)
        self.encode(shots, lengths, clips)
        return self.folder / 'video.mp4'

    def screenshots(self, parts, language):
        """Pictures of all frames. The browser takes a while to start, so it shows several at once."""
        shots = []
        for start in range(0, len(parts), FRAMES_PER_SHEET):
            batch = parts[start:start + FRAMES_PER_SHEET]
            page = self.folder / 'sheet.html'
            page.write_text(slides.sheet(batch, language), encoding='utf-8')
            self.photograph(page, slides.HEIGHT * len(batch))
            self.run(['ffmpeg', '-v', 'error', '-y', '-i', 'sheet.png', '-vf',
                      f'crop={slides.WIDTH}:{slides.HEIGHT * len(batch)}:0:0,untile=1x{len(batch)}', '-start_number', str(start),
                      'shot%05d.png'], 180)
            shots += [f'shot{i:05d}.png' for i in range(start, start + len(batch))]
            self.progress(5 + 60 * len(shots) // len(parts))
        return shots

    def photograph(self, page, height):
        """Make a picture of a page. Firefox sometimes hangs when it starts, so it gets another chance with a new profile."""
        profile, picture = self.folder / 'profile', self.folder / 'sheet.png'
        picture.unlink(missing_ok=True)
        for attempt in range(1, BROWSER_TRIES + 1):
            if not profile.exists():
                profile.mkdir()
                (profile / 'user.js').write_text(PREFERENCES, encoding='utf-8')
            try:
                self.run([browser(), '--headless', '--no-remote', '--profile',
                          str(profile), '--screenshot', str(picture), f'--window-size={slides.WIDTH},{height}', page.as_uri()],
                         BROWSER_SECONDS)
            except TooSlow:
                if attempt == BROWSER_TRIES:
                    raise
                shutil.rmtree(profile, ignore_errors=True)
                continue
            if picture.exists():
                return
        raise RenderError('The browser made no picture')

    def sound(self, scenes, files):
        """One sound track for the whole video. Every scene has exactly as many samples as it is seen."""
        with wave.open(str(self.folder / 'sound.wav'), 'wb') as track:
            track.setnchannels(1)
            track.setsampwidth(2)
            track.setframerate(RATE)
            for scene in scenes:
                wanted = frame_count(scene['duration']) * RATE // FPS * 2
                data = b''
                if scene['sound']:
                    path, _ = files[scene['sound']]
                    data = self.run(['ffmpeg', '-v', 'error', '-protocol_whitelist', 'file,pipe', '-f', 'mp3', '-i', str(path),
                                     '-t', str(scene['duration']), '-f', 's16le', '-ac', '1', '-ar', str(RATE), 'pipe:1'],
                                    300, True)
                    data = bytes(2 * int(scene['lead'] * RATE)) + data
                track.writeframesraw(data[:wanted].ljust(wanted, b'\0'))

    def encode(self, shots, lengths, clips):
        """Put pictures, clips and sound together. Clips are paths by the number of the frame they are shown in."""
        total = sum(lengths)
        tune = ['-tune', 'stillimage']
        if clips:
            shots, lengths = self.segments(shots, lengths, clips)
            tune = []
        self.write_list(shots, lengths)
        self.run(['ffmpeg', '-v', 'error', '-y', '-f', 'concat', '-i', 'shots.txt', '-i', 'sound.wav', '-map', '0:v', '-map', '1:a',
                  '-vf', f'fps={FPS},format=yuv420p', '-frames:v', str(total), '-c:v', 'libx264', '-preset', 'veryfast', *tune,
                  '-crf', '21', '-g', str(FPS * 4), '-c:a', 'aac', '-b:a', '128k', '-movflags', '+faststart',
                  '-map_metadata', '-1', 'video.mp4'], max(900, 4 * total // FPS))


    def write_list(self, files, lengths):
        """The order in which FFmpeg shows pictures or segments."""
        lines = ['ffconcat version 1.0']
        for file, length in zip(files, lengths):
            lines += [f'file {file}', f'duration {length / FPS:.6f}']
        if files[-1].endswith('.png'):
            # FFmpeg ignores the duration of a picture at the end.
            lines.append(f'file {files[-1]}')
        (self.folder / 'shots.txt').write_text('\n'.join(lines) + '\n', encoding='utf-8')

    def segments(self, shots, lengths, clips):
        """Turn everything into short videos of the same kind, so that moving and still scenes can follow each other."""
        names, totals, start = [], [], 0
        while start < len(shots):
            end = start + 1
            if start not in clips:
                while end < len(shots) and end not in clips:
                    end += 1
            length = sum(lengths[start:end])
            name = f'segment{len(names):03d}.mp4'
            if start in clips:
                source = [*self.clip_input(shots[start], clips[start]), '-filter_complex', CLIP_FILTER]
            else:
                self.write_list(shots[start:end], lengths[start:end])
                source = ['-f', 'concat', '-i', 'shots.txt', '-vf', f'fps={FPS},format=yuv420p']
            self.run(['ffmpeg', '-v', 'error', '-y', *source, '-frames:v', str(length), '-an', '-c:v', 'libx264', '-preset',
                      'ultrafast', '-crf', '10', '-bf', '0', name], max(600, 8 * length // FPS))
            names.append(name)
            totals.append(length)
            start = end
        return names, totals

    @staticmethod
    def clip_input(shot, clip):
        """A clip that starts again whenever it ends, in front of its frame."""
        return ['-loop', '1', '-framerate', str(FPS), '-i', shot,
                '-protocol_whitelist', 'file,pipe', '-f', 'mov', '-stream_loop', '-1', '-i', str(clip)]


def frame_count(seconds):
    """Whole frames a scene lasts."""
    return max(1, round(seconds * FPS))


def frame_lengths(scene, elements):
    """How many frames each state of a scene is shown. Elements appear evenly while the narrator speaks."""
    total = frame_count(scene['duration'])
    if not elements:
        return [total]
    lead = min(math.ceil(scene['lead'] * FPS), total - 1)
    marks = [lead + (total - lead) * i // elements for i in range(elements)] + [total]
    return [lead] + [after - before for before, after in zip(marks, marks[1:])]
