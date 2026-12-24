# Private AI Engine
#
# Copyright 2026 Nexterday (https://github.com/Nexterday)
# Licensed under the PolyForm Noncommercial License 1.0.0, see the file LICENSE.

"""The HTTP interface, described in docs/INTERFACE.md."""

import hmac
import json
import logging
import os
import re
import shutil
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import INTERFACE, VERSION, tasks
from .errors import Refused, where
from .state import MAX_STATE, Signer
from .tuning import examples, workshop
from .video import render, studio

MAX_REQUEST = 4 * 1024 * 1024
MAX_TRAINING = 32 * 1024 * 1024
MIN_KEY = 16
BUSY = 32
CONNECTIONS = 128
TASK = re.compile(r'/v1/tasks/([a-z][a-z0-9_.-]{0,63})')
FORM = re.compile(r'multipart/form-data; *boundary="?([A-Za-z0-9\'()+_,./:=?-]{1,70})"?')

log = logging.getLogger('engine')


def read_json(raw):
    """An object from JSON."""
    try:
        data = json.loads(raw.decode('utf-8'))
    except (ValueError, RecursionError) as error:
        raise Refused(400, 'The request is no JSON') from error
    if not isinstance(data, dict):
        raise Refused(400, 'The request must be an object')
    return data


class Server(ThreadingHTTPServer):
    """A server that writes no text of a request to the log, also when something goes wrong."""

    daemon_threads = True

    def __init__(self, *args, **options):
        super().__init__(*args, **options)
        # Every connection has a thread, also one that never sends a key.
        self.connections = threading.BoundedSemaphore(CONNECTIONS)

    def process_request(self, request, client_address):
        if not self.connections.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except BaseException:
            self.connections.release()
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self.connections.release()

    def handle_error(self, request, client_address):
        log.warning('A connection ended early: %s', where(sys.exc_info()[1]))


class Handler(BaseHTTPRequestHandler):
    """Answers requests."""

    protocol_version = 'HTTP/1.1'
    server_version = 'PrivateAIEngine/' + VERSION
    sys_version = ''
    timeout = 60

    def answer(self, data, status=200):
        body = json.dumps(data, ensure_ascii=False).encode('utf-8', 'replace')
        self.send_response(status)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        if self.close_connection:
            self.send_header('Connection', 'close')
        self.end_headers()
        self.wfile.write(body)
        return len(body)

    def serve(self, action):
        # A body that was not read would be taken for the next request.
        self.close_connection = True
        try:
            self.authorize()
            action()
        except Refused as error:
            self.answer({'error': str(error), 'code': error.code}, error.status)
        except (ConnectionError, TimeoutError):
            log.info('The connection was lost')
        except Exception as error:
            log.error('Request failed: %s', where(error))
            self.answer({'error': 'Unexpected error, see the log of the engine', 'code': 'internal'}, 500)

    def authorize(self):
        sent = self.headers.get('Authorization', '')
        if not hmac.compare_digest(sent.encode('utf-8', 'replace'), b'Bearer ' + self.server.key.encode('utf-8')):
            raise Refused(401, 'The access key is wrong', 'key')

    def do_GET(self):
        self.serve(self.get)

    def do_POST(self):
        self.serve(self.post)

    def do_DELETE(self):
        self.serve(self.delete)

    def get(self):
        if self.path == '/v1/status':
            self.answer(self.status())
        elif self.path == '/status':
            self.answer({'version': studio.VERSION, 'renderers': studio.RENDERERS if self.server.studio else []})
        elif self.path.startswith('/v1/trainings/'):
            self.answer(self.trainings().get(self.training_id()))
        elif self.path.endswith('/file'):
            self.send_video(self.videos().get(self.video_path('/file')))
        else:
            video = self.videos().get(self.video_path())
            self.answer({key: video[key] for key in ('status', 'progress', 'error')})

    def post(self):
        if self.path == '/videos':
            self.add_video()
            return
        if self.path == '/v1/trainings':
            trainings = self.trainings()
            self.answer({'id': trainings.add(read_json(self.body(MAX_TRAINING)))})
            return
        found = TASK.fullmatch(self.path)
        if not found:
            raise Refused(404, 'There is nothing at this address', 'address')
        self.do_task(found.group(1))

    def delete(self):
        if self.path.startswith('/v1/trainings/'):
            self.trainings().remove(self.training_id())
        else:
            self.videos().remove(self.video_path())
        self.answer({})

    def length(self, most):
        """Length of the body."""
        length = self.headers.get('Content-Length', '')
        if self.headers.get('Transfer-Encoding') or not re.fullmatch('[0-9]{1,12}', length):
            raise Refused(411, 'A body with a known length is needed')
        if not 0 < int(length) <= most:
            raise Refused(413, 'The request is empty or too large', 'too_large')
        return int(length)

    def body(self, most=MAX_REQUEST):
        """The whole body of a request."""
        length = self.length(most)
        raw = self.rfile.read(length)
        if len(raw) < length:
            raise ConnectionError()
        return raw

    # Status and tasks.

    def status(self):
        return {
            'name': 'privateai-engine',
            'version': VERSION,
            'interface': INTERFACE,
            'tasks': tasks.describe(self.server.tasks),
            'video': {'available': bool(self.server.studio), 'renderers': studio.RENDERERS if self.server.studio else []},
            'tuning': {'available': bool(self.server.workshop), 'least': examples.LEAST, 'most': examples.MOST,
                       'bases': self.server.workshop.models() if self.server.workshop else []},
            'limits': {'request': MAX_REQUEST, 'state': MAX_STATE, 'training': MAX_TRAINING},
        }

    def do_task(self, name):
        task = self.server.tasks.get(name)
        if not task:
            raise Refused(404, 'This engine does not have the task', 'unknown_task')
        begin, raw = time.monotonic(), self.body()
        length = len(raw)
        if not self.server.places.acquire(blocking=False):
            raise Refused(503, 'The engine is busy, please try again', 'busy')
        try:
            step, data = tasks.run(task, read_json(raw), self.server.signer)
        except Refused as error:
            log.info('Task %s refused: %s, %d bytes', task.name, error.code, length)
            raise
        except Exception as error:
            log.error('Task %s failed: %s, %d bytes', task.name, where(error), length)
            raise Refused(500, 'Unexpected error, see the log of the engine', 'internal') from error
        finally:
            self.server.places.release()
        sent = self.answer(data)
        log.info('Task %s step %d: %s, %d bytes in, %d bytes out, %d ms', task.name, step, 'result' if 'result' in data else 'ask',
                 length, sent, 1000 * (time.monotonic() - begin))

    # Trainings.

    def trainings(self):
        if not self.server.workshop:
            raise Refused(503, 'This engine trains no models. It needs a folder with models and some libraries for that', 'no_tuning')
        return self.server.workshop

    def training_id(self):
        found = re.fullmatch('/v1/trainings/(' + workshop.ID.pattern + ')', self.path)
        if not found:
            raise Refused(404, 'There is nothing at this address', 'address')
        return found.group(1)

    # Videos.

    def videos(self):
        if not self.server.studio:
            raise Refused(503, 'This engine makes no videos. It needs Firefox and FFmpeg for that', 'no_video')
        return self.server.studio

    def video_path(self, suffix=''):
        found = re.fullmatch('/videos/(' + studio.ID.pattern + ')' + suffix, self.path)
        if not found:
            raise Refused(404, 'There is nothing at this address', 'address')
        return found.group(1)

    def add_video(self):
        videos, found = self.videos(), FORM.fullmatch(self.headers.get('Content-Type', ''))
        if not found:
            raise Refused(411, 'A form with a known length is needed')
        left = self.length(self.server.limit)
        with tempfile.NamedTemporaryFile(dir=videos.folder) as body:
            while left:
                piece = self.rfile.read(min(left, 1 << 20))
                if not piece:
                    raise ConnectionError()
                body.write(piece)
                left -= len(piece)
            body.flush()
            videoid = videos.add(body.name, found.group(1).encode('ascii'))
        self.answer({'id': videoid})

    def send_video(self, video):
        if video['status'] != 'done':
            raise Refused(409, 'The video is not finished', 'not_finished')
        with open(video['file'], 'rb') as source:
            self.send_response(200)
            self.send_header('Content-Type', 'video/mp4')
            self.send_header('Content-Length', str(os.fstat(source.fileno()).st_size))
            self.send_header('Connection', 'close')
            self.end_headers()
            shutil.copyfileobj(source, self.wfile, 1 << 20)

    def log_message(self, format, *args):
        """Addresses are not logged: a wrong one can hold anything."""


def create_server(host, port, key, folder=None, limit=512 * 1024 * 1024, offered=None, shop=None):
    """A server that is ready to run. Without a folder it makes no videos, without a workshop it trains no models."""
    if len(key) < MIN_KEY:
        raise ValueError(f'ENGINE_KEY must have at least {MIN_KEY} characters')
    server = Server((host, port), Handler)
    server.key = key
    server.signer = Signer(key)
    server.tasks = tasks.TASKS if offered is None else offered
    server.places = threading.BoundedSemaphore(BUSY)
    server.limit = limit
    server.studio = studio.Studio(folder) if folder else None
    if server.studio:
        server.studio.start()
    server.workshop = shop
    if shop:
        shop.start()
    return server


def wants_video(choice):
    """Whether this engine makes videos: yes, no, or auto for whenever the programs are there."""
    if choice not in ('auto', 'yes', 'no'):
        raise ValueError('ENGINE_VIDEO must be auto, yes or no')
    missing = render.missing() if choice != 'no' else []
    if choice == 'yes' and missing:
        raise ValueError('ENGINE_VIDEO is yes, but these programs are missing: ' + ', '.join(missing))
    if missing:
        log.info('No videos, because these programs are missing: %s', ', '.join(missing))
    return choice != 'no' and not missing


def open_workshop(setting):
    """The workshop for models, when a folder with models was named. Naming one without the libraries is a mistake."""
    bases = setting('ENGINE_TUNE_MODELS')
    if not bases:
        return None
    if not os.path.isdir(bases):
        raise ValueError('ENGINE_TUNE_MODELS is no folder')
    missing = workshop.missing()
    if missing:
        raise ValueError('ENGINE_TUNE_MODELS is set, but these libraries are missing: ' + ', '.join(missing))
    output = setting('ENGINE_TUNE_OUTPUT')
    if not output:
        raise ValueError('ENGINE_TUNE_OUTPUT is missing, the folder for trained models')
    return workshop.Workshop(bases, output, int(setting('ENGINE_TUNE_HOURS', '12')))


def main():
    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(message)s')
    setting = os.environ.get
    try:
        video = wants_video(setting('ENGINE_VIDEO', 'auto'))
        folder = setting('ENGINE_DATA') or os.path.join(tempfile.gettempdir(), 'privateai-engine')
        server = create_server(setting('ENGINE_HOST', '127.0.0.1'), int(setting('ENGINE_PORT', '8090')), setting('ENGINE_KEY', ''),
                               folder if video else None, int(setting('ENGINE_MAX_MB', '512')) * 1024 * 1024, shop=open_workshop(setting))
    except (ValueError, OSError) as error:
        sys.exit(f'The engine cannot start: {error}')
    log.info('Private AI Engine %s listens on %s:%d, tasks: %s, videos: %s, training: %s', VERSION, *server.server_address[:2],
             ', '.join(server.tasks), 'yes' if video else 'no', 'yes' if server.workshop else 'no')
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
