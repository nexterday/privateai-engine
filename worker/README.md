# Video worker

A small server that turns storyboards from the plugin Video AI (`local_aivideo`) into MP4 files. It runs inside your
network, next to your model server. It is not a Moodle plugin and is not part of the plugin packages.

It uses only Python 3.9 or later, Firefox and FFmpeg. There is no language model in it, and it never runs code that a model
wrote: Moodle sends texts and numbers, and the worker draws them with its own templates. Film clips come ready from Moodle;
version 1.1.0 and later can show them.

## Start it

With Docker:

```
docker build -t privateai-videoworker worker
docker run -d --name videoworker --restart unless-stopped --memory 2g --shm-size 512m \
    -p 127.0.0.1:8090:8090 -e VIDEOWORKER_KEY=choose-a-long-key privateai-videoworker
```

Publish the port on an address that your Moodle server can reach and nobody else needs. Without Docker, install
Firefox, FFmpeg and the Noto fonts and run `python3 worker/server.py`.

Then add a media worker of the type "Video worker of Private AI", enter the address (for
example `http://10.0.0.5:8090`) and the key, and run the health check.

## Settings

Settings are environment variables.

| Name | Default | Meaning |
| --- | --- | --- |
| `VIDEOWORKER_HOST` | `127.0.0.1` (`0.0.0.0` in Docker) | Address to listen on |
| `VIDEOWORKER_PORT` | `8090` | Port |
| `VIDEOWORKER_KEY` | none | Key that Moodle must send. Set one whenever others can reach the port |
| `VIDEOWORKER_DATA` | `/tmp/videoworker` (`/data` in Docker) | Folder for videos in progress |
| `VIDEOWORKER_MAX_MB` | `512` | Largest request |
| `VIDEOWORKER_BROWSER` | `firefox-esr` | Name of the Firefox program |

The server speaks plain HTTP. Put a reverse proxy with TLS in front of it when the way from Moodle to the worker is not
trusted.

## What it keeps

One video is made at a time, others wait. Moodle fetches a finished video and then deletes it here. Whatever is left is removed
after 24 hours when the next video arrives, and everything when the server starts. The log holds no texts of videos.

## Interface

All requests carry `Authorization: Bearer <key>` when a key is set. Errors are `{"error": "text"}` with a suitable status.

| Request | Answer |
| --- | --- |
| `GET /status` | `{"version": "1.1.0", "renderers": ["slides", "clips"]}` |
| `POST /videos` | `{"id": "..."}`. A multipart form with the field `storyboard` (JSON) and one field per sound (MP3), picture or clip (MP4) |
| `GET /videos/{id}` | `{"status": "queued", "progress": 0, "error": ""}`; the status is `queued`, `working`, `done` or `failed` |
| `GET /videos/{id}/file` | The MP4 file |
| `DELETE /videos/{id}` | `{}`. Also stops a video that is being made |

The format of the storyboard is described in `local/privateai/SDK.md`. Another worker can take the place of this one if it
follows the same interface.

## Tests

```
python3 -m unittest discover -s worker/tests
```

The tests that make real videos are skipped when Firefox or FFmpeg is missing.

## Licence

The source is public, but this is not open source: the worker has its own licence, the
[PolyForm Noncommercial License 1.0.0](LICENSE). The plugins of Private AI are separate and under the GNU GPL v3 or later.

The worker is free for education, research, public institutions and personal use. It is not licensed for commercial use.

Use at your own risk.
