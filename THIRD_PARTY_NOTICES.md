# Third-Party Notices

This project includes and adapts third-party open-source work. Please keep
this file when redistributing, publishing, or handing off the project.

## dycast

- Upstream project: `dycast`
- Upstream repository: https://github.com/skmcj/dycast
- Local path: `vendor/dycast`
- Upstream description: a Douyin live danmaku collector/forwarder.
- Role in this project: provides the Douyin live-room connection, protobuf
  message decoding, and danmaku relay foundation used by Live Director.

Local modifications for Live Director include:

- Added a headless collector page used from the desktop panel iframe.
- Added relay integration to `POST /ingest/dycast`.
- Added local Vite routing so `app/**` and dycast run on the same origin.
- Added runtime markers for version isolation.
- Adjusted room parsing and error reporting for local debugging.

The upstream dycast repository is retained under `vendor/dycast/.git` with
remote `https://github.com/skmcj/dycast.git` so future maintainers can compare
the local fork against the original project.

If this project is packaged or published at
https://github.com/mekos2772/live-director, include this notice and retain the
upstream dycast attribution in the README.

