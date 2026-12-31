# Private AI Engine: reference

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

## Design decisions

| Decision | Reason | Cost |
| --- | --- | --- |
| No connection to the model | The engine needs no address or password of it | The calling program passes on each message |
| No texts stored between steps | Material of learners is not collected | Unfinished work travels as a signed text, valid for one day |
| Every answer is checked | Small models often miss the required form | The model may be asked again |

## What it keeps

- **Tasks:** nothing. What a task has to remember between two steps goes back to the caller as a signed text, which is valid for one day.
- **Videos:** one is made at a time, others wait. The caller fetches a finished video and then deletes it here. Whatever is left is removed
  after 24 hours when the next video arrives, and everything when the engine starts.
- **Trainings:** the examples are deleted when a training ends, also when it fails. The trained model stays until the caller deletes it.
  **It remembers what it learned**, so it can repeat an example to anybody who uses it.
- **Log:** names of tasks, sizes, times and kinds of errors. No texts and no addresses of callers.
