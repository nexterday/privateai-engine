# Private AI Engine
#
# Copyright 2026 Nexterday (https://github.com/Nexterday)
# Licensed under the PolyForm Noncommercial License 1.0.0, see the file LICENSE.

"""Tests of the status and the tasks. Run all tests with: python3 -m unittest"""

import http.client
import json
import pathlib
import re
import socket
import threading
import time
import unittest
import unittest.mock

from engine import INTERFACE, VERSION, server, state
from engine.tasks import TASKS
from engine.tasks.base import Ask, Result, Task, message, read_object

KEY = 'a key for these tests'
SECRET = 'Ada Lovelace'


class Pages(Task):
    """Reads one page after the other, as a task for scans would."""

    name = 'pages'
    steps = 3
    images = 3

    def start(self, data, images):
        return self.ask(1, images, [])

    def ask(self, number, images, read):
        return Ask([message('user', f'Read page {number}', [number])], memory={'number': number, 'images': images, 'read': read})

    def resume(self, memory, answer):
        read = memory['read'] + [answer]
        if memory['number'] < memory['images']:
            return self.ask(memory['number'] + 1, memory['images'], read)
        return Result({'pages': read})


class Endless(Task):
    name = 'endless'
    steps = 2

    def start(self, data, images):
        return Ask([message('user', 'Again')])

    def resume(self, memory, answer):
        return Ask([message('user', 'Again')])


class Faulty(Task):
    name = 'faulty'

    def start(self, data, images):
        if data.get('image'):
            return Ask([message('user', 'Read', [7])])
        raise ValueError('It says ' + data['text'])


class TaskCase(unittest.TestCase):
    def setUp(self):
        self.server = self.serve(KEY)

    def serve(self, key):
        tasks = {**TASKS, **{task.name: task for task in (Pages(), Endless(), Faulty())}}
        started = server.create_server('127.0.0.1', 0, key, offered=tasks)
        threading.Thread(target=started.serve_forever, args=(0.01,), daemon=True).start()
        self.addCleanup(started.server_close)
        self.addCleanup(started.shutdown)
        return started

    def call(self, method, path, body=None, key=KEY, at=None):
        connection = http.client.HTTPConnection('127.0.0.1', (at or self.server).server_address[1], timeout=20)
        body = json.dumps(body) if isinstance(body, dict) else body
        self.addCleanup(connection.close)
        connection.request(method, path, body, {'Authorization': 'Bearer ' + key})
        answer = connection.getresponse()
        data = json.loads(answer.read())
        connection.close()
        return answer.status, data

    def task(self, name, body, **options):
        return self.call('POST', '/v1/tasks/' + name, body, **options)


class StatusTest(TaskCase):
    def test_status(self):
        status, data = self.call('GET', '/v1/status')
        self.assertEqual((200, VERSION, INTERFACE), (status, data['version'], data['interface']))
        self.assertIn({'name': 'demo', 'version': 1, 'steps': 2, 'images': 3}, data['tasks'])
        self.assertEqual({'available': False, 'renderers': []}, data['video'])

    def test_key(self):
        for path in ('/v1/status', '/status', '/nothing'):
            self.assertEqual((401, 'key'), (self.call('GET', path, key='wrong')[0], self.call('GET', path, key='')[1]['code']))
        self.assertEqual(401, self.task('demo', {'input': {'text': 'x'}}, key='wrong')[0])
        for key in ('', 'short'):
            with self.assertRaises(ValueError):
                server.create_server('127.0.0.1', 0, key)

    def test_connections_have_a_limit(self):
        self.server.connections = threading.BoundedSemaphore(1)
        with socket.create_connection(self.server.server_address[:2], timeout=20) as silent:
            # This one holds the only place without ever sending a key.
            while self.server.connections.acquire(blocking=False):
                self.server.connections.release()
                time.sleep(0.01)
            with self.assertRaises((ConnectionError, http.client.HTTPException)):
                self.call('GET', '/v1/status')
            silent.close()
        for _ in range(200):
            try:
                self.assertEqual(200, self.call('GET', '/v1/status')[0])
                return
            except (ConnectionError, http.client.HTTPException):
                time.sleep(0.05)
        self.fail('The place was not given back')

    def test_without_video(self):
        self.assertEqual((200, []), (self.call('GET', '/status')[0], self.call('GET', '/status')[1]['renderers']))
        self.assertEqual((503, 'no_video'), (self.call('POST', '/videos', 'x')[0], self.call('POST', '/videos', 'x')[1]['code']))
        with unittest.mock.patch.object(server.render, 'missing', return_value=['ffmpeg']):
            self.assertEqual((False, False), (server.wants_video('auto'), server.wants_video('no')))
            with self.assertRaises(ValueError):
                server.wants_video('yes')
        with unittest.mock.patch.object(server.render, 'missing', return_value=[]):
            self.assertEqual((True, True, False), tuple(map(server.wants_video, ('auto', 'yes', 'no'))))


class DemoTest(TaskCase):
    text = 'Rain fills the reservoir. The turbine turns.'

    def test_round_trip(self):
        status, first = self.task('demo', {'input': {'text': self.text}})
        self.assertEqual(200, status, first)
        self.assertEqual({'ask', 'state'}, set(first))
        self.assertEqual((1, 2), (first['ask']['step'], first['ask']['steps']))
        self.assertIn(self.text, first['ask']['messages'][1]['content'])
        self.assertNotIn('images', first['ask']['messages'][1])
        self.assertEqual('object', first['ask']['schema']['type'])

        # A useless answer is asked for once more, but not for ever.
        status, second = self.task('demo', {'state': first['state'], 'answer': 'I would rather talk about ducks.'})
        self.assertEqual((200, 2), (status, second['ask']['step']))
        end = self.task('demo', {'state': second['state'], 'answer': 'no'})
        self.assertEqual((200, {'result': {'title': '', 'words': [], 'checked': True, 'complete': False}}), end)

        # Words the model made up are left out.
        answer = 'Here you are: ```json\n{"title": " Water ", "words": ["Rain", "duck", "TURBINE", "Rain"]}\n```'
        end = self.task('demo', {'state': first['state'], 'answer': answer})
        self.assertEqual({'title': 'Water', 'words': ['Rain', 'TURBINE'], 'checked': True, 'complete': True}, end[1]['result'])

    def test_images(self):
        ask = self.task('demo', {'input': {}, 'images': 2})[1]
        self.assertEqual([1, 2], ask['ask']['messages'][1]['images'])
        answer = {'title': 'Water', 'words': ['Rain', 'River', 'Lake']}
        self.assertFalse(self.task('demo', {'state': ask['state'], 'answer': json.dumps(answer)})[1]['result']['checked'])

    def test_wrong_requests(self):
        ask = self.task('demo', {'input': {'text': self.text}})[1]
        wrong = [
            (400, 'bad_request', 'nonsense'),
            (400, 'bad_request', b'\xff\xfe'),
            (400, 'bad_request', '[1]'),
            (400, 'bad_request', '[' * 100000),
            (400, 'bad_request', {}),
            (400, 'bad_request', {'input': 'text'}),
            (400, 'bad_request', {'input': {'text': 'x'}, 'state': ask['state']}),
            (400, 'bad_request', {'state': ask['state']}),
            (400, 'bad_request', {'state': ask['state'], 'answer': {}}),
            (400, 'bad_request', {'state': 'ä.b', 'answer': ''}),
            (400, 'bad_request', {'state': 'a' * (state.MAX_STATE + 1), 'answer': ''}),
            (422, 'input', {'input': {}}),
            (422, 'input', {'input': {'text': 5}}),
            (422, 'input', {'input': {'text': 'x' * 20001}}),
            (422, 'input', {'input': {'text': 'x'}, 'images': 4}),
            (422, 'input', {'input': {'text': 'x'}, 'images': True}),
            (413, 'too_large', 'x' * (server.MAX_REQUEST + 1)),
        ]
        for status, code, body in wrong:
            with self.subTest(code=code, body=str(body)[:80]):
                try:
                    found = self.task('demo', body)
                except ConnectionError:
                    # The engine does not read what is too large, so sending it can fail.
                    self.assertEqual(413, status)
                    continue
                self.assertEqual((status, code), (found[0], found[1]['code']))
        self.assertEqual((404, 'unknown_task'), (self.task('dance', {})[0], self.task('dance', {})[1]['code']))
        for path in ('/v1/tasks/', '/v1/tasks/../status', '/v1', '/'):
            self.assertEqual(404, self.call('POST', path, {})[0], path)


class StateTest(TaskCase):
    def test_changed_states_are_refused(self):
        good = self.task('pages', {'input': {}, 'images': 1})[1]['state']
        text, signature = good.split('.')
        for bad in ('', '.', text, text + '.', 'A' + text[1:] + '.' + signature, text + '.' + signature[:-1], good + 'A'):
            if bad != good:
                self.assertEqual((409, 'state'), (self.task('pages', {'state': bad, 'answer': ''})[0],
                                                  self.task('pages', {'state': bad, 'answer': ''})[1]['code']), bad)
        self.assertEqual(409, self.task('demo', {'state': good, 'answer': ''})[0], 'A state belongs to one task.')
        with unittest.mock.patch.object(state.time, 'time', return_value=state.time.time() + state.LIFETIME + 5):
            self.assertEqual(409, self.task('pages', {'state': good, 'answer': ''})[0])

    def test_state_works_with_the_same_key_only(self):
        good = self.task('pages', {'input': {}, 'images': 1})[1]['state']
        same, other = self.serve(KEY), self.serve('another key for tests')
        self.assertEqual({'result': {'pages': ['A']}}, self.task('pages', {'state': good, 'answer': 'A'}, at=same)[1])
        self.assertEqual(409, self.task('pages', {'state': good, 'answer': 'A'}, at=other, key='another key for tests')[0])

    def test_state_has_a_limit(self):
        self.server.signer.limit = 300
        self.assertEqual((413, 'too_large'), (self.task('demo', {'input': {'text': 'x'}})[0],
                                              self.task('demo', {'input': {'text': 'x'}})[1]['code']))


class RulesTest(TaskCase):
    def test_pages_are_named_by_number(self):
        found, numbers = self.task('pages', {'input': {}, 'images': 3})[1], []
        while 'ask' in found:
            numbers.append(found['ask']['messages'][0]['images'])
            found = self.task('pages', {'state': found['state'], 'answer': f'Text {len(numbers)}'})[1]
        self.assertEqual(([[1], [2], [3]], ['Text 1', 'Text 2', 'Text 3']), (numbers, found['result']['pages']))

    def test_a_task_cannot_go_on_for_ever(self):
        found = self.task('endless', {'input': {}})[1]
        found = self.task('endless', {'state': found['state'], 'answer': ''})[1]
        with self.assertLogs('engine', 'ERROR'):
            self.assertEqual(500, self.task('endless', {'state': found['state'], 'answer': ''})[0])

    def test_unknown_image(self):
        with self.assertLogs('engine', 'ERROR'):
            self.assertEqual(500, self.task('faulty', {'input': {'image': True}})[0])

    def test_logs_hold_no_texts(self):
        with self.assertLogs('engine', 'DEBUG') as logs:
            ask = self.task('demo', {'input': {'text': SECRET}})[1]
            self.task('demo', {'state': ask['state'], 'answer': SECRET})
            self.assertNotIn(SECRET, self.task('faulty', {'input': {'text': SECRET}})[1]['error'])
            self.task('demo', {'input': {'text': SECRET}, 'images': 9})
            self.task(SECRET.replace(' ', '-'), {})
            self.task('demo', '{"' + SECRET)
        written = '\n'.join(logs.output)
        self.assertNotRegex(written, '(?i)ada|lovelace')
        self.assertRegex(written, r'Task demo step 1: ask, \d+ bytes in, \d+ bytes out, \d+ ms')
        self.assertRegex(written, r'Task faulty failed: ValueError in test_tasks\.py:\d+')

    def test_answers_of_models(self):
        for answer, expected in (('{"a": 1}', {'a': 1}), ('{x} then {"a": {"b": 2}} end', {'a': {'b': 2}}), ('', None),
                                 ('[1, 2]', None), ('{' * 100000, None), ('{"a": 1', None)):
            self.assertEqual(expected, read_object(answer), answer[:40])


class FilesTest(unittest.TestCase):
    def test_every_file_names_the_licence(self):
        folder = pathlib.Path(__file__).resolve().parent.parent
        files = [path for path in folder.rglob('*.py') if path.stat().st_size]
        self.assertGreater(len(files), 8)
        for path in files:
            head = path.read_text(encoding='utf-8')[:400]
            self.assertIn('PolyForm Noncommercial License 1.0.0', head, path)
            self.assertNotRegex(head, 'GNU|General Public')

    def test_only_the_standard_library(self):
        folder = pathlib.Path(__file__).resolve().parent.parent / 'engine'
        known = set('base64 decimal difflib hashlib hmac html http importlib json logging math mmap operator os pathlib queue random re secrets shutil signal subprocess sys '
                    'tempfile threading time traceback unicodedata wave zlib'.split())
        for path in folder.rglob('*.py'):
            # The program that trains a model is the only place for the libraries this needs. The engine itself never loads them.
            more = {'peft', 'torch', 'transformers'} if path.name == 'trainer.py' else set()
            for name in re.findall(r'^\s*(?:import|from) ([a-z]\w*)', path.read_text(encoding='utf-8'), re.M):
                self.assertIn(name, known | more, path)


if __name__ == '__main__':
    unittest.main()
