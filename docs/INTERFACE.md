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
| 404 | `address`, `unknown_task` | Nothing at this address, or the engine does not have the task. It may be too old |
| 409 | `state` | The state was changed, is older than a day, or comes from another key, task or version. Begin again |
| 411 | `bad_request` | The length of the body is missing |
| 413 | `too_large` | The request or the state would be too large |
| 422 | `input` | The task cannot work with this input |
| 422 | `model` | The model answered in the wrong form twice. Try again, or use a more capable model |
| 500 | `internal` | An error in the engine. Its log says where |
| 503 | `busy`, `no_video` | Too much work at the same time, or an engine without Firefox and FFmpeg |

## GET /v1/status

```json
{
  "name": "privateai-engine",
  "version": "0.1.0",
  "interface": 1,
  "tasks": [{"name": "demo", "version": 1, "steps": 2, "images": 3}, {"name": "write_questions", "version": 1, "steps": 2, "images": 0}],
  "video": {"available": true, "renderers": ["slides", "clips"]},
  "limits": {"request": 4194304, "state": 1048576}
}
```

`steps` is the highest number of questions a task puts to the model, `images` the highest number of images it takes. The limits are in
bytes.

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

The result has `questions`; `missing`, how many of this portion the model did not manage; `portion`; and `portions`, how many there are.
Every question has `kind`, `level`, `source` (number of the source, 0 when it is not known), `question`, `explanation`, and:

| Kind | Fields |
| --- | --- |
| `multichoice` | `answer`, the right one; `wrong`, 2 or 3 objects with `text` and `why` |
| `truefalse` | `correct`, true or false. `question` is the statement |
| `match` | `pairs`, 3 or 4 objects with `item` and `match` |
| `shortanswer` | `answer`; `alternatives`, up to 5 other right answers |
| `essay` | `points`, what a good answer contains |

The engine checks the form: no answer is there twice, statements are no questions, and so on. It cannot know whether a question is right. **A
person has to read every question before learners see it.**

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
