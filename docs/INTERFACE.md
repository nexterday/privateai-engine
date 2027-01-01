# Interface, version 1

Any program can use the engine over HTTP. It needs no Moodle: the requests hold texts, numbers and lists, nothing else.

## Basics

- Every request carries `Authorization: Bearer <access key>`.
- Requests and answers are JSON in UTF-8, except for videos. A request needs a `Content-Length`.
- An error has a suitable HTTP status and the body `{"error": "a sentence for administrators", "code": "short_code"}`. Neither repeats
  anything from the request. Act on the code, not on the sentence.
- Ignore fields you do not know. New ones can appear in version 1. Anything that would break a client gets a new number and a new path.

| Status | Code | Meaning |
| --- | --- | --- |
| 400 | `bad_request` | The request is not built as described here |
| 401 | `key` | The access key is wrong |
| 404 | `address`, `unknown_task`, `unknown_training` | Nothing at this address, or the engine does not have the task or training. It may be too old |
| 409 | `state` | The state was changed, is older than a day, or comes from another key, task or version. Begin again |
| 409 | `full` | 20 finished trainings are kept. Delete one first |
| 411 | `bad_request` | The length of the body is missing |
| 413 | `too_large` | The request or the state would be too large |
| 422 | `input` | The task cannot work with this input |
| 422 | `base`, `too_few` | The engine has no such model to train, or there are too few different questions |
| 422 | `model` | The model answered in the wrong form twice. Try again, or use a more capable model |
| 500 | `internal` | An error in the engine. Its log says where |
| 503 | `busy`, `no_video`, `no_tuning` | Too much work at the same time, or an engine without Firefox and FFmpeg or without the libraries for training |

## GET /v1/status

```json
{
  "name": "privateai-engine",
  "version": "0.2.0",
  "interface": 1,
  "tasks": [{"name": "demo", "version": 1, "steps": 2, "images": 3}, {"name": "write_questions", "version": 1, "steps": 4, "images": 0}],
  "video": {"available": true, "renderers": ["slides", "clips"]},
  "tuning": {"available": true, "bases": ["small-3b"], "least": 50, "most": 5000},
  "limits": {"request": 4194304, "state": 1048576, "training": 33554432}
}
```

`steps` is the highest number of questions a task puts to the model, `images` the highest number of images it takes. The limits are in
bytes. `tuning` says whether the engine trains models, which ones it has, and how many examples a training takes.

## POST /v1/tasks/{task}

**The engine never calls a model. You do.** You start a task, the engine answers with a question for the model, you ask your model and
send its answer back, until there is a result.

```text
you    -> engine   input
you    <- engine   ask + state
you    -> model    messages of the ask
you    <- model    answer
you    -> engine   state + answer
you    <- engine   result, or the next ask
```

### Start

```json
{"input": {"text": "Rain fills the reservoir. The turbine turns."}, "images": 0}
```

`input` depends on the task. `images` says how many images belong to it, and can be left out when there are none.

### ask

```json
{
  "ask": {
    "step": 1,
    "steps": 2,
    "messages": [
      {"role": "system", "content": "You read material ..."},
      {"role": "user", "content": "Give the material a short title ...", "images": [1, 2]}
    ],
    "schema": {"type": "object", "properties": {}},
    "options": {"temperature": 0.2, "long": false}
  },
  "state": "eJx..."
}
```

- `messages`: put them to the model in this order. The roles are `system`, `user` and `assistant`.
- `schema`: a JSON schema the answer should follow, or `null` for free text. Use the structured output of your model server if it has one.
  The engine checks the answer in any case.
- `options.long`: the messages are long, so give the model a large context window.
- `state`: keep it and send it back unchanged.

### Go on

```json
{"state": "eJx...", "answer": "the text the model wrote"}
```

Send the text as it is, also when it is no valid JSON. The engine decides whether to ask again.

### result

```json
{"result": {"title": "Water", "words": ["Rain", "reservoir", "turbine"], "checked": true, "complete": true}}
```

The result is checked by the engine, but it comes from a language model. Check it again before you store it, and escape it before you
show it.

### Images stay with you

The engine never receives an image. You only tell it how many there are. They are numbered from 1 in your order, and a message says with
`images` which of them belong to it. Add those to the call of a model that can read images.

- Accept only numbers from 1 to the number you sent, and only images of the same piece of work.
- **A filter for texts cannot remove a name from an image.** Keep names off the pages or cover them before you call a model outside your
  network.

### The state

The engine keeps nothing between two requests, so the state holds what the task has to remember, also texts from the input. It is signed
with the access key and is not encrypted. Treat it like the input itself: do not log it or show it to others. It is valid for 24 hours, also
after a restart, and on every engine with the same key.

### Never loop for ever

The engine stops a task that asks more often than `steps`. Count for yourself as well and give up after a number you choose, so that a
faulty engine cannot keep your model busy.

## The task demo

| | |
| --- | --- |
| Input | `text`, up to 20,000 characters. It can be missing when there are images |
| Images | up to 3 |
| Result | `title`; `words`, up to 3; `checked`, whether the words were found in the text, which is impossible for images; `complete`, false when the model gave no usable answer |

Try it, and play the model yourself:

```bash
curl -s http://127.0.0.1:8090/v1/tasks/demo -H "Authorization: Bearer $ENGINE_KEY" -d '{"input": {"text": "Rain fills the reservoir."}}'
```

## The task write_questions

Writes exam questions from material. A long order is done in portions of up to four questions. Ask for portion 1, then 2 and so on, and
store what is finished, so that nothing is lost when a server fails in the middle.

```json
{"input": {
  "questions": [{"kind": "multichoice", "count": 5}, {"kind": "essay", "count": 1}],
  "levels": ["remember", "apply"],
  "sources": [{"label": "Rivers", "text": "Rivers carry sand and stones to the sea."}],
  "topic": "sand", "language": "en", "portion": 1,
  "before": [{"kind": "multichoice", "question": "What do rivers carry?"}]
}}
```

| Input | |
| --- | --- |
| `questions` | What to write: each `kind` once, at most 100 questions altogether |
| `levels` | One or more of `remember`, `understand`, `apply`, `analyse`, `evaluate`, `create`. They take turns |
| `sources` | The material, at most 200,000 characters. Your model has to be able to read that much |
| `topic`, `language` | Can be left out. Without a language code, the questions are in the language of the sources |
| `portion` | Number of the portion |
| `before` | Questions of earlier portions, so that none is written twice. At most 100 |

The result has `questions`; `missing`, how many of this portion the model did not manage; `refused`, how many were taken out because the model
answered them differently without the key; `portion`; and `portions`, how many there are.
Every question has `kind`, `level`, `source` (number of the source, 0 when it is not known), `question`, `explanation`, and:

| Kind | Fields |
| --- | --- |
| `multichoice` | `answer`, the right one; `wrong`, 2 or 3 objects with `text` and `why` |
| `truefalse` | `correct`, true or false. `question` is the statement |
| `match` | `pairs`, 3 or 4 objects with `item` and `match` |
| `shortanswer` | `answer`; `alternatives`, up to 5 other right answers |
| `essay` | `points`, what a good answer contains |

The engine checks the form: no answer is there twice, statements are no questions, no question holds all words of its answer, and so on. For
`multichoice` and `truefalse` the model then answers its own questions from the material, without the key, and a question stays only when both
agree. In a trial, `qwen2.5:7b` and `qwen2.5:32b` found all of 8 wrong keys this way and kept all of 8 right ones. This is a small trial. It does not find a
weak wrong answer, an explanation that is wrong, or a fault the model makes twice, and short answers, matching and essays are not checked. **A person has to read every question before learners see it.**

## The task check_questions

Looks for unclear wording, bias, and questions that give away the answer to another one, and estimates the level of each question. The check
has several parts: six questions are judged in each, and the last part compares all of them.

```json
{"input": {"part": 1, "questions": [
  {"kind": "shortanswer", "text": "What do rivers carry?", "options": [], "right": ["sediment"], "media": false}
]}}
```

`kind` is any short name, `options` what learners choose from, `right` the right answers, and `media` says that a picture or recording belongs to
the question. Only `kind` and `text` are required. Send all questions with every part, at most 1,000.

| Result | |
| --- | --- |
| `levels` | Objects with `question` and `level`. The model may leave out questions |
| `findings` | Objects with `question`; `kind`, one of `wording`, `bias` and `leak`; `other`, for a leak the question whose answer is given away, otherwise 0; `quote`; `why`; `suggestion`. The last three can be empty |
| `complete` | False when the exam was too long for the model to compare all questions. Right answers that are written out in another question are found in any case |
| `part`, `parts` | Number of this part, and how many there are |

Questions are numbered from 1 in your order. The findings are hints. Small models raise many false alarms.

## The task draft_feedback

Drafts feedback on the work of a learner for one criterion, or for the work as a whole. **It is a draft for a teacher. Never show it to
learners or turn it into a grade before a person has checked it.** Models misjudge work, and small ones do so often. In many countries, the
European Union among them, systems that assess learners are subject to special rules.

```json
{"input": {
  "method": "rubric", "title": "Rivers", "task": "Explain how rivers shape a valley.", "notes": "Look for erosion.",
  "work": "As Miller shows, rivers move sand and stones.",
  "criterion": "Sources", "description": "", "levels": ["No sources", "One source", "Three fitting sources"]
}}
```

| Input | |
| --- | --- |
| `method` | `rubric`, `guide` or `overall` |
| `work` | The text of the learner, at most 200,000 characters. Leave out names |
| `title`, `task`, `notes` | About the assignment, and what the teacher looks for. Of `task` and `notes` the first 4,000 characters are used |
| `criterion`, `description` | What to judge. Not used with `overall` |
| `levels` | With `rubric`: the levels, from the lowest to the highest |
| `points` | With `guide`: the most points for this criterion |

| Result | |
| --- | --- |
| `feedback` | Written to the learner |
| `quote` | A passage that is really in the work, or empty |
| `level` | With `rubric`: number of the suggested level, from 1. It is 0 when there is no suggestion |
| `points` | With `guide`: suggested points, or `null` when there is no suggestion |

## The task word_notes

Puts the short notes of a teacher into whole sentences for the learner. **The teacher judges, the model only finds the words.** The task does
not take the work of the learner, because a model that sees it begins to judge it. Show each sentence beside its note, and let the teacher
confirm before anybody else reads it.

```json
{"input": {"notes": "good method, wrong unit, no source for claim 2", "title": "Density of a liquid", "criterion": "", "language": "en"}}
```

| Input | |
| --- | --- |
| `notes` | At most 4,000 characters. Each line, sentence or part between commas counts as one note, up to 30 |
| `title`, `criterion` | What the work is about, only to understand the notes. Can be empty |
| `language` | Code of the language to write in. Without it the sentences are in the language of the notes, which small models do not always follow |

| Result | |
| --- | --- |
| `sentences` | Objects in the order of the notes: `note` as the teacher wrote it, `text` for the learner, and `check` |
| `missing` | Notes without a sentence |

`check` is true when the sentence may say more or something else than its note: a second question to the model says so, or a figure was added or
lost. It marks some good sentences and misses some bad ones. What small models do is measured in the [test plan](TEST_PLAN.md#figures).

## The task draft_grading_form

Drafts a rubric or a marking guide from the description of an assignment. A person has to check it before anybody is graded with it.

```json
{"input": {"form": "rubric", "title": "Rivers", "task": "Explain how rivers shape a valley.", "notes": "", "criteria": 4, "levels": 3}}
```

`form` is `rubric` or `guide`, `criteria` a number up to 20, and `levels`, only for a rubric, a number from 2 to 20. The result has `missing`,
how many criteria the model did not manage, and `criteria`. Those of a rubric have `name` and `levels`, from the weakest to the strongest.
Those of a guide have `name`, `learners` (the description for them), `markers` (hints for those who grade) and `points`.

## Tasks for practice

`play_role`, `coach_entry` and `assess_practice` share this input. Everything except `role` and `turns` can be left out, and `play_role` also
starts without turns.

| Input | |
| --- | --- |
| `role` | Who the model is |
| `situation`, `goals` | What the learner knows, and what they should achieve |
| `briefing` | What the learner does not see: facts to find out, or notes of the teacher. Models can give it away, so write no secrets here |
| `language`, `level` | Name of the language, and `A1` to `C2` for learners of it |
| `passages` | Material, as objects with `label` and `text`. Passages with the same number as `source` are parts of the same page |
| `turns` | What was said, as objects with `speaker` (`learner` or `partner`), `text` and `date`. At most 1,000 |

```json
{"input": {"role": "Mrs Khan, 63, a patient", "situation": "She comes to your practice.", "briefing": "She smokes.",
  "language": "English", "level": "B1", "last": false,
  "turns": [{"speaker": "partner", "text": "Good morning."}, {"speaker": "learner", "text": "How did it begin?"}]}}
```

- **`play_role`** says the next thing in the role, or opens the conversation when there are no turns. `last` ends the conversation. `fallback`
  is the language to begin with when `language` is empty, otherwise English. The result has `text`, ready to be read aloud.
- **`coach_entry`** answers the last turn, which has to be an entry of the learner. The result has `text`, with marks such as [1], and
  `sources`: which of your passages they stand for, counted from 1.
- **`assess_practice`** also needs `form`, `conversation` or `logbook`. With `criterion`, an object with `title`, `description` and `points`, the
  result has `remark`, `points` (`null` when the attempt does not show enough) and `quote`, words the learner really said or empty. Without it, the
  result is about the whole: `summary` and `next`, a next step. `complete` is false when the attempt was too long to be read as a whole.

A suggestion of `assess_practice` is no grade. A person has to decide. Tell learners that they speak with a machine, not with a person.

## Tasks for planning a video

A video begins with material and ends with a storyboard, which a person checks before anything is made. **Models invent facts.** Always let a
person read what the narrator will say. `take_notes`, `plan_video`, `write_scenes` and `plan_drawing` share this input:

| Input | |
| --- | --- |
| `request` | What the video should explain |
| `title`, `audience`, `language` | Optional. `language` is the name of a language, otherwise that of the request is used |
| `minutes`, `style` | 1 to 60, otherwise 3; `explainer`, `steps`, `story` or `summary` |

```json
{"input": {"request": "Why does it rain?", "audience": "First year", "minutes": 1, "style": "story", "language": "English",
  "kind": "auto", "images": ["cloud.png"], "material": [{"label": "The water cycle", "text": "Water evaporates."}]}}
```

- **`take_notes`** shortens one part of material that is too long as a whole. It also needs `label`, `text` and `length`, the most characters of
  the notes. The result has `text`, which is empty when nothing in the part is useful.
- **`plan_video`** writes the outline. `material` is a list as above, short enough for the model. `kind` is `slides`, `diagram`, `hybrid` (also with
  film clips), `broll` (clips and slides) or `auto`. `images` are the names of pictures that can be shown, and `clips` is the highest number of
  clips. The result has `title` and `scenes`, each with `title`, `goal`, `type` (`slide`, `diagram`, `image` or `clip`) and `image`.
- **`write_scenes`** writes the next scenes. It also needs `material`, `outline` (the scenes above), `written` (how many are done), `count` (how
  many to write, up to 10) and `before`, what was said last. Its `scenes` have `title`, `type`, `image`, `narration`, `points` and `visual`,
  what is drawn or filmed. There can be fewer than you asked for, but at least one. Go on until none is left.
- **`plan_drawing`** also needs `scene`, an object with `title`, `narration` and `visual`. Its `drawing` fits the storyboard of a video, see
  below. The model only fills in words and numbers. Nothing it writes is run as a program.
- **`describe_clip`** needs only `scene`, and returns a description for a video model as `text`.
- **`describe_picture`** needs one image and no input. It returns `text`. The engine never gets the picture itself.

## The task write_alt_text

Describes a picture for people who do not see it. It needs one image. `around` is the text around the picture, up to 2,000 characters, and can be left
out. `language` works as in the other tasks.

```json
{"input": {"around": "Compare the seasons. When does it rain most?", "language": "en"}, "images": 1}
```

The result has `text` with at most 250 characters. A model can misread numbers and miss what matters, so let a person check it. The engine never gets
the picture itself.

## The task find_chapters

Finds chapters in a transcript and an open question for each. It reads about 8,000 characters. Send the sentences from `next` on in another task
until none is left.

```json
{"input": {"first": 40, "before": {"title": "Clouds", "start": 655.0}, "sentences": [{"text": "Now to the rain.", "start": 800.0}]}}
```

`first` is the number of the first sentence you send, counted from 0. `before` is the last chapter found, and is left out at the beginning.
`start` is a time in seconds. The result has `next` and `chapters`, each with `sentence`, `title` and `question`. There are at most five, at least
30 seconds apart, and none when no new topic begins. A person should read the questions before learners see them.

## Speaking a language

`language_partner` and `language_feedback` need `language` (its name), `level` (`A1` to `C2`) and `role`, and take `situation`, `goals` and `turns`
as in the tasks for practice.

- **`language_partner`** says the next thing, or opens the conversation when there are no turns. `last` ends it. The result has `text`.
- **`language_feedback`** needs turns, and `explain`, the language of the feedback, otherwise English. The result has `praise`, `next` and
  `corrections` with `said`, `better` and `why`. Corrections of something the learner did not say are left out. The others can still be wrong.

Neither gives a grade. Tell learners that they speak with a machine, not with a person.

## Tasks for planning a course

They lead from a syllabus to a plan that a teacher checks and changes. **Nothing here should reach learners unread.**

1. **`read_syllabus`** needs `text`, up to 500,000 characters, and `part`, counted from 1. A short syllabus comes back unchanged and without a
   question to the model. Of a long one, each part becomes notes. The result has `text`, `parts` and `cut`, which is true when the end was too
   long to be read. Run it once for each part and join the texts with an empty line.
2. **`plan_sections`** needs `syllabus`, the text from step 1, and takes `wishes` of the teacher and `most`, up to 20. Its `sections` have `title`
   and `summary`.
3. **`plan_activities`** plans one section. It needs `syllabus`, `sections`, `section` (its place in the list, counted from 0) and `kinds`, those
   of `page`, `lesson`, `assignment`, `quiz`, `forum` and `flashcards` you can create. `wishes` and `most`, up to 6, can be left out. Its `activities`
   have `kind`, `title`, `description` and `points`. The list is empty when the model gave no usable answer twice.

## The task draw_map

Finds the links of a concept map. Drawing it is up to you.

```json
{"input": {"material": "The sun warms the sea.", "language": "en", "level": "simple", "focus": "weather"}}
```

Only `material` is required. `language` is a code, and without it the language of the material is used. The result has up to 18 `links` with
`from`, `label` and `to`. The same idea is always spelled the same, and two ideas are joined only once.

## The task group_texts

Puts texts together that mean much the same, from the vectors a search model made of them. It asks no model.

```json
{"input": {"vectors": [[0.12, -0.4], [0.9, 0.1], [0.13, -0.38]]}}
```

Send 1 to 300 vectors of the same length, all from the same model. Four decimals are enough and keep the request small. The result has
`groups`, such as `[[1, 3], [2]]`, with the number of each text once. **Texts in one group can still need different answers**, for example
"Where do we meet?" and "Do I have to come?" about the same trip. Let a person look at every group.

## The task give_hints

Points a learner to gaps in a draft, for one criterion. It gives no points, says no level and writes no text to copy.

| Input | |
| --- | --- |
| `draft` | The draft, up to 200 000 characters |
| `criterion` | Name of the criterion |
| `description` | What the criterion asks for, can be empty |
| `goal` | What very good work looks like, can be empty |
| `title`, `task` | The assignment, can be empty |

```json
{
  "gaps": true,
  "hints": [{"hint": "Check the multiplication.", "quote": "60 * 4 = 220 km"}, {"hint": "", "quote": "Rivers are old."}],
  "left_out": 1
}
```

There are up to three hints. `quote` is in the draft word for word, or empty. Sentences with a passage to copy, or with a result that is
neither in the task nor in the draft, are taken out, and `left_out` counts the hints this happened to. When nothing else is left, `hint` is
empty and only the place is named. `gaps` can be true without any hint.

Do not send notes that hold the solution. **Hints are often wrong.** On five made-up criteria out of ten that a draft fulfilled, `qwen2.5:7b` still
gave a hint, and `qwen2.5:3b` on eight. They found eight and seven of eight planted gaps. Tell learners so, and do not use `gaps` as a grade.

## The task translate_texts

Translates texts that belong together and checks what can be checked without knowing the language.

| Input | |
| --- | --- |
| `texts` | 1 to 20 objects with `text`, up to 6000 characters together |
| `language` | Name of the language in English, such as `German` |
| `about` | Where the texts come from, can be empty |
| `notes` | Wishes, such as how to address readers, can be empty |
| `keep` | Up to 100 terms that stay as they are |

Replace everything that must stay intact with marks before you send a text, and put it back afterwards: `<1>some words</1>` for a link or bold
words, `<2/>` for a formula, a picture or code.

```json
{"translations": [{"text": "Korallen sind <1>Tiere</1>.", "problems": []}, {"text": "Er hat 13 Arme.", "problems": ["figures"]}]}
```

There is one translation for each text, in the same order. Texts with a problem are asked for a second time. What is left is in `problems`:
`marks` (missing, added or in an impossible order), `figures`, `terms` (a term of `keep` is gone), `length` (much shorter or longer), `mixed`
(several alphabets), `same` (not translated) and `missing` (no translation, `text` is empty). **An empty list does not mean that the
translation is right.** Let somebody who speaks both languages read it.

## The task draft_reply

Drafts a reply to a question from passages you found. A person has to check it.

| Input | |
| --- | --- |
| `question` | The question, up to 12 000 characters |
| `passages` | 1 to 12 objects with `name` and `text`, the best ones first |
| `language` | Code of the language, empty for the language of the question |

```json
{
  "answered": true,
  "exercise": false,
  "reply": "Hand it in as a PDF.",
  "evidence": [{"source": 1, "text": "Hand in the report as a PDF."}],
  "unsupported": []
}
```

`evidence` has the sentences the reply rests on, word for word, with the number of the passage. `answered` is false when there are none. Then
`reply` says what is missing. `exercise` is true when the question asks for the solution of an exercise. The reply can give it away. `unsupported` lists figures of the reply that are neither in the question nor in the passages. Show them
to the person who checks the draft. An empty list does not mean that the reply is right.

## The task explain_answer

Finds out why an answer was weak. Send the passages the answer was made from.

| Input | |
| --- | --- |
| `question` | The question, up to 12 000 characters |
| `answer` | The answer, up to 12 000 characters. Empty when there was none |
| `passages` | 0 to 12 objects with `name` and `text` |

```json
{"cause": "overlooked", "evidence": [{"source": 1, "text": "The report has 1500 words."}]}
```

`cause` is `missing` when no sentence of the passages answers the question, `overlooked` when some do and the answer does not say the same,
and `none` when it does. `evidence` has these sentences, word for word, with the number of the passage. The model first looks for them without
seeing the answer. Small models misjudge some answers, so show the sentences to the person who decides.

## The task write_sheet

Writes a study sheet about the topics of questions a learner found difficult.

| Input | |
| --- | --- |
| `topics` | 1 to 20 questions |
| `passages`, `language` | As for `draft_reply`. An empty language means the language of the passages |
| `level` | Reading level, can be empty |

```json
{
  "points": [{"text": "The median is the middle value.", "evidence": {"source": 1, "text": "The median is the middle value of an ordered list."}}],
  "terms": [{"term": "Median", "meaning": "The middle value of an ordered list"}],
  "practice": ["When is the median better than the mean?"],
  "unsupported": []
}
```

Points that name no sentence are left out. The model is told not to answer the questions themselves, but only a person can make sure of it.

## The task write_page

Writes the text of a page of a course from passages. It fills no gaps from the knowledge of the model as far as this can be checked.

| Input | |
| --- | --- |
| `title` | What the page is called |
| `points` | Up to 20 points the page should cover, can be empty |
| `passages`, `language`, `level` | As for `write_sheet` |

```json
{
  "parts": [{
    "heading": "The median",
    "text": "The median is the value in the middle of an ordered list.",
    "evidence": [{"source": 1, "text": "The median is the middle value of an ordered list."}],
    "unsupported": [],
    "copied": false
  }],
  "missing": [2]
}
```

With points there is at most one part for each of them, and `missing` has the numbers of those without one. Parts that name no sentence are left
out. `unsupported` lists figures that are not in the input. `copied` is true when 12 words in a row are the same as in a passage, which matters
for texts of others. The evidence says where the model looked, not that the paragraph is right. Show both to the person who decides.

## The task brief_class

Says what a group may have misunderstood in the questions most of them got wrong, and suggests something for the next lesson. Choose the
questions yourself, send no names, and leave out groups that are too small.

| Input | |
| --- | --- |
| `questions` | 1 to 5 objects, the most important one first |
| `questions[].text` | The question |
| `questions[].count`, `questions[].of` | How many had difficulties with it, and how many tried. 0 when you do not know |
| `questions[].right`, `questions[].wrong` | The right answer and the most frequent wrong one, can be empty. Reasons are much better with them |
| `language` | Code of the language, empty for the language of the questions |

```json
{"entries": [{
  "question": 1,
  "reason": "They may think that the mean always shows a typical value.",
  "idea": "Let the class work out the mean and the median of 20, 21, 22 and 900, and ask which one describes the group.",
  "unsupported": []
}]}
```

The model does not know why something was difficult, so `reason` is a guess, and empty when the model wrote only a few words. `idea` can hold mistakes.
`unsupported` lists its figures that are not in the questions. Models often work out values wrongly, so show them to the teacher. An entry can be missing when the model wrote nothing usable.

## The task summarize_discussion

Says what was written in a discussion.

| Input | |
| --- | --- |
| `title` | Title of the discussion, can be empty |
| `posts` | 2 to 150 objects in the order they were written. `text` is the post, `answers` the number of the post it answers or 0 |
| `language` | Code of the language, empty for the language of the posts |

```json
{
  "points": [{"text": "The mean suffers from very large values.", "posts": [1, 3]}],
  "disagreements": [{"text": "One post prefers the median, another the mean.", "posts": [3, 4]}],
  "open": [{"text": "Does this also hold for small samples?", "posts": [5]}],
  "unsupported": []
}
```

Only the first 1500 characters of a post are used. Statements that name no post are left out, and a disagreement needs two. The summary repeats
what was said, also when it is wrong. `open` only has questions without a direct reply. An answer somewhere else can be missed, so link the posts.

## The task find_themes

Finds the themes in what many people answered to one question, such as comments at the end of a course.

| Input | |
| --- | --- |
| `question` | The question, can be empty |
| `answers` | 5 to 200 texts |
| `language` | Code of the language, empty for the language of the answers |

```json
{
  "good": [{"topic": "Exercises", "text": "The weekly exercises helped.", "answers": [1, 4], "unsupported": []}],
  "improve": [{"topic": "Pace", "text": "It went too fast from week 4 on.", "answers": [2, 7, 11], "unsupported": []}],
  "rest": [3, 5, 6]
}
```

The model reads 10 answers at a time, so 200 answers need 22 questions or a few more. It has to quote each answer, and the engine drops quotes that
are not there. The engine counts, not the model. Each list has up to 6 themes, the most frequent ones first, and a `text` can be empty. `rest` are the
answers without a listed theme. Only the first 500 characters of an answer are used. Themes can overlap, and an answer can stand under the wrong one, so
show the answers next to them. The task does not look for insults or emergencies.

## The task read_page

Copies one image of a handwritten page for the person who marks it. It has no input besides the image, gives no points and corrects nothing.

```json
{
  "sheet": {"booklet": 12, "page": 3},
  "lines": [{"text": "v = 2 g h", "crossed": false, "doubtful": [[4, 5]]}],
  "second": ""
}
```

The model reads the page twice in different ways. `doubtful` has the start and end of words the second reading has not or has differently. **Two readings
can make the same mistake**, and a stroke through a line can be overlooked, so show the image next to the text. `second` is the second reading when the
first one found nothing.

`sheet` comes from a code in the form `012-3-4`: number of the booklet, page and check digit. It is null when the code is missing or its check digit is wrong. To
print codes, take the digits of the number of the booklet followed by the page with two digits, for example `1203`. From the right, multiply the digits by 3, 1, 3, 1 and so on. The
check digit is what the sum lacks to the next multiple of 10.

## The task sort_pages

Puts the pages of a stack together. Asks no model.

| Input | |
| --- | --- |
| `length` | Pages of each booklet, 1 to 99 |
| `booklets` | Numbers of the booklets that were handed out |
| `pages` | Up to 5000 entries in the order of the scan: `booklet` and `page`, or null when the code could not be read |

```json
{
  "pages": [{"booklet": 12, "page": 1, "state": "sure"}, {"booklet": 12, "page": 2, "state": "guess"}],
  "missing": [{"booklet": 12, "pages": [2, 3]}],
  "unused": [13]
}
```

`state` is `sure`, `double` (the same page is there more than once), `guess` (from the pages before and after it) or `unknown`. A guess counts as missing
until somebody confirms it.

## The task suggest_points

Suggests points for an answer in an exam. **It is a draft for a person who decides about every point.** Do not save its points as a grade without that. In the European Union,
systems that evaluate learning outcomes are listed as high-risk in Annex III of the AI Act, so check your duties first.

It scores a text, never a picture. Models overlook strokes through a line, so let a person compare the text with the picture and take out what is crossed out before.

```json
{"input": {
  "questions": "A resistor of 40 ohm is connected to 12 V. Calculate the current.",
  "answer": "I = U/R = 0.3 A",
  "criteria": [
    {"name": "Current", "description": "0.3 A, with the unit", "points": 1},
    {"name": "Way", "levels": [{"text": "No way shown", "points": 0}, {"text": "Formula and numbers", "points": 2}]}
  ]
}}
```

There can be 30 criteria, each with either `points`, the most it is worth, or `levels`. The model is asked about six at a time. The result has `criteria` in the same order:

| Field | |
| --- | --- |
| `points` | Suggested points, or null when there is no suggestion |
| `level` | Number of the level from 1, or 0 |
| `quote` | A passage that is really in the answer, or empty |
| `reason` | One sentence for the person who marks |
| `doubtful` | True when there are points but no passage. **False does not mean that the points are right** |

**What was tried:** 24 answers made on a computer, with 72 criteria, points set by the author and one run. See the changelog. Nothing was tried with real handwriting or
points set by teachers.

## The task find_contradictions

Finds values in texts that cannot both be true, such as two dates for one deadline. The engine finds the dates, times, durations, shares and
numbers, the model only says what each one belongs to, and the engine compares them. Ranges and limits are understood: "150 to 250 words" and
"at most 250 words" can both be true.

```json
{"input": {
  "facts": [{"thing": "Field report", "meaning": "deadline", "value": "2026-06-12"}],
  "texts": [{"name": "Welcome", "text": "The field report is due on 19 June."}]
}}
```

`facts` are values you know for sure and can be left out, up to 300. `meaning` is one of `deadline`, `day of the event`, `beginning` (dates
and times), `time of the event`, `share of the grade`, `how long it takes`, `attempts allowed`, `highest points`, `needed to pass`, `lost
for being late`, `length of the text` and `people in a group`. The best form for a date is `2026-06-12`. Send up to 200 `texts` of up to
20,000 characters each. The task asks the model once for every 16 values, 12 times at most, and `cut` is true when there were more.

The result has up to 20 `contradictions` with `about`, `meaning`, `first` and `second`. A side has `value` and either `fact` or `text` with `quote`, both
numbers counted from 1. Dates are read in English, German, French, Italian and Spanish. **It misses contradictions and sees some where there are
none,** more so with small models, so show its findings as hints.

## Training a model

The engine can train a small model with questions and answers. This needs extra libraries and a folder with models, see the [reference](reference.md#training-a-model).

| Request | Answer |
| --- | --- |
| `POST /v1/trainings` | `{"id": "..."}`. One is done at a time, and at most 5 are open |
| `GET /v1/trainings/{id}` | The state, see below |
| `DELETE /v1/trainings/{id}` | `{}`. Stops the training and deletes its model |

```json
{
  "id": "0f3c5b7a9d1e4c6f8a2b3d5e7f901234",
  "base": "small-3b",
  "instruction": "You are a friendly tutor.",
  "pairs": [{"question": "When is the lab open?", "answer": "Every weekday from 8 to 18."}]
}
```

`id` can be left out. Choose 32 characters from `0` to `9` and `a` to `f` yourself to be able to send the request again when the answer got
lost: the same id does not start a second training. `base` is one of `tuning.bases` in the status. A question has up to 2,000 characters, an answer up to 8,000 and the instruction, which can be
left out, up to 2,000. Questions that occur twice count once.

```json
{
  "status": "done", "progress": 100, "error": "", "folder": "/data/models/0f3c.../model",
  "report": {"learned": 56, "held": 6, "before": 2.41, "after": 1.38, "better": true}
}
```

The `status` is `queued`, `working`, `done` or `failed`. A tenth of the examples is held back: `before` and `after` say how badly the model
predicts their answers without and with the training, so lower is better. `better` is true when the difference is more than chance would
explain. **It is a first sign, not a proof that the answers are right.**

`folder` is a complete model on the server of the engine, with a `Modelfile` for Ollama. The caller moves it to a model server. Anybody
who can use the model can get the examples out of it, so send no personal data.

## Videos

These requests are older than version 1 and stay as they are. Without Firefox and FFmpeg, `GET /status` answers with an empty list of
renderers and the others with the status 503.

| Request | Answer |
| --- | --- |
| `GET /status` | `{"version": "1.1.0", "renderers": ["slides", "clips"]}`. The version is that of the video interface |
| `POST /videos` | `{"id": "..."}`. A multipart form with the field `storyboard` (JSON) and one field per sound (MP3), picture or clip (MP4) |
| `GET /videos/{id}` | `{"status": "queued", "progress": 0, "error": ""}`; the status is `queued`, `working`, `done` or `failed` |
| `GET /videos/{id}/file` | The MP4 file |
| `DELETE /videos/{id}` | `{}`. Also stops a video that is being made |

### Storyboard

An object with `version` (always 1), `language` (two or three small letters, for the font and the decimal sign), `direction` (`ltr` or `rtl`)
and `scenes`, a list of 1 to 60. Files are named in the form by small letters and a number, such as `sound0`, and scenes use these names.

| Field of a scene | Meaning |
| --- | --- |
| `type` | `slide`, `diagram`, `image` or `clip`. Required |
| `title` | Heading, up to 200 characters. Required |
| `duration` | How long it is seen, 0.2 to 600 seconds. Required |
| `points` | Up to 10 texts, shown one after the other |
| `sound` | Name of an MP3 file, or `null` for silence |
| `lead` | Silence before the sound, 0 to 10 seconds |
| `image`, `clip` | Name of the picture (PNG, JPEG, GIF or WebP) or MP4 file, for a scene of that type. A clip plays without its sound, again and again |
| `label` | Small note on a clip, for example that a computer made it |
| `drawing` | For a `diagram`, see below |

A drawing has a `kind`: `flow`, `cycle`, `timeline`, `compare`, `bars`, `plot` or `formula`. A `plot` takes `points`, 2 to 200 pairs of numbers. All
others take `items`, up to 12 objects with `label`, `text` and, for `bars`, a `value` of 0 or more. `xlabel` and `ylabel` name the axes.
