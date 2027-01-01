# Private AI Engine
#
# Copyright 2026 Nexterday (https://github.com/Nexterday)
# Licensed under the PolyForm Noncommercial License 1.0.0, see the file LICENSE.

"""The tasks of the engine, and the steps that lead through each of them."""

from ..errors import Refused
from .alt_text import WriteAltText
from .assess_practice import AssessPractice
from .base import Ask, Result
from .check_questions import CheckQuestions
from .demo import Demo
from .draft_feedback import DraftFeedback
from .draft_grading_form import DraftGradingForm
from .draw_map import DrawMap
from .explain_answer import ExplainAnswer
from .find_chapters import FindChapters
from .find_contradictions import FindContradictions
from .find_themes import FindThemes
from .from_sources import DraftReply, WritePage, WriteSheet
from .give_hints import GiveHints
from .group_texts import GroupTexts
from .language import LanguageFeedback, LanguagePartner
from .overview import BriefClass, SummarizeDiscussion
from .picture_scene import DescribeClip, DescribePicture, PlanDrawing
from .plan_course import PlanActivities, PlanSections, ReadSyllabus
from .plan_video import PlanVideo, TakeNotes, WriteScenes
from .read_page import ReadPage
from .sort_pages import SortPages
from .suggest_points import SuggestPoints
from .talk import CoachEntry, PlayRole
from .translate import TranslateTexts
from .word_notes import WordNotes
from .write_questions import WriteQuestions

MAX_ANSWER = 400000
TASKS = {task.name: task for task in (
    Demo(), WriteQuestions(), CheckQuestions(), DraftFeedback(), DraftGradingForm(), PlayRole(), CoachEntry(), AssessPractice(),
    TakeNotes(), PlanVideo(), WriteScenes(), PlanDrawing(), DescribeClip(), DescribePicture(), FindChapters(), LanguagePartner(),
    LanguageFeedback(), ReadSyllabus(), PlanSections(), PlanActivities(), DrawMap(), GroupTexts(), FindContradictions(),
    DraftReply(), WriteSheet(), WritePage(), GiveHints(), TranslateTexts(), ExplainAnswer(), BriefClass(),
    SummarizeDiscussion(), WriteAltText(), FindThemes(), ReadPage(), SortPages(),
    SuggestPoints(), WordNotes())}


class Broken(Exception):
    """A task of the engine breaks its own rules."""


def describe(tasks):
    """The tasks as GET /v1/status names them."""
    return [{'name': task.name, 'version': task.version, 'steps': task.steps, 'images': task.images} for task in tasks.values()]


def run(task, request, signer):
    """Do one step of a task. Returns the number of the step and the answer for the client."""
    if set(request) == {'state', 'answer'}:
        state = signer.open(request['state'])
        if state['task'] != task.name or state['version'] != task.version:
            raise Refused(409, 'The state belongs to another task or version', 'state')
        answer = request['answer']
        if not isinstance(answer, str) or len(answer) > MAX_ANSWER:
            raise Refused(400, 'The answer of the model is missing or too long')
        step, images = state['step'], state['images']
        outcome = task.resume(state['memory'], answer)
    elif 'input' in request and set(request) <= {'input', 'images'}:
        step, images = 0, request.get('images', 0)
        if not isinstance(request['input'], dict):
            raise Refused(400, 'The input must be an object')
        if isinstance(images, bool) or not isinstance(images, int) or not 0 <= images <= task.images:
            raise Refused(422, f'This task takes 0 to {task.images} images', 'input')
        outcome = task.start(request['input'], images)
    else:
        raise Refused(400, 'Send either input, with images if there are any, or state and answer')
    if isinstance(outcome, Result):
        return step, {'result': outcome.data}
    if not isinstance(outcome, Ask):
        raise Broken('A task must end in an Ask or a Result')
    step += 1
    if step > task.steps:
        raise Broken('A task asks more often than it says')
    if any(not 1 <= number <= images for entry in outcome.messages for number in entry.get('images', ())):
        raise Broken('A task asks for an image that does not exist')
    state = signer.seal({'task': task.name, 'version': task.version, 'step': step, 'images': images, 'memory': outcome.memory})
    return step, {
        'ask': {
            'step': step,
            'steps': task.steps,
            'messages': outcome.messages,
            'schema': outcome.schema,
            'options': {'temperature': outcome.temperature, 'long': outcome.long},
        },
        'state': state,
    }
