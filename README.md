# Lighthouse

Lighthouse serves one local readiness endpoint: `GET /ready`. It uses only the Python standard library. It binds to `127.0.0.1` and reads the configured status file on each request.

## Run locally

Use Python 3.13. Create a temporary directory and run the server from the repository root:

```sh
status_dir=$(mktemp -d)
printf 'ready\n' > "$status_dir/status"
python3 -B ready.py --status-file "$status_dir/status" --port 18484
```

In a second terminal, run `curl -i http://127.0.0.1:18484/ready`. Expect `200` and `{"ready":true}`. Leading and trailing whitespace is ignored, so a trailing newline is fine. The token is case-sensitive: a missing or unreadable file, `READY`, or `not ready` returns `503` and `{"ready":false}`. Stop the server with Ctrl+C and remove the temporary directory when finished.

## Run tests

```sh
python3 -B -m unittest discover -v
```

The suite uses temporary files and loopback HTTP with dynamically assigned ports. The unreadable-file case injects a deterministic `PermissionError` so it also works when the test user could bypass file mode bits. The offline staging harness separately verifies permission denial under the service UID.
