# Private AI Engine
#
# Copyright 2026 Nexterday (https://github.com/Nexterday)
# Licensed under the PolyForm Noncommercial License 1.0.0, see the file LICENSE.

"""Tests of the trainings. A stand-in takes the place of the program that needs a graphics card."""

import http.client
import io
import json
import pathlib
import sys
import tempfile
import threading
import time
import unittest
import unittest.mock
from contextlib import redirect_stdout

from engine import server as engine_server
from engine.errors import Refused
from engine.tuning import examples, trainer, workshop

KEY = 'a-key-for-the-tests'
PROGRAM = '''
import json, os, pathlib, sys, time
folder = pathlib.Path(sys.argv[1])
job = json.loads((folder / 'job.json').read_text())
first = job['learn'][0]['answer']
if 'ENGINE_KEY' in os.environ or os.environ.get('HF_HUB_OFFLINE') != '1':
    sys.exit(3)
print('a library says hello')
print(json.dumps({'progress': 40}), flush=True)
if first.startswith('wait'):
    time.sleep(60)
if first.startswith('memory'):
    print(json.dumps({'error': 'memory', 'kind': 'OutOfMemoryError'}))
    sys.exit(1)
(folder / 'model').mkdir()
(folder / 'model' / 'config.json').write_text('{}')
print(json.dumps({'report': {'learned': len(job['learn']), 'held': len(job['held']), 'before': 2, 'after': 1, 'better': True}}))
'''


def pairs(count, answer='Because of the moon.'):
    return [{'question': f'Why is there tide number {i}?', 'answer': answer} for i in range(count)]


class ExamplesTest(unittest.TestCase):

    def test_each_question_counts_once(self):
        found = examples.check([*pairs(50), {'question': ' why IS there tide, number 3', 'answer': 'New'}])
        self.assertEqual(50, len(found))
        self.assertIn('New', [pair['answer'] for pair in found.values()])
        with self.assertRaises(Refused) as caught:
            examples.check([*pairs(49), pairs(1)[0]])
        self.assertEqual('too_few', caught.exception.code)

    def test_wrong_examples(self):
        for wrong in (None, 'x', [1], [{'question': 'Why?'}], [{'question': ' ', 'answer': 'x'}], pairs(1, 'x' * 8001), pairs(5001),
                      [{'question': ['x'], 'answer': 'x'}]):
            with self.subTest(str(wrong)[:40]), self.assertRaises(Refused):
                examples.check(wrong)
        self.assertEqual('a\nb', examples.plain('a\x00\nb\x1b', 10))

    def test_examples_held_back_stay_held_back(self):
        learn, held = examples.divide(examples.check(pairs(200)))
        self.assertEqual((180, 20), (len(learn), len(held)))
        self.assertFalse({pair['question'] for pair in learn} & {pair['question'] for pair in held})
        self.assertEqual((learn, held), examples.divide(examples.check(list(reversed(pairs(200))))))
        more, _ = examples.divide(examples.check(pairs(210)))
        self.assertLessEqual(len({pair['question'] for pair in more} & {pair['question'] for pair in held}), 3)
        self.assertEqual(5, len(examples.divide(examples.check(pairs(50)))[1]))

    def test_few_examples_get_more_rounds(self):
        self.assertGreater(examples.plan(50)['rounds'], examples.plan(4000)['rounds'])
        self.assertLess(examples.plan(50)['rank'], examples.plan(4000)['rank'])


class Tokenizer:
    """A token is a character."""

    eos_token = '$'

    def __init__(self, changing=False):
        self.changing = changing

    def apply_chat_template(self, messages, tokenize, add_generation_prompt=False):
        text = ''.join(f'<{message["role"][0]}>{message["content"]}' for message in messages)
        if self.changing and messages[-1]['role'] == 'assistant':
            text = '!' + text
        return text + ('<a>' if add_generation_prompt else '$' if messages[-1]['role'] == 'assistant' else '')

    def __call__(self, text, add_special_tokens):
        return {'input_ids': [ord(c) for c in text]}


class TrainerTest(unittest.TestCase):

    def test_only_the_answer_is_learned(self):
        for changing in (False, True):
            numbers, start = trainer.tokens(Tokenizer(changing), {'question': 'Why?', 'answer': 'So.'}, 'Be kind', 100)
            text = ''.join(map(chr, numbers))
            self.assertEqual(('<s>Be kind<u>Why?<a>', 'So.$'), (text[:start], text[start:]))

    def test_an_example_without_room_for_the_answer_is_left_out(self):
        job = {'instruction': '', 'settings': {'longest': 12}}
        found = trainer.ready(Tokenizer(), [{'question': 'Why?', 'answer': 'So.'}, {'question': 'W' * 20, 'answer': 'So.'}], job)
        self.assertEqual([(12, 10)], [(len(numbers), start) for numbers, start in found])

    def test_run(self):
        class Fake:
            def __init__(self, job):
                self.tokenizer = Tokenizer()

            def measure(self, held):
                return 2.0

            def learn(self, learn, held, tell):
                tell(0.5)
                return 1.99

            def save(self, folder):
                folder.mkdir()

        with tempfile.TemporaryDirectory() as name:
            folder = pathlib.Path(name)
            (folder / 'base').mkdir()
            (folder / 'base' / 'LICENSE.txt').write_text('Terms')
            job = {**examples.prepare({'pairs': pairs(50)}), 'base': str(folder / 'base')}
            (folder / 'job.json').write_text(json.dumps(job))
            output = io.StringIO()
            with redirect_stdout(output):
                trainer.run(folder, Fake)
            lines = [json.loads(line) for line in output.getvalue().splitlines()]
            self.assertIn({'progress': 47}, lines)
            # One half of a percent is chance.
            self.assertEqual({'learned': 45, 'held': 5, 'before': 2.0, 'after': 1.99, 'better': False}, lines[-1]['report'])
            self.assertEqual('Terms', (folder / 'model' / 'LICENSE.txt').read_text())
            self.assertEqual('FROM .\n', (folder / 'model' / 'Modelfile').read_text())


class WorkshopTest(unittest.TestCase):

    def setUp(self):
        self.place = tempfile.TemporaryDirectory()
        self.addCleanup(self.place.cleanup)
        self.folder = pathlib.Path(self.place.name)
        for name, config in (('small-1b', {}), ('own-code', {'auto_map': {}}), ('reduced', {'quantization_config': {}}), ('-bad', {})):
            base = self.folder / 'bases' / name
            base.mkdir(parents=True)
            (base / 'config.json').write_text(json.dumps(config))
            (base / 'tokenizer_config.json').write_text('{}')
            (base / 'model.safetensors').write_bytes(b'x')
        (self.folder / 'bases' / 'pickled').mkdir()
        (self.folder / 'program.py').write_text(PROGRAM)

    def open(self, **options):
        shop = workshop.Workshop(self.folder / 'bases', self.folder / 'out', command=[sys.executable, str(self.folder / 'program.py')],
                                 **options)
        server = engine_server.create_server('127.0.0.1', 0, KEY, shop=shop)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.server = server
        return shop

    def ask(self, method, path, data=None, key=KEY):
        connection = http.client.HTTPConnection(*self.server.server_address[:2], timeout=20)
        body = json.dumps(data) if data is not None else None
        connection.request(method, path, body, {'Authorization': 'Bearer ' + key})
        answer = connection.getresponse()
        result = answer.status, json.loads(answer.read())
        connection.close()
        return result

    def wait(self, runid, *states):
        for _ in range(200):
            run = self.ask('GET', '/v1/trainings/' + runid)[1]
            if run['status'] in states:
                return run
            time.sleep(0.05)
        self.fail('The training did not come to an end')

    def test_a_training(self):
        self.open()
        status = self.ask('GET', '/v1/status')[1]
        self.assertEqual({'available': True, 'least': 50, 'most': 5000, 'bases': ['small-1b']}, status['tuning'])
        code, data = self.ask('POST', '/v1/trainings', {'base': 'small-1b', 'pairs': pairs(60)})
        self.assertEqual(200, code)
        run = self.wait(data['id'], 'done', 'failed')
        self.assertEqual(('done', 100, ''), (run['status'], run['progress'], run['error']))
        self.assertEqual(54, run['report']['learned'])
        folder = pathlib.Path(run['folder'])
        self.assertTrue((folder / 'config.json').is_file())
        # The examples are not needed any more.
        self.assertFalse((folder.parent / 'job.json').exists())
        # A finished model survives a restart.
        again = workshop.Workshop(self.folder / 'bases', self.folder / 'out')
        self.assertEqual('done', again.get(data['id'])['status'])
        self.assertEqual((200, {}), self.ask('DELETE', '/v1/trainings/' + data['id']))
        self.assertFalse(folder.parent.exists())
        self.assertEqual(404, self.ask('GET', '/v1/trainings/' + data['id'])[0])

    def test_the_outcome_is_saved_before_it_is_told(self):
        shop = self.open()
        save, told = shop.save, []

        def watch(runid, run):
            told.append((run['status'], shop.runs[runid]['status']))
            save(runid, run)
        with unittest.mock.patch.object(shop, 'save', watch):
            runid = self.ask('POST', '/v1/trainings', {'base': 'small-1b', 'pairs': pairs(50)})[1]['id']
            self.wait(runid, 'done', 'failed')
        self.assertEqual(('done', 'working'), told[-1])

    def test_a_disk_that_fills_up_during_a_training(self):
        shop = self.open()
        save = shop.save

        def full(runid, run):
            if run['status'] != 'queued':
                raise OSError(28, 'full')
            save(runid, run)
        with unittest.mock.patch.object(shop, 'save', full):
            runid = self.ask('POST', '/v1/trainings', {'base': 'small-1b', 'pairs': pairs(50)})[1]['id']
            self.assertEqual('failed', self.wait(runid, 'done', 'failed')['status'])
        # The next training still runs.
        second = self.ask('POST', '/v1/trainings', {'base': 'small-1b', 'pairs': pairs(50)})[1]['id']
        self.assertEqual('done', self.wait(second, 'done', 'failed')['status'])

    def test_refused(self):
        self.open()
        for data, code in (({'base': 'own-code', 'pairs': pairs(50)}, 'base'), ({'base': '../bases/small-1b', 'pairs': pairs(50)}, 'base'),
                           ({'base': ['x'], 'pairs': pairs(50)}, 'base'), ({'base': 'small-1b', 'pairs': pairs(9)}, 'too_few'),
                           ({'base': 'small-1b'}, 'bad_request')):
            with self.subTest(code=code):
                self.assertEqual(code, self.ask('POST', '/v1/trainings', data)[1]['code'])
        self.assertEqual(401, self.ask('POST', '/v1/trainings', {}, 'wrong')[0])
        self.assertEqual('address', self.ask('GET', '/v1/trainings/../../etc')[1]['code'])
        self.assertEqual([], list((self.folder / 'out').iterdir()))

    def test_failures_and_cancelling(self):
        self.open()
        first = self.ask('POST', '/v1/trainings', {'base': 'small-1b', 'pairs': pairs(50, 'memory')})[1]['id']
        run = self.wait(first, 'failed')
        self.assertIn('memory', run['error'])
        self.assertEqual('', run['folder'])
        second = self.ask('POST', '/v1/trainings', {'base': 'small-1b', 'pairs': pairs(50, 'wait')})[1]['id']
        third = self.ask('POST', '/v1/trainings', {'base': 'small-1b', 'pairs': pairs(50)})[1]['id']
        self.wait(second, 'working')
        self.assertEqual(200, self.ask('DELETE', '/v1/trainings/' + second)[0])
        self.assertEqual('done', self.wait(third, 'done', 'failed')['status'])
        self.assertFalse((self.folder / 'out' / second).exists())

    def test_too_long_and_restart(self):
        shop = self.open(hours=0.0003)
        runid = self.ask('POST', '/v1/trainings', {'base': 'small-1b', 'pairs': pairs(50, 'wait')})[1]['id']
        self.assertIn('too long', self.wait(runid, 'failed')['error'])
        path = self.folder / 'out' / runid
        (path / 'run.json').write_text('{"status": "working", "progress": 40, "error": "", "report": null}')
        (path / 'job.json').write_text('{}')
        again = workshop.Workshop(self.folder / 'bases', self.folder / 'out')
        self.assertIn('restarted', again.get(runid)['error'])
        self.assertFalse((path / 'job.json').exists())
        shop.runs = {f'{i:032x}': {'status': 'done'} for i in range(workshop.MAX_KEPT)}
        self.assertEqual('full', self.ask('POST', '/v1/trainings', {'base': 'small-1b', 'pairs': pairs(50)})[1]['code'])

    def test_the_same_id_is_one_training(self):
        shop = self.open()
        data = {'id': 'a' * 32, 'base': 'small-1b', 'pairs': pairs(50)}
        for _ in range(2):
            self.assertEqual((200, {'id': 'a' * 32}), self.ask('POST', '/v1/trainings', data))
        self.assertEqual(1, len(shop.runs))
        for wrong in ('../x', 'A' * 32, 5, None):
            self.assertEqual(400, self.ask('POST', '/v1/trainings', {**data, 'id': wrong})[0])

    def test_a_full_disk_leaves_nothing_behind(self):
        shop = self.open()
        with unittest.mock.patch.object(shop, 'save', side_effect=OSError(28, 'full')):
            self.assertEqual(500, self.ask('POST', '/v1/trainings', {'base': 'small-1b', 'pairs': pairs(50)})[0])
        self.assertEqual({}, shop.runs)
        self.assertEqual([], list((self.folder / 'out').iterdir()))

    def test_long_examples_fit(self):
        self.open()
        data = {'base': 'small-1b', 'pairs': pairs(1000, 'x' * 8000)}
        self.assertEqual(200, self.ask('POST', '/v1/trainings', data)[0])

    def test_settings(self):
        self.assertIsNone(engine_server.open_workshop({}.get))
        with self.assertRaises(ValueError):
            engine_server.open_workshop({'ENGINE_TUNE_MODELS': '/nowhere'}.get)

    def test_an_engine_without_trainings(self):
        self.server = engine_server.create_server('127.0.0.1', 0, KEY)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.assertFalse(self.ask('GET', '/v1/status')[1]['tuning']['available'])
        self.assertEqual((503, 'no_tuning'), (lambda code, data: (code, data['code']))(*self.ask('POST', '/v1/trainings', {})))


if __name__ == '__main__':
    unittest.main()
