# Nuke host API mock

A stand-in for the Griptape Nodes engine that speaks the Nuke host API, with a browser control panel. Point the
Nuke client at it to push it into any state the API allows: failed, cancelled, and refused runs; forced takeovers;
dropped connections; slow, held, or missing replies; an engine that goes unresponsive mid-run; and junk the client
must ignore. Every frame in both directions shows in the panel's log.

It is one Python file and the standard library: no install step, any Python 3.10 or later.

## Run it

From the root of this repo (`Nuke Testing Project`):

```bash
# Simulation: the mock answers everything itself, and lists itself on Griptape Cloud so Nuke can pick it
uv run --no-project python libraries/griptape-nodes-library-qa/tools/nuke_host_mock/mock_host_engine.py --open --cloud --port 18135

# Real engine: the same, but requests go on to your own engine and its replies and events come back through the panel
uv run --no-project python libraries/griptape-nodes-library-qa/tools/nuke_host_mock/mock_host_engine.py --open --cloud --relay --port 18135
```

`--port 18135` keeps the mock off 18125, which a running engine already holds. The panel opens at
`http://127.0.0.1:18126/`. In Nuke, refresh the Engine list and pick **Nuke host API mock - <your Mac's name>**.
Stop the mock with Ctrl+C; it takes itself out of the engine list as it goes.

| Flag | What it does |
|---|---|
| `--cloud` | List the mock as an engine on Griptape Cloud. The Nuke client only finds engines this way. |
| `--relay` | Forward requests to a real engine through Griptape Cloud. `--engine-id` picks one; without it, the only engine that answers. |
| `--open` | Open the panel in your browser. |
| `--port`, `--panel-port` | The mock's own port (default 18125) and the panel's (default 18126). |
| `--env-file` | A `.env` holding `GT_CLOUD_API_KEY`, read before the engine's own. |
| `--relay-url`, `--registry-url` | Point at a non-production Griptape Cloud. |

## API key

`--cloud` and `--relay` need a Griptape Cloud API key (`gt-…`) for the account your engine signs in to. The first
one found wins: `GT_CLOUD_API_KEY` in the environment, then `--env-file`, then the engine's workspace `.env`, then
`~/.config/griptape_nodes/.env`. The mock prints and shows where the key came from, never the key itself.

Never put the key in a file inside this repo: it is on GitHub. The repo's `.gitignore` leaves out `.env` files as a
backstop.

## Files

| File | What it is |
|---|---|
| `mock_host_engine.py` | The mock: WebSocket server, simulation, Griptape Cloud relay and listing, panel backend. |
| `mock_host_engine.html` | The control panel. Read from disk on each load. |
| `nuke_host_protocol.py` | A copy of the Nuke library's `nuke_host_api/protocol.py`, so the mock runs without that library. |
| `tests/` | The mock's tests. |

## Keeping it in step with the Nuke library

The mock copies the host API of `griptape-nodes-library-nuke` **v0.4.0**: its verbs, field defaults, result fields,
and failure wording. When the library changes its protocol, the mock needs the same change.

The tests check that. Most of them run anywhere:

```bash
uv run --no-project --with pytest --with pytest-asyncio python -m pytest libraries/griptape-nodes-library-qa/tools/nuke_host_mock
```

The drift guards compare the mock with the library itself, so they only run from the library's own environment and
are skipped elsewhere:

```bash
cd ~/Documents/GriptapeNodes/libraries/griptape-nodes-library-nuke
uv run python -m pytest "<path to this repo>/libraries/griptape-nodes-library-qa/tools/nuke_host_mock"
```

When one fails after a library update:

1. Copy the library's `nuke_host_api/protocol.py` over `nuke_host_protocol.py`, keeping the two header lines.
2. Bring `REQUEST_FIELDS`, the `Simulation` handlers, and `reply_presets` in line with `nuke_host_api/events.py` and
   `nuke_host_api/handlers/`.
3. Set `MIRRORED_LIBRARY_VERSION` to the library's new version, and update the version above.
