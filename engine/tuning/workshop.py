# Private AI Engine
#
# Copyright 2026 Nexterday (https://github.com/Nexterday)
# Licensed under the PolyForm Noncommercial License 1.0.0, see the file LICENSE.

"""Takes trainings and does one after the other, each in a program of its own."""

import importlib.util
import json
import logging
import os
import pathlib
import queue
import re
import secrets
import shutil
import subprocess
import sys
import threading
import time

from ..errors import Refused, where
from . import examples

LIBRARIES = ('torch', 'transformers', 'peft', 'safetensors')
MAX_WAITING = 5
MAX_KEPT = 20
ID = re.compile(r'[a-f0-9]{32}')
NAME = re.compile(r'[A-Za-z0-9][A-Za-z0-9._-]{0,99}')
ERRORS = {
    'memory': 'There is not enough memory for this model. Choose a smaller one, or stop other programs on the graphics card',
    'library': 'A library is missing. PyTorch, Transformers and PEFT are needed',
    'training': 'The training failed, see the log of the engine',
    'time': 'The training took too long and was stopped',
    'restart': 'The engine was restarted during the training',
}

log = logging.getLogger('engine.tuning')


def missing():
    """Libraries that are not installed. Loading them would take seconds and memory, so they are only looked for."""
    return [name for name in LIBRARIES if importlib.util.find_spec(name) is None]


def usable(folder):
    """Whether a folder holds a complete model that needs no program code of its own and is not reduced."""
    try:
        config = json.loads((folder / 'config.json').read_text(encoding='utf-8'))
    except (OSError, ValueError, RecursionError):
        return False
    return isinstance(config, dict) and 'auto_map' not in config and 'quantization_config' not in config \
        and any(folder.glob('*.safetensors')) and (folder / 'tokenizer_config.json').is_file()


class Workshop:
    """Keeps the trainings and does one after the other."""

    def __init__(self, bases, folder, hours=12, command=None):
        self.bases = pathlib.Path(bases).resolve()
        self.folder = pathlib.Path(folder).resolve()
        self.folder.mkdir(parents=True, exist_ok=True)
        self.seconds = hours * 3600
        self.command = command or [sys.executable, '-m', 'engine.tuning.trainer']
        self.lock = threading.Lock()
        self.waiting = queue.Queue()
        self.running = None
        self.runs = {}
        for path in self.folder.iterdir():
            if path.is_dir() and not path.is_symlink() and ID.fullmatch(path.name):
                self.recall(path)

    def recall(self, path):
        """Remember a training from before the start. One that was not finished cannot go on."""
        try:
            run = json.loads((path / 'run.json').read_text(encoding='utf-8'))
            run = {key: run[key] for key in ('status', 'progress', 'error', 'report')}
        except (OSError, ValueError, KeyError, TypeError):
            run = {'status': 'working', 'progress': 0, 'error': '', 'report': None}
        self.runs[path.name] = run
        if run['status'] in ('queued', 'working'):
            self.end(path.name, run, error='restart')

    def start(self):
        threading.Thread(target=self.work, daemon=True).start()

    def models(self):
        """Names of the models that can be trained."""
        if not self.bases.is_dir():
            return []
        return sorted(path.name for path in self.bases.iterdir() if path.is_dir() and NAME.fullmatch(path.name) and usable(path))

    def add(self, data):
        """Take a training from a request."""
        base = data.get('base')
        if not isinstance(base, str) or base not in self.models():
            raise Refused(422, 'This model is not in the folder of the engine, or cannot be trained', 'base')
        job = {**examples.prepare(data), 'base': str(self.bases / base)}
        runid = data.get('id', secrets.token_hex(16))
        if not isinstance(runid, str) or not ID.fullmatch(runid):
            raise Refused(400, 'The id is wrong')
        with self.lock:
            if runid in self.runs:
                # The caller tries again because the answer was lost.
                return runid
            if sum(run['status'] in ('queued', 'working') for run in self.runs.values()) >= MAX_WAITING:
                raise Refused(503, 'Too many trainings are waiting', 'busy')
            if len(self.runs) >= MAX_KEPT:
                raise Refused(409, 'Delete a trained model first, they need much space', 'full')
            run = self.runs[runid] = {'status': 'queued', 'progress': 0, 'error': '', 'report': None}
        path = self.folder / runid
        try:
            path.mkdir(mode=0o700)
            with open(path / 'job.json', 'w', encoding='utf-8', errors='replace') as target:
                json.dump(job, target, ensure_ascii=False)
            self.save(runid, run)
        except Exception:
            # A full disk must not leave examples behind or keep a place in the queue.
            with self.lock:
                self.runs.pop(runid, None)
            shutil.rmtree(path, ignore_errors=True)
            raise
        self.waiting.put(runid)
        return runid

    def get(self, runid):
        with self.lock:
            run = self.runs.get(runid)
            if not run:
                raise Refused(404, 'There is no such training', 'unknown_training')
            return {**run, 'folder': str(self.folder / runid / 'model') if run['status'] == 'done' else ''}

    def remove(self, runid):
        """Forget a training and delete its model. One that is running is stopped."""
        with self.lock:
            run = self.runs.pop(runid, None)
            if not run:
                raise Refused(404, 'There is no such training', 'unknown_training')
            process = self.running if run['status'] == 'working' else None
            if process:
                process.kill()
        if run['status'] != 'working':
            shutil.rmtree(self.folder / runid, ignore_errors=True)

    def save(self, runid, run):
        """Write the state so that a restart does not lose a finished model."""
        path = self.folder / runid / 'run.json'
        path.with_suffix('.new').write_text(json.dumps(run), encoding='utf-8')
        os.replace(path.with_suffix('.new'), path)

    def end(self, runid, run, report=None, error=''):
        """Note the outcome. The examples are deleted in any case, and a model that is not finished as well."""
        path = self.folder / runid
        (path / 'job.json').unlink(missing_ok=True)
        if error:
            shutil.rmtree(path / 'model', ignore_errors=True)
        outcome = {'status': 'failed' if error else 'done', 'progress': run['progress'] if error else 100,
                   'error': ERRORS.get(error, ERRORS['training']) if error else '', 'report': report}
        # Written before anybody hears of it: a restart in between would take a finished model for an interrupted one.
        try:
            self.save(runid, outcome)
        except OSError:
            # A failure needs no note on the disk, a restart finds out by itself. A finished model without one would be lost.
            if not error:
                raise
        with self.lock:
            run.update(outcome)

    def work(self):
        while True:
            runid = self.waiting.get()
            with self.lock:
                run = self.runs.get(runid)
                if run:
                    run['status'] = 'working'
            if not run:
                continue
            try:
                self.train(runid, run)
            except Exception as error:  # The next training must not suffer from this one.
                log.error('Training failed: %s', where(error))
                if runid in self.runs:
                    self.end(runid, run, error='training')
            if runid not in self.runs:
                shutil.rmtree(self.folder / runid, ignore_errors=True)

    def train(self, runid, run):
        begin, report, problem = time.monotonic(), None, ''
        # The program gets no access key, and its libraries are told not to use the internet.
        environment = {key: value for key, value in os.environ.items() if not key.startswith('ENGINE_')}
        environment.update(HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1', HF_HUB_DISABLE_TELEMETRY='1', TOKENIZERS_PARALLELISM='false')
        with self.lock:
            if runid not in self.runs:
                return
            process = self.running = subprocess.Popen(
                [*self.command, str(self.folder / runid)], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL, text=True, encoding='utf-8', errors='replace', env=environment,
                cwd=pathlib.Path(__file__).resolve().parents[2])
        clock = threading.Timer(self.seconds, process.kill)
        clock.daemon = True
        clock.start()
        try:
            with process:
                for line in process.stdout:
                    news = self.read(line)
                    if isinstance(news.get('progress'), int):
                        run['progress'] = max(0, min(99, news['progress']))
                    report = news.get('report') or report
                    if news.get('error'):
                        problem = news['error']
                        log.error('Training failed: %s', str(news.get('kind', ''))[:80])
        finally:
            clock.cancel()
            with self.lock:
                self.running = None
        if runid not in self.runs:
            return
        if process.returncode or not isinstance(report, dict):
            late = time.monotonic() - begin >= self.seconds
            self.end(runid, run, error='time' if late else problem or 'training')
            return
        self.end(runid, run, report=report)
        log.info('Training finished after %d seconds', time.monotonic() - begin)

    @staticmethod
    def read(line):
        """What a line of the program says. Libraries write other lines, which do not count."""
        try:
            news = json.loads(line)
        except (ValueError, RecursionError):
            return {}
        return news if isinstance(news, dict) else {}
