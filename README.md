# Private AI Engine

A small server for schools and universities that decides what a language model is asked and checks what it answers. It runs inside your
own network, next to your model server. [Private AI for Moodle](https://github.com/nexterday/moodle-privateai) uses it, and other
software can do the same through a [documented interface](docs/INTERFACE.md).

- **It never talks to a model.** It gives the question to the program that called it, for example Moodle, and that program asks the model
  and brings the answer back. So the engine needs no address and no password of your model server.
- **It keeps no texts.** They are not stored and not written to the log. Files exist for videos in progress, which are removed, and for
  models you train.
- **It needs only Python 3.9 or later.** Firefox and FFmpeg are needed for videos, and three more libraries for training models.

## What it can do today

Version 0.1.2 can do this:

- One task, `demo`, which shows how the interface works. It is not meant for teaching.
- Exam questions: `write_questions` writes them from material, `check_questions` looks for unclear wording, bias and questions that
  give away the answer to another one. The plugin Private AI questions (`qbank_privateai`) uses both.
- Assignments: `draft_feedback` drafts feedback for a teacher, criterion by criterion, and `draft_grading_form` drafts a rubric or marking
  guide. The plugin Private AI feedback (`assignfeedback_privateai`) uses both.
- Drafts of learners: `give_hints` points to gaps before a work is handed in, without points and without a text to copy.
- Practice: `play_role` plays a person in a conversation, `coach_entry` answers the entry of a logbook, and `assess_practice` suggests an
  assessment. The plugin AI simulation (`mod_aisimulator`) uses them.
- Videos and recordings: `take_notes`, `plan_video`, `write_scenes`, `plan_drawing`, `describe_clip` and `describe_picture` plan a video
  from material, and `find_chapters` divides a transcript.
- Speaking: `language_partner` talks with somebody who learns a language, and `language_feedback` says what could be said better.
- Courses: `read_syllabus`, `plan_sections` and `plan_activities` turn a syllabus into a plan, and `draw_map` finds the links of a concept
  map. The plugin Private AI (`local_privateai`) uses them.
- Translation: `translate_texts` translates texts and flags those where a link, formula, figure or term got lost.
- From passages: `draft_reply` drafts a reply to the question of a learner, `write_sheet` a study sheet about difficult
  topics, `write_page` the text of a page, and `explain_answer` finds out whether a weak answer lacked material or overlooked it.
- Texts: `group_texts` finds texts that are alike, such as questions of learners, and `find_contradictions` finds rules of a course that
  contradict each other.
- Accessibility: `write_alt_text` describes a picture for people who do not see it.
- Exams on paper: `read_page` copies a page of handwriting and marks words two readings do not agree on, and `sort_pages` puts the pages of a stack
  together. `suggest_points` drafts points for a text a person has checked. It was tried with generated answers only, and a person has to decide.
- Overviews for teachers: `brief_class` says what a group may have misunderstood in a quiz, and `summarize_discussion` says what a
  discussion is about. It names the posts behind each statement. `find_themes` sorts what many people wrote, such as comments on a course.
- Videos made from storyboards. The plugin Private AI audio and video (`local_aivideo`) uses this and the two
  points about videos and speaking.
- Training: a small model learns from questions and answers people have checked. **This has not been run with a real model by the
  project yet**, see below. The plugin Private AI tuning studio (`tool_privateai_tune`) uses it.

## Start it

Choose a long access key first, for example with `openssl rand -hex 32`. The engine does not start without one.

With Docker:

```
docker build -t privateai-engine .
docker run -d --name privateai-engine --restart unless-stopped --memory 2g --shm-size 512m \
    -p 127.0.0.1:8090:8090 -e ENGINE_KEY=your-access-key privateai-engine
```

If you do not need videos, build with `--build-arg VIDEO=no`. The image is much smaller then, and `--shm-size` is not needed.

Without Docker, in the folder of this file:

```
ENGINE_KEY=your-access-key python3 -m engine
```

For videos, also install Firefox, FFmpeg and the Noto fonts.

In Moodle, open **Private AI > Connections**, choose **Connect an engine**, and enter the address and the key. For videos, also add a media
worker of the type "Video worker (part of the Private AI Engine)" with the same address and key.

## Where to run it

**Run the engine in the same network as Moodle.** Moodle sends material to it *before* the privacy filter replaces names, because the
filter works when a model is called. Whoever runs the engine could read that material. So:

- Publish the port only on an address that your Moodle server can reach and nobody else needs.
- The engine speaks plain HTTP. Put a reverse proxy with TLS in front of it when the way from Moodle to the engine is not trusted.
- Moodle refuses an engine outside the network until an administrator confirms the risk.

## Settings

Settings are environment variables.

| Name | Default | Meaning |
| --- | --- | --- |
| `ENGINE_KEY` | none, required | Access key, at least 16 characters |
| `ENGINE_HOST` | `127.0.0.1` (`0.0.0.0` in Docker) | Address to listen on |
| `ENGINE_PORT` | `8090` | Port |
| `ENGINE_VIDEO` | `auto` | `auto` makes videos when Firefox and FFmpeg are there, `yes` insists on them, `no` switches videos off |
| `ENGINE_DATA` | `privateai-engine` in the folder for temporary files (`/data` in Docker) | Folder for videos in progress |
| `ENGINE_MAX_MB` | `512` | Largest request for a video |
| `ENGINE_TUNE_MODELS` | none | Folder with models that can be trained. Without it, the engine trains nothing |
| `ENGINE_TUNE_OUTPUT` | none, required with the setting above | Folder for trained models |
| `ENGINE_TUNE_HOURS` | `12` | Longest training |
| `ENGINE_BROWSER` | `firefox-esr` | Name or path of the Firefox program |

## Training a model

You need a graphics card with enough memory for the model, and the Python packages `torch`, `transformers`, `peft` and `safetensors` in the
Python that runs the engine. They are not part of the Docker image, so run the engine without Docker for this, or build an image of your
own.

1. Put each model into a folder of its own below `ENGINE_TUNE_MODELS`, in the format of Hugging Face (`config.json`, the tokenizer and
   `.safetensors` files). The engine downloads nothing. It leaves out models that bring their own program code or were made smaller by
   quantisation. **Check that the licence of the model allows changed versions.**
2. Start the engine with `ENGINE_TUNE_MODELS` and `ENGINE_TUNE_OUTPUT`.
3. After a training, bring the finished folder to your model server, for example with `ollama create <name> -f Modelfile` in that folder.

The method is LoRA: the model stays as it is and learns a small addition, which is then merged into a complete copy. A tenth of the
examples is held back to notice when a model only learns them by heart.

**Not tested:** the automatic tests use a stand-in for the libraries. A training with a real model and real libraries has not been done by
this project, and neither has the step to a model server. Try it with a small model first.

## What it keeps

- **Tasks:** nothing. What a task has to remember between two steps goes back to the caller as a signed text, which is valid for one day.
- **Videos:** one is made at a time, others wait. The caller fetches a finished video and then deletes it here. Whatever is left is removed
  after 24 hours when the next video arrives, and everything when the engine starts.
- **Trainings:** the examples are deleted when a training ends, also when it fails. The trained model stays until the caller deletes it.
  **It remembers what it learned**, so it can repeat an example to anybody who uses it.
- **Log:** names of tasks, sizes, times and kinds of errors. No texts and no addresses of callers.

## Quality

| What | How much (version 0.1.2) |
| --- | --- |
| Unit tests | 149, on Python 3.9 and 3.13, one of them makes a real video |
| Trial with real programs | version 0.1.1 with Moodle 5.3, the model `qwen2.5:7b` and a real voice: a video of 42 seconds from a page of a course |

Not tested: training with a real model, and most tasks only with prepared answers instead of a real model. These numbers do not replace a
trial with your own model and material. The [test plan](docs/TEST_PLAN.md) says how to repeat the tests.

```
python3 -m unittest
```

The tests that make real videos are skipped when Firefox or FFmpeg is missing.

## Licence

The source is public, but this is not open source: the engine is under the [PolyForm Noncommercial License 1.0.0](LICENSE). It is free for
education, research, public institutions and personal use. It is not licensed for commercial use. The Moodle plugins of Private AI are
separate programs under the GNU GPL v3 or later.

This is an independent personal hobby project, made in my own time. There is no support contract. You get the engine as it is, without any
warranty, and whoever runs it checks whether it is suitable, secure and lawful there. Use at your own risk.
