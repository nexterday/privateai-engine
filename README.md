# Private AI Engine

A small server that writes the instructions for a language model and checks the answers.

Language models give better results when a task is split into clear steps and each answer is checked. The engine does this work for
[Private AI for Moodle](https://github.com/nexterday/moodle-privateai), for example when a teacher asks for draft questions. Other
programs can use it too. It runs in the network of the school or university.

**This is an early version of a personal hobby project.** Most tasks have been tested only with prepared answers, not with a real model.

<picture><source media="(prefers-color-scheme: dark)" srcset="docs/images/figure-1-dark.svg"><img src="docs/images/figure-1-light.svg" width="100%" alt="Figure 1. A list of the five messages of one step of a task. Moodle sends the material to the engine and receives instructions. Moodle sends the instructions to the model and receives the answer. Moodle sends the answer to the engine to be checked. Engine and model have no connection."></picture>

*Figure 1. The engine never talks to the model. Moodle carries every message between them.*

## Design

<picture><source media="(prefers-color-scheme: dark)" srcset="docs/images/table-design-dark.svg"><img src="docs/images/table-design-light.svg" width="100%" alt="Design decisions. There is no connection to the model, so the engine needs no address or password of it; the calling program passes on each message. No texts are stored between steps, so material of learners is not collected; unfinished work travels as a signed text, valid for one day. Every answer is checked, because small models often miss the required form; the model may be asked again."></picture>

Checks find errors of form and some errors of content. They do not prove that an answer is right, so a person has to read it.

## Tasks

The engine helps with exam questions, feedback, rubrics and hints on drafts. It supports role play, language practice, course plans, concept
maps, study sheets and translation. It also plans and makes short videos, and gives overviews of discussions and comments.

The [interface](docs/INTERFACE.md) describes each task with its input, result and limits. The engine can also train a small model with
checked examples. **The project has not yet done this with a real model.** See [training](docs/reference.md#training-a-model).

## Where to run it

**Run the engine in the same network as Moodle.** Moodle sends it material *before* the privacy filter replaces names. Whoever runs the
engine could read that material.

- Open its port only to the Moodle server.
- The engine speaks plain HTTP. Add a proxy with encryption (TLS) if the way from Moodle is not trusted.
- Moodle refuses an engine outside the network until an administrator confirms the risk.

The log holds no texts. Files exist only for videos in progress and for training. See [what it keeps](docs/reference.md#what-it-keeps).

## Evidence

Version 0.1.2 passes 149 unit tests on Python 3.9 and 3.13. One of them makes a real video. Version 0.1.1 also made a video of 42 seconds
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

Further reading: [start without Docker, settings](docs/reference.md), [changes](CHANGELOG.md), [contributing](CONTRIBUTING.md),
[security policy](SECURITY.md).

## Colophon

| Checks on `main` | Current version | Python | Licence |
|:--|:--|:--|:--|
| [![Result of the latest checks](https://img.shields.io/github/actions/workflow/status/nexterday/privateai-engine/ci.yml?branch=main&style=flat-square&label=&color=57534c)](https://github.com/nexterday/privateai-engine/actions/workflows/ci.yml) | [![Latest version](https://img.shields.io/github/v/tag/nexterday/privateai-engine?style=flat-square&label=&color=57534c)](https://github.com/nexterday/privateai-engine/tags) | 3.9 or later | [PolyForm Noncommercial 1.0.0](LICENSE) |

The source is public, but this is not open source. Use for education, research, public institutions and personal purposes is allowed.
Commercial use is not licensed. The Moodle plugins of Private AI are separate programs under the GNU GPL v3 or later.

Copyright 2026 [Nexterday](https://github.com/nexterday). There is no support contract. You get the engine as it is, without any warranty,
and whoever runs it checks whether it is suitable, secure and lawful there. Use at your own risk.
