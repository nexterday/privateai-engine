# Private AI Engine
#
# Copyright 2026 Nexterday (https://github.com/Nexterday)
# Licensed under the PolyForm Noncommercial License 1.0.0, see the file LICENSE.

"""Plans a video. Small models lose track of long tasks. They write notes about long material first, then the outline, and then a few
scenes at a time with the outline in view."""

import re

from ..errors import Refused
from .base import Ask, Patient, Result, Task, choice, number, objects, read_object, text
from .video import (
    CLIP, DIAGRAM, IMAGE, KINDS, MOST_TITLE, MOST_VISUAL, SLIDE, TYPES, describe_material, describe_video, read_images, read_minutes,
    talk_about)
from .wording import dicts, line

TEXT = {'type': 'string'}
# Seconds of one scene, to find out how many a video needs, and the words said in it.
SCENE_SECONDS = 30
SCENE_WORDS = 70
MOST_GOAL = 300
# Characters that are said in one scene, about a minute and a half.
MOST_NARRATION = 1500
MOST_POINTS, MOST_POINT = 6, 200
BULLET = re.compile(r'^\s*[-*\u2022]\s+')


class TakeNotes(Task):
    """Turns a part of long material into notes for a video. They are empty when nothing in it is useful."""

    name = 'take_notes'

    def start(self, data, images):
        length = number(data, 'length', 20000, 70)
        prompt = (
            f'{describe_video(data)}\n\nWrite down what in the following part of the material is useful for this video: facts, '
            f'numbers, terms and examples, as short notes with at most {length // 7} words. Write nothing else.\n\n'
            + describe_material({'material': [{'label': data.get('label', ''), 'text': text(data, 'text', 200000)}]}))
        return Ask(talk_about(prompt), memory={'length': length})

    def resume(self, memory, answer):
        return Result({'text': line(answer, memory['length'])})


class PlanVideo(Patient):
    """Finds a title and an outline."""

    name = 'plan_video'
    failure = 'The model wrote no outline'

    def start(self, data, images):
        kind, names = choice(data, 'kind', KINDS) if data.get('kind') else 'auto', read_images(data)
        count = max(3, read_minutes(data) * 60 // SCENE_SECONDS)
        clips = max(1, min(number(data, 'clips', 100) if 'clips' in data else 10, count // (2 if kind == 'broll' else 4)))
        types = [SLIDE, *{'slides': [], 'broll': [CLIP], 'hybrid': [DIAGRAM, CLIP]}.get(kind, [DIAGRAM]), *([IMAGE] if names else [])]
        prompt = (
            f'{describe_video(data)}\n\n{describe_material(data)}\n\nWrite an outline with exactly {count} scenes. '
            'Give the video a short title, and every scene a title of two to eight words and a goal: what the audience knows after it.\n'
            'Kinds of scenes:\n' + self.describe(types, kind, clips))
        return self.begin(prompt=prompt, types=types, images=names, count=count, clips=clips)

    @staticmethod
    def describe(types, kind, clips):
        """What the kinds of scenes are for."""
        drawn = 'wherever something can be drawn' if kind == 'diagram' else 'for processes, structures, formulas and data'
        lines = {
            SLIDE: 'a heading with a few points.',
            DIAGRAM: f'an animated drawing or graph. Use it {drawn}.',
            IMAGE: 'shows one picture of the teacher. Use every picture once, where it fits, and name it in image.',
            CLIP: 'a silent film clip of a few seconds behind the narrator. Use it for places, nature, things and work that people should '
                  f'see, never for words or numbers. At most {clips} scenes.',
        }
        return '\n'.join(f'- {name}: {use}' for name, use in lines.items() if name in types)

    @staticmethod
    def ask(memory):
        fields = {'title': TEXT, 'goal': TEXT, 'scene_type': {'type': 'string', 'enum': memory['types']}}
        if memory['images']:
            fields['image'] = {'type': 'string', 'enum': ['', *memory['images']]}
        schema = {'type': 'object', 'required': ['title', 'scenes'], 'properties': {
            'title': TEXT,
            'scenes': {'type': 'array', 'minItems': memory['count'], 'maxItems': memory['count'], 'items': {
                'type': 'object', 'required': list(fields), 'properties': fields}}}}
        return Ask(talk_about(memory['prompt'], True), schema, temperature=0.1, memory=memory)

    @staticmethod
    def read(memory, answer):
        found = read_object(answer) or {}
        scenes, clips = [], 0
        for scene in dicts(found.get('scenes'))[:200]:
            title = line(scene.get('title'), MOST_TITLE)
            if not title or len(scenes) == memory['count']:
                continue
            image = scene.get('image') if scene.get('image') in memory['images'] else ''
            kind = scene.get('scene_type') if scene.get('scene_type') in memory['types'] else SLIDE
            clips += kind == CLIP
            # A picture that does not exist, and more clips than fit, become slides.
            if (kind == IMAGE and not image) or (kind == CLIP and clips > memory['clips']):
                kind = SLIDE
            scenes.append({'title': title, 'goal': line(scene.get('goal'), MOST_GOAL), 'type': kind,
                           'image': image if kind == IMAGE else ''})
        return {'title': line(found.get('title'), MOST_TITLE), 'scenes': scenes} if scenes else None


class WriteScenes(Patient):
    """Writes the next scenes of an outline."""

    name = 'write_scenes'
    failure = 'The model wrote no scene'

    def start(self, data, images):
        outline = [{'title': text(scene, 'title', 2000), 'goal': text(scene, 'goal', 2000, 0), 'type': choice(scene, 'type', TYPES),
                    'image': text(scene, 'image', 300, 0)} for scene in objects(data, 'outline', 200, 1)]
        begin, before = number(data, 'written', 200), text(data, 'before', 20000, 0)
        wanted = outline[begin:begin + number(data, 'count', 10, 1)]
        if not wanted:
            raise Refused(422, 'All scenes of the outline are written', 'input')
        prompt = (
            f'{describe_video(data)}\n\n{describe_material(data)}\n\nOutline:\n'
            + '\n'.join(f'{place}. [{scene["type"]}] {scene["title"]}: {scene["goal"]}' for place, scene in enumerate(outline, 1))
            + (f'\n\nThe scene before ends with: {before}' if before else '')
            + f'\n\nWrite scene {begin + 1} to {begin + len(wanted)}, in this order. For each scene:\n'
            f'- narration: what the narrator says, about {SCENE_WORDS} words, without headings or stage directions.\n'
            '- points: two to four points of a few words for the slide. Empty for diagram, image and clip.\n'
            '- visual_prompt: for a diagram, what is drawn: objects, labels, arrows, and how it changes. For a clip, what the camera '
            'shows: one place or thing and one movement. Otherwise empty.')
        return self.begin(prompt=prompt, wanted=wanted)

    @staticmethod
    def ask(memory):
        count = len(memory['wanted'])
        schema = {'type': 'object', 'required': ['scenes'], 'properties': {'scenes': {
            'type': 'array', 'minItems': count, 'maxItems': count, 'items': {
                'type': 'object', 'required': ['narration', 'points', 'visual_prompt'], 'properties': {
                    'narration': TEXT, 'points': {'type': 'array', 'items': TEXT}, 'visual_prompt': TEXT}}}}}
        return Ask(talk_about(memory['prompt'], True), schema, temperature=0.1, memory=memory)

    @staticmethod
    def read(memory, answer):
        found, scenes = (read_object(answer) or {}).get('scenes'), []
        for planned, scene in zip(memory['wanted'], found if isinstance(found, list) else []):
            narration = line(scene.get('narration'), MOST_NARRATION) if isinstance(scene, dict) else ''
            if not narration:
                # The scenes belong to the outline by their order, so everything after a gap has to be written again.
                break
            points = scene.get('points') if isinstance(scene.get('points'), list) else []
            points = [line(BULLET.sub('', point), MOST_POINT) for point in points if isinstance(point, str)]
            scenes.append({
                'title': planned['title'], 'type': planned['type'], 'image': planned['image'], 'narration': narration,
                'points': [point for point in points if point][:MOST_POINTS],
                'visual': line(scene.get('visual_prompt'), MOST_VISUAL),
            })
        return {'scenes': scenes} if scenes else None
