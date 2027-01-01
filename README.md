# Private AI Engine

A small server that writes the instructions for a language model and checks the answers.

<picture><source media="(prefers-color-scheme: dark)" srcset="docs/images/overview-dark.svg"><img src="docs/images/overview-light.svg" width="100%" alt="Two ways to get exam questions from a language model. Without the engine, one request for 10 questions gives one long answer that nobody has checked. With the engine, the work has small steps: write 4 questions, check the form, have the model answer them without the key, take out those that differ, and go on with the next 4."></picture>

Language models give better results when a task is split into clear steps and each answer is checked. The engine does this work for
[Private AI for Moodle](https://github.com/nexterday/moodle-privateai), for example when a teacher asks for draft questions. Other
programs can use it too. It runs in the network of the school or university.

**This is an early version of a personal hobby project.** Most tasks have been tested only with prepared answers, not with a real model.

## Who talks to whom

<picture><source media="(prefers-color-scheme: dark)" srcset="docs/images/figure-1-dark.svg"><img src="docs/images/figure-1-light.svg" width="100%" alt="A list of the five messages of one step of a task. Moodle sends the material to the engine and receives instructions. Moodle sends the instructions to the model and receives the answer. Moodle sends the answer to the engine to be checked. Engine and model have no connection."></picture>

*Figure 1. The engine never talks to the model. Moodle carries every message between them.*

## Three things that go wrong, or could

The messages run from top to bottom. The small circle is Moodle, which carries them. Texts and names are examples.

### What if the model marks a wrong answer as right?

<picture><source media="(prefers-color-scheme: dark)" srcset="docs/images/scene-1-dark.svg"><img src="docs/images/scene-1-light.svg" width="100%" alt="Three steps. The model writes a question and marks B as the right answer. The engine sends the same question again without the key, and the model answers C. The two answers differ, so the engine takes the question out and asks for a new one."></picture>

**Teacher:** still reads every question. The check covers multiple choice and true or false questions only. It does not notice a mistake that
the model makes twice. More: [write_questions](docs/INTERFACE.md#the-task-write_questions).

### What if the answer has the wrong form?

<picture><source media="(prefers-color-scheme: dark)" srcset="docs/images/scene-2-dark.svg"><img src="docs/images/scene-2-light.svg" width="100%" alt="Three steps. The engine asks for a list, and the model writes: Sure, I can help. That is no list. The engine asks once more, and the model sends a list. The engine passes the checked result to Moodle."></picture>

**Nobody** has to do anything. If the second answer cannot be used either, the calling program gets an error or a note that something is
missing. A more capable model helps when this happens often.

### What if a text contains a name?

<picture><source media="(prefers-color-scheme: dark)" srcset="docs/images/scene-3-dark.svg"><img src="docs/images/scene-3-light.svg" width="100%" alt="Three steps. Moodle sends the engine an essay in which the name Zoé Martin stands. The engine makes the instructions, returns them with a signed state, and keeps no text. Afterwards its log holds only the name of the task, the size and the time."></picture>

**Administrator:** runs the engine in the network of Moodle, because it reads texts *before* names are replaced. Videos and trainings need
files for a while, see [what it keeps](docs/reference.md#what-it-keeps).

## What it cannot do

Checks find errors of form and some errors of content. They do not prove that an answer is right, so a person has to read it.

The engine can also train a small model with checked examples. **The project has not yet done this with a real model.** See
[training](docs/reference.md#training-a-model).

## Tasks

The engine helps with exam questions, feedback, rubrics and hints on drafts, and puts the short notes of a teacher into sentences. It supports role play, language practice, course plans, concept
maps, study sheets and translation. It also plans and makes short videos, and gives overviews of discussions and comments.

## Where to run it

**Run the engine in the same network as Moodle.** Whoever runs the engine could read the material that Moodle sends.

- Open its port only to the Moodle server.
- The engine speaks plain HTTP. Add a proxy with encryption (TLS) if the way from Moodle is not trusted.
- Moodle refuses an engine outside the network until an administrator confirms the risk.

## Evidence

Version 0.2.0 passes 159 unit tests on Python 3.9 and 3.13. One of them makes a real video. Version 0.1.1 also made a video of 42 seconds
from a course page, with Moodle 5.3, the model `qwen2.5:7b` and a real voice.

Not tested: training with a real model, and most tasks with a real model. Try the engine with your own model and material first. The
[test plan](docs/TEST_PLAN.md) describes how to repeat the tests.

## Operation

The engine needs Python 3.9 or later, or Docker. Videos also need Firefox and FFmpeg, which the Docker image contains. Choose a long
access key first, for example with `openssl rand -hex 32`.

```
docker build -t privateai-engine .
docker run -d --name privateai-engine --restart unless-stopped \
    --memory 2g --shm-size 512m -p 127.0.0.1:8090:8090 \
    -e ENGINE_KEY=your-access-key privateai-engine
```

In Moodle, open **Private AI > Connections**, choose **Connect an engine**, and enter the address and the key. If Moodle runs on another
machine, publish the port on an address it can reach.

| You want to | Page |
|:--|:--|
| Start it without Docker, or change settings | [Reference](docs/reference.md) |
| Use it from your own program | [Interface](docs/INTERFACE.md), with input, result and limits of each task |
| Connect it to Moodle, step by step | [Guide of Private AI](https://github.com/nexterday/moodle-privateai/blob/main/docs/admin/engine.md) |
| Know why it is built this way | [Design decisions](docs/reference.md#design-decisions) |
| Repeat the tests | [Test plan](docs/TEST_PLAN.md) |

See also the [changes](CHANGELOG.md), [contributing](CONTRIBUTING.md) and the [security policy](SECURITY.md).

## Colophon

| Checks on `main` | Current version | Python | Licence |
|:--|:--|:--|:--|
| [![Result of the latest checks](https://img.shields.io/github/actions/workflow/status/nexterday/privateai-engine/ci.yml?branch=main&style=flat-square&label=&color=57534c)](https://github.com/nexterday/privateai-engine/actions/workflows/ci.yml) | [![Latest version](https://img.shields.io/github/v/tag/nexterday/privateai-engine?style=flat-square&label=&color=57534c)](https://github.com/nexterday/privateai-engine/tags) | 3.9 or later | [PolyForm Noncommercial 1.0.0](LICENSE) |

The source is public, but this is not open source. Use for education, research, public institutions and personal purposes is allowed.
Commercial use is not licensed. The Moodle plugins of Private AI are separate programs under the GNU GPL v3 or later.

Copyright 2026 [Nexterday](https://github.com/nexterday). There is no support contract. You get the engine as it is, without any warranty,
and whoever runs it checks whether it is suitable, secure and lawful there. Use at your own risk.
