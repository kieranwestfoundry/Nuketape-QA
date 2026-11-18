"""Mock Griptape Nodes engine that speaks the Nuke host API over websocket_direct, steered from a browser panel."""

from __future__ import annotations

import argparse
import asyncio
import base64
import contextlib
import copy
import hashlib
import json
import os
import signal
import socket
import ssl
import struct
import sys
import time
import urllib.error
import urllib.request
import uuid
import webbrowser
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from nuke_host_protocol import (
    PARAMETER_SECTIONS,
    PROTOCOL_VERSION,
    SUPPORTED_PROTOCOL_VERSIONS,
    VALUE_TYPES,
    DisconnectCause,
    ExecutionState,
    NodeState,
    Notification,
    Verb,
)

# The griptape-nodes-library-nuke version whose host API this mock copies: handlers, wording, and field defaults.
MIRRORED_LIBRARY_VERSION = "0.4.0"
PANEL_HTML = Path(__file__).with_name("mock_host_engine.html")
DEFAULT_HOST = "127.0.0.1"
DEFAULT_ENGINE_PORT = 18125
DEFAULT_PANEL_PORT = 18126
# The real transport accepts these two paths and 404s every other one during the handshake.
ENGINE_PATHS = ("/", "/ws/engines/events")

VERBS: tuple[str, ...] = tuple(value for name, value in vars(Verb).items() if not name.startswith("_"))
NOTIFICATIONS: tuple[str, ...] = tuple(value for name, value in vars(Notification).items() if not name.startswith("_"))

RULE_MODES = ("auto", "success", "failure", "hold", "drop")
RUN_PLANS = ("succeed", "fail", "hang")
LOAD_PLANS = ("ok", "fail_cleared")

# Field defaults copied from nuke_host_api/events.py. _REQUIRED marks a field with no default.
_REQUIRED = object()
REQUEST_FIELDS: dict[str, dict[str, Any]] = {
    Verb.CONNECT: {"client_protocol_versions": [], "client_name": "", "force": False},
    Verb.DISCONNECT: {"client_name": ""},
    Verb.PING: {},
    Verb.LIST_WORKFLOWS: {"runnable_only": True, "templates_only": False},
    Verb.DESCRIBE_WORKFLOW: {"workflow_id": _REQUIRED},
    Verb.LOAD_WORKFLOW: {"workflow_id": "", "file_path": ""},
    Verb.EXECUTE_WORKFLOW: {"workflow_id": "", "inputs": {}, "unresolve_first": False},
    Verb.GET_EXECUTION_STATE: {},
    Verb.GET_PARAMETER_VALUES: {"sections": []},
    Verb.SET_PARAMETER_VALUES: {"inputs": {}},
    Verb.CANCEL_EXECUTION: {},
    Verb.LIST_PROJECTS: {"include_system_builtins": False},
    Verb.GET_CURRENT_PROJECT: {},
    Verb.SET_CURRENT_PROJECT: {"project_id": None},
    Verb.DESCRIBE_PROJECT: {"project_id": _REQUIRED},
}
# RequestPayload's own fields, which the engine echoes back on every result.
_REQUEST_BASE_FIELDS: dict[str, Any] = {"broadcast_result": True, "failure_log_level": None, "fields": None}


# --------------------------------------------------------------------------------------------
# WebSocket (RFC 6455), stdlib only so the mock runs with any Python 3.10+ and no install step.
# --------------------------------------------------------------------------------------------

_WS_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
MAX_FRAME_BYTES = 64 * 1024 * 1024
OP_CONTINUATION, OP_TEXT, OP_BINARY, OP_CLOSE, OP_PING, OP_PONG = 0x0, 0x1, 0x2, 0x8, 0x9, 0xA


class FramingError(Exception):
    """The peer sent bytes that are not a usable WebSocket frame."""


def accept_key(key: str) -> str:
    return base64.b64encode(hashlib.sha1((key + _WS_GUID).encode()).digest()).decode()


def _xor(data: bytes, key: bytes) -> bytes:
    if not data:
        return data
    repeated = (key * (len(data) // 4 + 1))[: len(data)]
    return (int.from_bytes(data, "big") ^ int.from_bytes(repeated, "big")).to_bytes(len(data), "big")


def encode_frame(opcode: int, payload: bytes, *, mask: bool = False) -> bytes:
    """Servers send unmasked frames; ``mask`` exists so a test client can share this encoder."""
    head = bytearray([0x80 | opcode])
    mask_bit = 0x80 if mask else 0
    length = len(payload)
    if length < 126:
        head.append(mask_bit | length)
    elif length < 1 << 16:
        head.append(mask_bit | 126)
        head += struct.pack("!H", length)
    else:
        head.append(mask_bit | 127)
        head += struct.pack("!Q", length)
    if mask:
        key = os.urandom(4)
        head += key
        payload = _xor(payload, key)
    return bytes(head) + payload


async def read_frame(reader: asyncio.StreamReader) -> tuple[bool, int, bytes]:
    first, second = await reader.readexactly(2)
    length = second & 0x7F
    if length == 126:
        (length,) = struct.unpack("!H", await reader.readexactly(2))
    elif length == 127:
        (length,) = struct.unpack("!Q", await reader.readexactly(8))
    if length > MAX_FRAME_BYTES:
        raise FramingError(f"a {length}-byte frame exceeds the mock's {MAX_FRAME_BYTES}-byte limit")
    key = await reader.readexactly(4) if second & 0x80 else b""
    data = await reader.readexactly(length)
    return bool(first & 0x80), first & 0x0F, _xor(data, key) if key else data


class WebSocket:
    """One upgraded connection, written by its own task like the real transport, so a slow reader stalls nobody."""

    def __init__(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter, *, mask: bool = False) -> None:
        self.reader = reader
        self.writer = writer
        self.closed = False
        self._mask = mask
        self._queue: asyncio.Queue[bytes | None] = asyncio.Queue()
        self._writer_task = asyncio.create_task(self._drain())

    async def _drain(self) -> None:
        try:
            while True:
                chunk = await self._queue.get()
                if chunk is None:
                    break
                self.writer.write(chunk)
                await self.writer.drain()
        except (ConnectionError, OSError):
            pass
        finally:
            self.closed = True
            with contextlib.suppress(Exception):
                self.writer.close()

    def send_text(self, text: str) -> None:
        if not self.closed:
            self._queue.put_nowait(encode_frame(OP_TEXT, text.encode(), mask=self._mask))

    def send_binary(self, data: bytes) -> None:
        if not self.closed:
            self._queue.put_nowait(encode_frame(OP_BINARY, data, mask=self._mask))

    def close(self, code: int = 1000, reason: str = "") -> None:
        if self.closed:
            return
        self._queue.put_nowait(encode_frame(OP_CLOSE, struct.pack("!H", code) + reason.encode()[:120], mask=self._mask))
        self._stop_writer()

    def abort(self) -> None:
        """Drop the TCP connection with no close frame, the way a crashed engine looks to a host."""
        self.writer.transport.abort()
        self._stop_writer()

    def _stop_writer(self) -> None:
        # The writer task closes the transport once it reaches this sentinel, so every exit path must queue it.
        if not self.closed:
            self.closed = True
            self._queue.put_nowait(None)

    async def recv(self) -> str | None:
        """Next text or binary message decoded as UTF-8, or None once the peer has gone."""
        parts: list[bytes] = []
        while True:
            try:
                fin, opcode, data = await read_frame(self.reader)
            except (asyncio.IncompleteReadError, ConnectionError, OSError, FramingError):
                self._stop_writer()
                return None
            if opcode == OP_PING:
                if not self.closed:
                    self._queue.put_nowait(encode_frame(OP_PONG, data, mask=self._mask))
                continue
            if opcode == OP_PONG:
                continue
            if opcode == OP_CLOSE:
                self.close(struct.unpack("!H", data[:2])[0] if len(data) >= 2 else 1000)
                return None
            if opcode in (OP_TEXT, OP_BINARY):
                parts = [data]
            elif opcode == OP_CONTINUATION:
                parts.append(data)
            else:
                self.close(1002, "unknown opcode")
                return None
            if fin:
                return b"".join(parts).decode("utf-8", errors="replace")


@dataclass
class HttpRequest:
    method: str
    target: str
    path: str
    headers: dict[str, str]

    @property
    def wants_websocket(self) -> bool:
        return "websocket" in self.headers.get("upgrade", "").lower() and "sec-websocket-key" in self.headers


async def read_http_request(reader: asyncio.StreamReader) -> HttpRequest | None:
    try:
        raw = await reader.readuntil(b"\r\n\r\n")
    except (asyncio.IncompleteReadError, asyncio.LimitOverrunError, ConnectionError, OSError):
        return None
    lines = raw.decode("latin-1").split("\r\n")
    request_line = lines[0].split(" ")
    if len(request_line) < 3:
        return None
    headers: dict[str, str] = {}
    for line in lines[1:]:
        name, sep, value = line.partition(":")
        if sep:
            headers[name.strip().lower()] = value.strip()
    return HttpRequest(request_line[0], request_line[1], urlsplit(request_line[1]).path, headers)


async def respond(writer: asyncio.StreamWriter, status: str, body: bytes, content_type: str) -> None:
    head = (
        f"HTTP/1.1 {status}\r\nContent-Type: {content_type}\r\nContent-Length: {len(body)}\r\n"
        "Cache-Control: no-store\r\nConnection: close\r\n\r\n"
    )
    writer.write(head.encode() + body)
    with contextlib.suppress(Exception):
        await writer.drain()
        writer.close()


async def upgrade(request: HttpRequest, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> WebSocket:
    writer.write(
        (
            "HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
            f"Sec-WebSocket-Accept: {accept_key(request.headers['sec-websocket-key'])}\r\n\r\n"
        ).encode()
    )
    await writer.drain()
    return WebSocket(reader, writer)


# --------------------------------------------------------------------------------------------
# Wire shapes
# --------------------------------------------------------------------------------------------


def result_type_for(verb: str, ok: bool) -> str:
    return verb.removesuffix("Request") + ("ResultSuccess" if ok else "ResultFailure")


def success_body(message: str, **fields: Any) -> dict[str, Any]:
    return {
        **fields,
        "result_details": {"result_details": [{"level": 10, "message": message}]},
        "altered_workflow_state": False,
    }


def failure_body(attempted: str, because: str, *, error: str = "RuntimeError", **fields: Any) -> dict[str, Any]:
    """Same wording rule as ``nuke_host_api.dispatch.failure``; ``exception`` is how the engine's converter writes it."""
    message = f"Attempted {attempted}. Failed because {because}"
    return {
        **fields,
        "result_details": {"result_details": [{"level": 40, "message": message}]},
        "altered_workflow_state": False,
        "exception": {"type": f"builtins.{error}", "message": message, "traceback": None},
    }


def app_event_frame(topic: str, payload_type: str, payload: dict[str, Any]) -> dict[str, Any]:
    return {
        "type": "app_event",
        "topic": topic,
        "payload": {"event_type": "AppEvent", "payload_type": payload_type, "payload": payload},
    }


def echo_request(verb: str, sent: dict[str, Any], request_id: Any) -> dict[str, Any]:
    """The engine structures the request into its dataclass, so unknown fields vanish and defaults appear."""
    echoed: dict[str, Any] = {}
    for name, default in REQUEST_FIELDS.get(verb, {}).items():
        if name in sent:
            echoed[name] = sent[name]
        elif default is not _REQUIRED:
            echoed[name] = copy.deepcopy(default)
    for name, default in _REQUEST_BASE_FIELDS.items():
        echoed[name] = sent.get(name, default)
    echoed["request_id"] = request_id
    return echoed


def missing_required(verb: str, sent: dict[str, Any]) -> list[str]:
    return [name for name, default in REQUEST_FIELDS.get(verb, {}).items() if default is _REQUIRED and name not in sent]


# --------------------------------------------------------------------------------------------
# Fixtures: a small registry of workflows and projects the simulation answers from
# --------------------------------------------------------------------------------------------


def descriptor(value_type: str, value: Any, engine_type: str) -> dict[str, Any]:
    return {"value_type": value_type, "value": value, "engine_type": engine_type}


def media(path: str, first: int | None = None, last: int | None = None) -> dict[str, Any]:
    suffix = Path(path).suffix.lstrip(".").lower()
    return {"path": path, "format": suffix or None, "first": first, "last": last}


def param(
    node: str,
    parameter: str,
    value_type: str,
    *,
    name: str = "",
    is_list: bool | None = False,
    is_sequence: bool = False,
    choices: list[str] | None = None,
    tooltip: str = "",
    settable: bool = True,
    hidden: bool = False,
    default_value: Any = None,
    file_format: str | None = None,
) -> dict[str, Any]:
    return {
        "node": node,
        "parameter": parameter,
        "name": name or parameter,
        "type": value_type,
        "is_list": is_list,
        "is_sequence": is_sequence,
        # Same shape as a value descriptor's value; an unset default is [] for a list and None otherwise.
        "default_value": ([] if is_list else None) if default_value is None else default_value,
        "choices": choices or [],
        # The engine's FileFormat trait: image, video, audio, threed, or None when unmarked.
        "file_format": file_format,
        "tooltip": tooltip,
        "settable": settable,
        "hidden": hidden,
    }


def unset_values(params: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    values: dict[str, dict[str, Any]] = {}
    for p in params:
        empty: Any = [] if p["is_list"] else None
        values.setdefault(p["node"], {})[p["parameter"]] = descriptor(
            p["type"], empty, "list" if p["is_list"] else "NoneType"
        )
    return values


SHOT_ROOT = "/show/sq010/sh040"


def fixture_workflows() -> dict[str, dict[str, Any]]:
    smoke_outputs = [
        param("End Flow", "was_successful", "GTBool"),
        param("End Flow", "result_details", "GTText"),
        param("End Flow", "summary", "GTText"),
    ]
    cleanup_outputs = [
        param("End Flow", "cleaned", "GTImage", name="Cleaned plate", is_sequence=True, file_format="image"),
        param("End Flow", "preview", "GTMovie", name="Preview", file_format="video"),
        param("End Flow", "frames_written", "GTInt", name="Frames written", is_list=True),
        param("End Flow", "reference_still", "GTImage", name="Reference still"),
    ]
    workflows: dict[str, dict[str, Any]] = {
        "nuke_api_smoke": {
            "id": "nuke_api_smoke",
            "name": "Nuke API Smoke",
            "description": "Text-only smoke workflow, the one INTEGRATION.md uses in its examples.",
            "file_path": "/workspace/nuke_api_smoke.py",
            "runnable": True,
            "unavailable_reason": "",
            "nodes": ["Start Flow", "Agent", "End Flow"],
            "inputs": [
                param("Start Flow", "topic", "GTText", name="Topic", tooltip="What the shot is about."),
                param(
                    "Start Flow",
                    "size",
                    "GTText",
                    name="Size",
                    choices=["1024x1024", "1536x1024", "1024x1536"],
                    default_value="1024x1024",
                ),
                param("Start Flow", "frame_rate", "GTFloat", name="Frame Rate", default_value=24.0),
            ],
            "outputs": smoke_outputs,
            "input_values": {
                "Start Flow": {
                    "topic": descriptor("GTText", "a quiet harbour at dusk", "str"),
                    "size": descriptor("GTText", "1024x1024", "str"),
                    "frame_rate": descriptor("GTFloat", 24.0, "float"),
                }
            },
            "output_values": unset_values(smoke_outputs),
            "unavailable": [],
            "run_outputs": {
                "End Flow": {
                    "was_successful": descriptor("GTBool", True, "bool"),
                    "result_details": descriptor("GTText", "[SUCCEEDED] the run reported no failures", "str"),
                    "summary": descriptor("GTText", "the run wrote 1 image", "str"),
                }
            },
            "fail_node": "Agent",
            "fail_detail": "Agent: the model provider answered 429 Too Many Requests.",
        },
        "plate_cleanup": {
            "id": "plate_cleanup",
            "name": "Plate Cleanup",
            "description": "Sequence in, sequence and preview movie out. Exercises every media shape.",
            "file_path": "/workspace/plate_cleanup.py",
            "runnable": True,
            "unavailable_reason": "",
            "nodes": ["Start Flow", "Load Plate", "Paint Out Rig", "Write EXR", "End Flow"],
            "inputs": [
                param(
                    "Start Flow",
                    "plate",
                    "GTImage",
                    name="Plate",
                    is_sequence=True,
                    tooltip="Frame-padded plate to clean.",
                    file_format="image",
                ),
                param("Start Flow", "prompt", "GTText", name="Prompt"),
                param("Start Flow", "strength", "GTFloat", name="Strength", default_value=0.5),
                param("Start Flow", "seed", "GTInt", name="Seed", default_value=0),
                param(
                    "Start Flow",
                    "mode",
                    "GTText",
                    name="Mode",
                    choices=["inpaint", "outpaint"],
                    default_value="inpaint",
                ),
                param("Start Flow", "debug_overlay", "GTBool", name="Debug overlay", hidden=True),
                param("Start Flow", "model_revision", "GTText", name="Model revision", settable=False),
            ],
            "outputs": cleanup_outputs,
            "input_values": {
                "Start Flow": {
                    "plate": descriptor(
                        "GTImage", media(f"{SHOT_ROOT}/plates/bg01/sh040_bg01.####.exr", 1001, 1096), "Sequence"
                    ),
                    "prompt": descriptor("GTText", "remove the tracking markers on the wall", "str"),
                    "strength": descriptor("GTFloat", 0.65, "float"),
                    "seed": descriptor("GTInt", 42, "int"),
                    "mode": descriptor("GTText", "inpaint", "str"),
                    "debug_overlay": descriptor("GTBool", False, "bool"),
                    "model_revision": descriptor("GTText", "flux-fill-dev r3", "str"),
                }
            },
            "output_values": {
                "End Flow": {
                    k: v for k, v in unset_values(cleanup_outputs)["End Flow"].items() if k != "reference_still"
                }
            },
            "unavailable": [
                {
                    "section": "outputs",
                    "node": "End Flow",
                    "parameter": "reference_still",
                    "reason": "The value is a URL, and this protocol version reports local paths only.",
                }
            ],
            "run_outputs": {
                "End Flow": {
                    "cleaned": descriptor(
                        "GTImage",
                        media(f"{SHOT_ROOT}/comp/gt/cleanup_v003/sh040_cleanup_v003.####.exr", 1001, 1096),
                        "Sequence",
                    ),
                    "preview": descriptor(
                        "GTMovie", media(f"{SHOT_ROOT}/comp/gt/cleanup_v003/sh040_cleanup_v003.mov"), "VideoUrlArtifact"
                    ),
                    "frames_written": descriptor("GTInt", [1001, 1002, 1003, 1004], "list"),
                }
            },
            "fail_node": "Paint Out Rig",
            "fail_detail": "Paint Out Rig: CUDA out of memory while processing frame 1043.",
        },
        "legacy_upscale": {
            "id": "legacy_upscale",
            "name": "Legacy Upscale",
            "description": "Registry entry whose file was deleted.",
            "file_path": "/workspace/legacy_upscale.py",
            "runnable": False,
            "unavailable_reason": "The workflow file is no longer on disk.",
            "nodes": [],
            "inputs": [],
            "outputs": [],
            "input_values": {},
            "output_values": {},
            "unavailable": [],
            "run_outputs": {},
            "fail_node": "",
            "fail_detail": "",
        },
        "unsaved_sketch": {
            "id": "unsaved_sketch",
            "name": "Unsaved sketch",
            "description": "A graph with no Nuke Start Flow or End Flow, so it declares no shape.",
            "file_path": "/workspace/unsaved_sketch.py",
            "runnable": False,
            "unavailable_reason": "Declares no input or output shape.",
            "nodes": ["Start Flow", "Agent"],
            "inputs": [],
            "outputs": [],
            "input_values": {},
            "output_values": {},
            "unavailable": [],
            "run_outputs": {},
            "fail_node": "Agent",
            "fail_detail": "Agent: no prompt connected.",
        },
    }
    # A library's workflow, which the engine opens as a copy: what ListWorkflows' templates_only keeps.
    template = copy.deepcopy(workflows["nuke_api_smoke"])
    template.update(
        id="smoke_template",
        name="Nuke API Smoke (template)",
        description="A workflow a library ships. Loading it opens a copy.",
        file_path="/libraries/griptape-nodes-library-nuke/workflows/templates/smoke_template.py",
        library_provided=True,
    )
    workflows["smoke_template"] = template
    return workflows


def workflow_entry(w: dict[str, Any]) -> dict[str, Any]:
    """One ListWorkflows entry. A library's workflow opens as a copy, so it counts as a template."""
    entry = {k: w[k] for k in ("id", "name", "description", "runnable", "unavailable_reason")}
    library_provided = bool(w.get("library_provided"))
    entry["template"] = library_provided or bool(w.get("template"))
    entry["library_provided"] = library_provided
    return entry


def fixture_projects() -> list[dict[str, Any]]:
    return [
        {
            "id": "system_defaults",
            "name": "System defaults",
            "file_path": "",
            "builtin": True,
            "workspace_dir": "/Users/artist/GriptapeNodes",
            "description": "",
            "validation_status": "GOOD",
            "problems": [],
            "available": True,
            "unavailable_reason": "",
        },
        {
            "id": "proj-sq010",
            "name": "SQ010 Comp",
            "file_path": "/projects/sq010/griptape-nodes-project.yml",
            "builtin": False,
            "workspace_dir": "/projects/sq010/workspace",
            "description": "Sequence 010 comp workspace.",
            "validation_status": "GOOD",
            "problems": [],
            "available": True,
            "unavailable_reason": "",
        },
        {
            "id": "proj-rnd",
            "name": "R&D Sandbox",
            "file_path": "/projects/rnd/griptape-nodes-project.yml",
            "builtin": False,
            "workspace_dir": "/projects/rnd/workspace",
            "description": "Scratch space for model tests.",
            "validation_status": "FLAWED",
            "problems": ["Unknown key 'render_farm' was ignored."],
            "available": True,
            "unavailable_reason": "",
        },
        {
            "id": "/projects/archive/griptape-nodes-project.yml",
            "name": "",
            "file_path": "/projects/archive/griptape-nodes-project.yml",
            "builtin": False,
            "workspace_dir": "",
            "description": "",
            "validation_status": "UNUSABLE",
            "problems": ["The template's adjacent config requires engine >=0.120.0."],
            "available": False,
            "unavailable_reason": "Requires engine >=0.120.0, and this engine is older.",
        },
    ]


def library_version() -> str:
    return MIRRORED_LIBRARY_VERSION


# --------------------------------------------------------------------------------------------
# Mock engine state
# --------------------------------------------------------------------------------------------


@dataclass
class Identity:
    engine_id: str
    session_id: str
    engine_name: str
    engine_version: str
    library_version: str

    @property
    def event_topic(self) -> str:
        return f"sessions/{self.session_id}/response"


@dataclass
class HostConnection:
    """A cloud host reaches the mock through Griptape Cloud, so it has no socket here, only the topic it replies on."""

    id: int
    peer: str
    path: str
    ws: WebSocket | None
    connected_at: float
    subscriptions: set[str] = field(default_factory=set)
    client_name: str = ""
    frames_in: int = 0
    frames_out: int = 0
    cloud: bool = False


@dataclass
class VerbRule:
    mode: str = "auto"
    delay_ms: int = 0
    success: dict[str, Any] | None = None
    failure: dict[str, Any] | None = None


@dataclass
class HeldRequest:
    hold_id: str
    conn_id: int
    verb: str
    request_id: Any
    response_topic: str
    request: dict[str, Any]
    received_at: float
    envelope: dict[str, Any] | None = None


@dataclass
class Reply:
    ok: bool
    body: dict[str, Any]
    result_type: str = ""
    after: Callable[[], None] | None = None


@dataclass
class Claim:
    client_name: str
    connected_at: float


FREEZE_MODES = ("silent", "keep_heartbeats", "vanish")
FREEZE_BACKLOGS = ("drop", "hold")


@dataclass
class HeldFrame:
    topic: str
    frame: dict[str, Any] | str
    kind: str
    label: str
    origin: int | None
    note: str
    at: float = 0.0


@dataclass
class Freeze:
    """An engine that stops answering: hosts get nothing back until it recovers, NukePingRequest included.

    Transport pings still answer, because the connection to the engine is still up.

    ``hold`` keeps what it would have sent and releases it on recovery, the way a stalled engine catches up;
    ``drop`` loses it, so a host can only find out what happened through the recovery verbs.
    """

    mode: str = "silent"
    backlog: str = "drop"
    arm_delay_ms: int = 0
    recover_after_s: float = 0.0
    armed: bool = False
    active: bool = False
    since: float = 0.0
    reason: str = ""
    dropped_frames: int = 0
    dropped_requests: int = 0
    unanswered_heartbeats: int = 0
    frames: deque[HeldFrame] = field(default_factory=lambda: deque(maxlen=5000))
    requests: list[tuple[int, dict[str, Any], bool, float]] = field(default_factory=list)


class Simulation:
    """Answers verbs from a fixture registry the way the library's handlers do, including their wording."""

    def __init__(self, engine: MockEngine) -> None:
        self.engine = engine
        self.reset()

    def reset(self) -> None:
        self.workflows = fixture_workflows()
        self.projects = fixture_projects()
        self.current_project = "proj-sq010"
        self.claim: Claim | None = None
        self.loaded = ""
        self.values: dict[str, dict[str, dict[str, Any]]] = {"inputs": {}, "outputs": {}}
        self.unavailable: list[dict[str, str]] = []
        self.running = False
        self.active_nodes: list[str] = []
        self.involved_nodes: list[str] = []
        self.last_outcome = ""
        self.last_outcome_detail = ""
        self.last_outcome_workflow = ""
        self.cancel_requested = False
        self.run_task: asyncio.Task[None] | None = None
        # Notifications begin at connect, and a library reload tears the bridge down until the next one.
        self.bridge_installed = False
        self.run_plan = "succeed"
        self.load_plan = "ok"
        self.step_ms = 600
        self.verbs_registered = True
        self.supported_versions: list[int] = list(SUPPORTED_PROTOCOL_VERSIONS)

    def snapshot(self) -> dict[str, Any]:
        return {
            "claim_holder": self.claim.client_name if self.claim else "",
            "claim_at": self.claim.connected_at if self.claim else 0.0,
            "loaded": self.loaded,
            "running": self.running,
            "active_nodes": self.active_nodes,
            "involved_nodes": self.involved_nodes,
            "last_outcome": self.last_outcome,
            "last_outcome_detail": self.last_outcome_detail,
            "current_project": self.current_project,
            "bridge_installed": self.bridge_installed,
            "run_plan": self.run_plan,
            "load_plan": self.load_plan,
            "step_ms": self.step_ms,
            "verbs_registered": self.verbs_registered,
            "supported_versions": self.supported_versions,
            "workflows": [
                {"id": w["id"], "name": w["name"], "runnable": w["runnable"]} for w in self.workflows.values()
            ],
            "projects": [{"id": p["id"], "name": p["name"] or p["id"]} for p in self.projects],
        }

    def notify(self, payload_type: str, payload: dict[str, Any]) -> None:
        self.engine.notify(payload_type, payload, through_bridge=True)

    def changed(self) -> None:
        self.engine.state_changed()

    def workflow(self, workflow_id: str) -> dict[str, Any] | None:
        return self.workflows.get(workflow_id)

    def loaded_workflow(self) -> dict[str, Any] | None:
        return self.workflows.get(self.loaded)

    def default_run_workflow(self) -> dict[str, Any]:
        return self.loaded_workflow() or self.workflows["nuke_api_smoke"]

    async def answer(self, verb: str, request: dict[str, Any], conn: HostConnection) -> Reply:
        handler = getattr(self, "_" + verb.removeprefix("Nuke").removesuffix("Request").lower())
        reply = handler(request, conn)
        self.changed()
        return reply

    # -- connect -------------------------------------------------------------------------------

    def _connect(self, request: dict[str, Any], conn: HostConnection) -> Reply:
        offered = list(request.get("client_protocol_versions") or [PROTOCOL_VERSION])
        mutual = sorted(set(offered) & set(self.supported_versions), reverse=True)
        if not mutual:
            return Reply(
                False,
                failure_body(
                    f"to connect a host speaking protocol version(s) {offered}",
                    f"this library supports {self.supported_versions}. "
                    "Update the host plugin, or install a library version that still supports it.",
                    error="ValueError",
                    supported_protocol_versions=self.supported_versions,
                    host_client_name="",
                    host_connected_at=0.0,
                    running=False,
                    workflow_id="",
                ),
            )

        client = str(request.get("client_name") or "").strip()
        if not client:
            return Reply(
                False,
                failure_body(
                    "to connect a host that sent no client_name",
                    "the host claim is keyed on the name, and two unnamed hosts cannot be told apart. "
                    "Send a client_name that differs per session, such as the script name and user.",
                    error="ValueError",
                    supported_protocol_versions=self.supported_versions,
                    host_client_name="",
                    host_connected_at=0.0,
                    running=False,
                    workflow_id="",
                ),
            )

        current = self.claim
        same_host = current is not None and current.client_name == client
        if current is not None and not same_host and not request.get("force"):
            when = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(current.connected_at))
            workflow_id = self.loaded or ""
            activity = (
                f"A workflow{f' ({workflow_id})' if workflow_id else ''} is running now. " if self.running else ""
            )
            return Reply(
                False,
                failure_body(
                    f"to connect {client}",
                    f"{current.client_name} connected to this engine at {when} and is the host it reports. {activity}"
                    "Send force=true to become that host instead. The other host is not disconnected, "
                    "keeps its own event subscription, and can still drive this engine.",
                    supported_protocol_versions=self.supported_versions,
                    host_client_name=current.client_name,
                    host_connected_at=current.connected_at,
                    running=self.running,
                    workflow_id=workflow_id,
                ),
            )

        displaced = "" if current is None or same_host else current.client_name
        self.claim = Claim(client, time.time())
        conn.client_name = client
        if displaced:
            self.engine.notify(
                Notification.HOST_DISCONNECT,
                {
                    "client_name": displaced,
                    "cause": DisconnectCause.CLAIM_TAKEN,
                    "reason": f"{client} connected with force and is the host this engine now reports. "
                    "Disconnect, and connect again with force to take it back.",
                    "replaced_by": client,
                },
                through_bridge=False,
            )
        self.bridge_installed = True
        identity = self.engine.identity
        return Reply(
            True,
            success_body(
                f"Connected {client} on host API protocol version {mutual[0]}.",
                protocol_version=mutual[0],
                supported_protocol_versions=self.supported_versions,
                engine_version=identity.engine_version,
                library_version=identity.library_version,
                event_topic=identity.event_topic,
                value_types=list(VALUE_TYPES),
                engine_id=identity.engine_id,
                session_id=identity.session_id,
                engine_name=identity.engine_name,
                host_client_name=client,
                host_connected_at=self.claim.connected_at,
                displaced_client_name=displaced,
            ),
        )

    def _disconnect(self, request: dict[str, Any], conn: HostConnection) -> Reply:
        client = str(request.get("client_name") or "").strip()
        if not client:
            return Reply(
                False,
                failure_body(
                    "to disconnect a host that sent no client_name",
                    "the host claim is keyed on the name. Send the client_name this host connected with.",
                    error="ValueError",
                ),
            )
        released = self.claim is not None and self.claim.client_name == client
        if released:
            self.claim = None
            details = f"Released the host claim held by {client}."
        elif self.claim is None:
            details = f"{client} held no claim, and no host holds one."
        else:
            details = f"{client} held no claim. {self.claim.client_name} holds it and keeps it."
        return Reply(
            True,
            success_body(details, released=released, host_client_name=self.claim.client_name if self.claim else ""),
        )

    def _ping(self, request: dict[str, Any], conn: HostConnection) -> Reply:
        # Answered by the engine itself, so unlike a transport ping it stops when the engine does.
        return Reply(True, success_body("Engine is alive."))

    # -- workflows -----------------------------------------------------------------------------

    def _listworkflows(self, request: dict[str, Any], conn: HostConnection) -> Reply:
        runnable_only = request.get("runnable_only", True) is not False
        templates_only = request.get("templates_only") is True
        entries = [
            entry
            for entry in map(workflow_entry, self.workflows.values())
            if (entry["runnable"] or not runnable_only) and (entry["template"] or not templates_only)
        ]
        return Reply(True, success_body(f"Listed {len(entries)} workflow(s) for a host client.", workflows=entries))

    def _describeworkflow(self, request: dict[str, Any], conn: HostConnection) -> Reply:
        workflow_id = str(request.get("workflow_id") or "")
        wf = self.workflow(workflow_id)
        if wf is None:
            return Reply(
                False,
                failure_body(
                    f"to describe workflow '{workflow_id}'",
                    "no workflow with that name is registered.",
                    workflow_id=workflow_id,
                ),
            )
        return Reply(
            True,
            success_body(
                f"Described workflow '{workflow_id}' for a host client.",
                workflow_id=workflow_id,
                name=wf["name"],
                description=wf["description"],
                inputs=copy.deepcopy(wf["inputs"]),
                outputs=copy.deepcopy(wf["outputs"]),
            ),
        )

    def _loadworkflow(self, request: dict[str, Any], conn: HostConnection) -> Reply:
        workflow_id = str(request.get("workflow_id") or "")
        file_path = str(request.get("file_path") or "")
        if workflow_id and file_path:
            return Reply(
                False,
                failure_body(
                    "to load a workflow",
                    f"both workflow_id '{workflow_id}' and file_path '{file_path}' were given, "
                    "and they may name different workflows. Send one.",
                    error="ValueError",
                    workflow_id="",
                    engine_state_cleared=False,
                ),
            )
        if not workflow_id and not file_path:
            return Reply(
                False,
                failure_body(
                    "to load a workflow",
                    "neither workflow_id nor file_path was given, so there is nothing to load.",
                    error="ValueError",
                    workflow_id="",
                    engine_state_cleared=False,
                ),
            )
        if self.running:
            return Reply(
                False,
                failure_body(
                    f"to load '{workflow_id or file_path}'",
                    "the engine is already executing or loading a workflow, and loading discards the graph in use. "
                    "Wait for it to finish, or cancel a run with NukeCancelExecutionRequest, then retry.",
                    workflow_id=workflow_id,
                    engine_state_cleared=False,
                ),
            )
        if file_path:
            match = next((w for w in self.workflows.values() if w["file_path"] == file_path), None)
            if match is None:
                return Reply(
                    False,
                    failure_body(
                        f"to load the workflow file '{file_path}'",
                        f"the engine could not import it. No such file: {file_path}",
                        workflow_id="",
                        engine_state_cleared=False,
                    ),
                )
            workflow_id = match["id"]

        attempted = f"to load workflow '{workflow_id}'"
        wf = self.workflow(workflow_id)
        if wf is None:
            return Reply(
                False,
                failure_body(
                    attempted,
                    "no workflow with that name is registered.",
                    workflow_id=workflow_id,
                    engine_state_cleared=False,
                ),
            )
        if self.load_plan == "fail_cleared" or wf["unavailable_reason"].startswith("The workflow file"):
            self._clear_loaded()
            reason = wf["unavailable_reason"] or "A node library this workflow uses is not registered."
            return Reply(
                False,
                failure_body(
                    attempted,
                    "the engine could not load it, and the engine's object state was cleared before it tried, "
                    f"so nothing is loaded now. {reason}",
                    workflow_id=workflow_id,
                    engine_state_cleared=True,
                ),
            )

        self.loaded = workflow_id
        self.values = {
            "inputs": copy.deepcopy(wf["input_values"]),
            "outputs": copy.deepcopy(wf["output_values"]),
        }
        self.unavailable = copy.deepcopy(wf["unavailable"])
        return Reply(
            True,
            success_body(
                f"Loaded workflow '{workflow_id}' for a host client.",
                workflow_id=workflow_id,
                name=wf["name"],
                inputs=copy.deepcopy(wf["inputs"]),
                outputs=copy.deepcopy(wf["outputs"]),
                input_values=copy.deepcopy(self.values["inputs"]),
                output_values=copy.deepcopy(self.values["outputs"]),
                unavailable=copy.deepcopy(self.unavailable),
            ),
        )

    def _clear_loaded(self) -> None:
        self.loaded = ""
        self.values = {"inputs": {}, "outputs": {}}
        self.unavailable = []

    # -- execution -----------------------------------------------------------------------------

    def _executeworkflow(self, request: dict[str, Any], conn: HostConnection) -> Reply:
        requested = str(request.get("workflow_id") or "")
        attempted = f"to execute workflow '{requested}'" if requested else "to execute the loaded workflow"
        if self.running:
            return Reply(
                False,
                failure_body(
                    attempted,
                    "the engine is already executing or loading a workflow. Wait for it to "
                    "finish, or cancel a run with NukeCancelExecutionRequest, then retry.",
                    workflow_id=requested,
                    applied_inputs=[],
                    rejected_inputs=[],
                ),
            )
        wf = self.loaded_workflow()
        if wf is None:
            return Reply(
                False,
                failure_body(
                    attempted,
                    "no workflow is loaded, so there is nothing to run. Load one with NukeLoadWorkflowRequest.",
                    workflow_id=requested,
                    applied_inputs=[],
                    rejected_inputs=[],
                ),
            )
        if requested and requested != self.loaded:
            return Reply(
                False,
                failure_body(
                    attempted,
                    f"the engine has '{self.loaded}' loaded, not '{requested}'. "
                    "Load it with NukeLoadWorkflowRequest first, then execute.",
                    workflow_id=requested,
                    applied_inputs=[],
                    rejected_inputs=[],
                ),
            )
        inputs = inputs_of(request)
        if carries_values(inputs) and not wf["inputs"]:
            return Reply(
                False,
                failure_body(
                    attempted,
                    f"the loaded workflow '{self.loaded}' declares no input parameters, so none of the inputs sent "
                    "could be applied. An unsaved graph an editor user is working on has no declared shape: save "
                    "it and load it by id, or send no inputs to run the graph as it stands.",
                    workflow_id=self.loaded,
                    applied_inputs=[],
                    rejected_inputs=[],
                ),
            )
        applied, rejected = self._apply_inputs(inputs, wf)
        self.running = True
        self.cancel_requested = False
        self.involved_nodes = list(wf["nodes"])
        self.active_nodes = []
        unresolved = " from unresolved" if request.get("unresolve_first") else ""
        return Reply(
            True,
            success_body(
                f"Started workflow '{self.loaded}'{unresolved}.",
                workflow_id=self.loaded,
                applied_inputs=applied,
                rejected_inputs=rejected,
            ),
            after=lambda: self._start_run(wf),
        )

    def _start_run(self, wf: dict[str, Any]) -> None:
        self.run_task = self.engine.spawn(self._run(wf))

    async def _run(self, wf: dict[str, Any]) -> None:
        nodes: list[str] = list(wf["nodes"])
        state, detail, terminal = ExecutionState.SUCCEEDED, "Workflow finished.", ""
        await asyncio.sleep(0.05)
        if len(nodes) > 1:
            self.notify(Notification.EXECUTION_NODES, {"involved_nodes": nodes})
        for node in nodes:
            if self.cancel_requested:
                state, detail, terminal = ExecutionState.CANCELLED, "Workflow cancelled.", ""
                break
            self.active_nodes = [node]
            self.notify(Notification.NODE_STATE, {"node_name": node, "state": NodeState.RUNNING, "detail": ""})
            self.changed()
            await self._step(hang=self.run_plan == "hang" and node == (wf["fail_node"] or nodes[-1]))
            if self.cancel_requested:
                state, detail, terminal = ExecutionState.CANCELLED, "Workflow cancelled.", ""
                break
            if self.run_plan == "fail" and node == wf["fail_node"]:
                self.notify(
                    Notification.NODE_STATE, {"node_name": node, "state": NodeState.FAILED, "detail": wf["fail_detail"]}
                )
                state, detail, terminal = ExecutionState.FAILED, wf["fail_detail"], ""
                break
            self._publish_node_values(node, wf)
            self.notify(Notification.NODE_STATE, {"node_name": node, "state": NodeState.RESOLVED, "detail": ""})
            terminal = node
        self.active_nodes = []
        if len(nodes) > 1:
            self.notify(Notification.EXECUTION_NODES, {"involved_nodes": []})
        self.last_outcome, self.last_outcome_detail, self.last_outcome_workflow = state, detail, wf["id"]
        self.notify(Notification.EXECUTION_STATE, {"state": state, "terminal_node": terminal, "detail": detail})
        self.running = False
        self.involved_nodes = []
        self.cancel_requested = False
        self.changed()

    async def _step(self, *, hang: bool) -> None:
        deadline = None if hang else time.monotonic() + self.step_ms / 1000
        while not self.cancel_requested and (deadline is None or time.monotonic() < deadline):
            await asyncio.sleep(0.05)

    def _publish_node_values(self, node: str, wf: dict[str, Any]) -> None:
        if node == "Start Flow":
            for name, value in self.values["inputs"].get(node, {}).items():
                self.notify(Notification.PARAMETER_VALUE, {"node_name": node, "parameter_name": name, "value": value})
        produced = wf["run_outputs"].get(node, {})
        for name, value in produced.items():
            self.values["outputs"].setdefault(node, {})[name] = copy.deepcopy(value)
            self.notify(Notification.PARAMETER_VALUE, {"node_name": node, "parameter_name": name, "value": value})

    def _getexecutionstate(self, request: dict[str, Any], conn: HostConnection) -> Reply:
        if not self.loaded:
            return Reply(
                False,
                failure_body(
                    "to read the engine's execution state",
                    "no workflow is loaded, so there is no flow to report on. Load one with NukeLoadWorkflowRequest.",
                ),
            )
        current = self.last_outcome_workflow == self.loaded
        return Reply(
            True,
            success_body(
                "Read the engine's execution state.",
                running=self.running,
                active_nodes=list(self.active_nodes),
                involved_nodes=list(self.involved_nodes),
                workflow_id=self.loaded,
                last_outcome=self.last_outcome if current else "",
                last_outcome_detail=self.last_outcome_detail if current else "",
            ),
        )

    def _cancelexecution(self, request: dict[str, Any], conn: HostConnection) -> Reply:
        attempted = "to cancel the running workflow"
        if not self.loaded:
            return Reply(False, failure_body(attempted, "no workflow is loaded, so there is nothing to cancel."))
        if not self.running:
            return Reply(False, failure_body(attempted, "the engine refused. No flow is executing."))
        self.cancel_requested = True
        return Reply(True, success_body("Requested cancellation of the running workflow."))

    # -- values --------------------------------------------------------------------------------

    def _getparametervalues(self, request: dict[str, Any], conn: HostConnection) -> Reply:
        attempted = "to read declared parameter values"
        raw = request.get("sections") or []
        sections = list(dict.fromkeys(raw)) if raw else list(PARAMETER_SECTIONS)
        unknown = [s for s in sections if s not in PARAMETER_SECTIONS]
        if unknown:
            return Reply(
                False,
                failure_body(
                    attempted,
                    f"section(s) {unknown} are not recognized. Use one or more of {list(PARAMETER_SECTIONS)}.",
                    error="ValueError",
                ),
            )
        if not self.loaded:
            return Reply(
                False,
                failure_body(
                    attempted,
                    "no workflow is loaded, so there are no parameters to read. Load one with NukeLoadWorkflowRequest.",
                ),
            )
        return Reply(
            True,
            success_body(
                f"Read {len(sections)} section(s) of parameter values for '{self.loaded}'.",
                workflow_id=self.loaded,
                requested_sections=sections,
                inputs=copy.deepcopy(self.values["inputs"]) if "inputs" in sections else {},
                outputs=copy.deepcopy(self.values["outputs"]) if "outputs" in sections else {},
                unavailable=[u for u in self.unavailable if u["section"] in sections],
            ),
        )

    def _setparametervalues(self, request: dict[str, Any], conn: HostConnection) -> Reply:
        attempted = "to set parameter values on the loaded workflow"
        inputs = inputs_of(request)
        if not carries_values(inputs):
            return Reply(
                False,
                failure_body(
                    attempted,
                    "no values were given, so there is nothing to set.",
                    error="ValueError",
                    workflow_id=self.loaded,
                ),
            )
        if self.running:
            return Reply(
                False,
                failure_body(
                    attempted,
                    "the engine is already executing or loading a workflow, and a value set mid-run cannot be told "
                    "apart from one that arrives in time for the node that reads it or one that arrives too late. "
                    "Wait for the current run to finish, or cancel it with NukeCancelExecutionRequest, then retry.",
                    workflow_id=self.loaded,
                ),
            )
        wf = self.loaded_workflow()
        if wf is None:
            return Reply(
                False,
                failure_body(
                    attempted,
                    "no workflow is loaded, so there is nothing to set values on. Load one with NukeLoadWorkflowRequest.",
                    workflow_id="",
                ),
            )
        if not wf["inputs"]:
            return Reply(
                False,
                failure_body(
                    attempted,
                    f"the loaded workflow '{self.loaded}' declares no input parameters, so none of the inputs sent "
                    "could be applied. An unsaved graph an editor user is working on has no declared shape: save "
                    "it and load it by id.",
                    workflow_id=self.loaded,
                ),
            )
        applied, rejected = self._apply_inputs(inputs, wf)
        return Reply(
            True,
            success_body(
                f"Set {len(applied)} value(s) on '{self.loaded}', rejected {len(rejected)}.",
                workflow_id=self.loaded,
                applied_inputs=applied,
                rejected_inputs=rejected,
            ),
        )

    def _apply_inputs(
        self, inputs: dict[str, Any], wf: dict[str, Any]
    ) -> tuple[list[dict[str, str]], list[dict[str, str]]]:
        declared = {(p["node"], p["parameter"]): p for p in wf["inputs"]}
        applied: list[dict[str, str]] = []
        rejected: list[dict[str, str]] = []
        for node, params in inputs.items():
            if not isinstance(params, dict):
                rejected.append({"node": str(node), "parameter": "*", "reason": "Expected an object of parameters."})
                continue
            for name, raw in params.items():
                spec = declared.get((node, name))
                if spec is None:
                    rejected.append(
                        {"node": node, "parameter": name, "reason": "Not a declared input parameter of this workflow."}
                    )
                    continue
                if not spec["settable"]:
                    rejected.append(
                        {
                            "node": node,
                            "parameter": name,
                            "reason": f"Parameter '{name}' does not allow setting values.",
                        }
                    )
                    continue
                try:
                    value = coerce_input(spec, raw)
                except ValueError as e:
                    rejected.append({"node": node, "parameter": name, "reason": str(e)})
                    continue
                self.values["inputs"].setdefault(node, {})[name] = value
                applied.append({"node": node, "parameter": name})
        return applied, rejected

    # -- projects ------------------------------------------------------------------------------

    def _project(self, project_id: Any) -> dict[str, Any] | None:
        target = "system_defaults" if project_id is None else project_id
        return next((p for p in self.projects if p["id"] == target), None)

    def _listprojects(self, request: dict[str, Any], conn: HostConnection) -> Reply:
        include_builtins = bool(request.get("include_system_builtins"))
        entries = [
            {
                "id": p["id"],
                "name": p["name"],
                "file_path": p["file_path"],
                "current": p["id"] == self.current_project,
                "available": p["available"],
                "unavailable_reason": p["unavailable_reason"],
            }
            for p in self.projects
            if include_builtins or not p["builtin"]
        ]
        return Reply(True, success_body(f"Listed {len(entries)} project(s) for a host client.", projects=entries))

    def _getcurrentproject(self, request: dict[str, Any], conn: HostConnection) -> Reply:
        p = self._project(self.current_project)
        if p is None:
            return Reply(
                False,
                failure_body("to read the engine's current project", "the engine reports none is set."),
            )
        return Reply(
            True,
            success_body(
                f"Current project is '{p['id']}'.",
                project_id=str(p["id"]),
                name=p["name"],
                workspace_dir=p["workspace_dir"],
                validation_status=p["validation_status"],
                problems=list(p["problems"]),
            ),
        )

    def _setcurrentproject(self, request: dict[str, Any], conn: HostConnection) -> Reply:
        project_id = request.get("project_id")
        attempted = f"to set the current project to '{project_id}'"
        if self.running:
            return Reply(
                False,
                failure_body(
                    attempted,
                    "the engine is already executing or loading a workflow. Wait for it to "
                    "finish, or cancel a run with NukeCancelExecutionRequest, then retry.",
                ),
            )
        target = self._project(project_id)
        if target is None or not target["available"]:
            reason = target["unavailable_reason"] if target else f"No project with id '{project_id}' is registered."
            return Reply(False, failure_body(attempted, f"the engine refused. {reason}"))
        before = self._project(self.current_project)
        self.current_project = target["id"]
        workspace_changed = before is None or before["workspace_dir"] != target["workspace_dir"]
        # A switch can reload every library, which drops the event bridge until the host reconnects.
        self.bridge_installed = False
        return Reply(
            True,
            success_body(
                f"Switched the current project to '{target['id']}'.",
                project_id=target["id"],
                workspace_changed=workspace_changed,
            ),
        )

    def _describeproject(self, request: dict[str, Any], conn: HostConnection) -> Reply:
        project_id = request.get("project_id")
        p = self._project(project_id)
        if p is None:
            return Reply(
                False,
                failure_body(
                    f"to describe project '{project_id}'",
                    "no template is cached for that id.",
                    project_id=str(project_id),
                ),
            )
        return Reply(
            True,
            success_body(
                f"Described project '{project_id}' for a host client.",
                description=p["description"],
                workspace_dir=p["workspace_dir"],
                validation_status=p["validation_status"],
                problems=list(p["problems"]),
            ),
        )


def inputs_of(request: dict[str, Any]) -> dict[str, Any]:
    raw = request.get("inputs")
    return raw if isinstance(raw, dict) else {}


def carries_values(inputs: dict[str, Any]) -> bool:
    return any(not isinstance(params, dict) or params for params in inputs.values())


_SEQUENCE_TOKENS = ("#", "%0", "@", "$F")


def coerce_input(spec: dict[str, Any], raw: Any) -> dict[str, Any]:
    """Shape a host-sent value into the descriptor a later read returns, or raise with an engine-style reason."""
    value_type = spec["type"]
    if spec["is_list"]:
        if not isinstance(raw, list):
            raise ValueError(f"Expected a list for '{spec['parameter']}'.")
        items = [coerce_input({**spec, "is_list": False}, item)["value"] for item in raw]
        return descriptor(value_type, items, "list")
    if raw is None or raw == "":
        return descriptor(value_type, None, "NoneType")
    if value_type in ("GTImage", "GTMovie", "GTFile"):
        path = raw.get("path") if isinstance(raw, dict) else raw
        if not isinstance(path, str) or not path:
            raise ValueError(f"Expected a path for '{spec['parameter']}'.")
        path = path.replace("\\", "/")
        if spec["is_sequence"]:
            if not any(token in path for token in _SEQUENCE_TOKENS):
                raise ValueError(f"No frame sequence matches '{path}'.")
            first = raw.get("first") if isinstance(raw, dict) else None
            last = raw.get("last") if isinstance(raw, dict) else None
            return descriptor(value_type, media(_hash_padding(path), first or 1001, last or 1100), "Sequence")
        artifact = {"GTImage": "ImageUrlArtifact", "GTMovie": "VideoUrlArtifact"}.get(value_type, "GenericArtifact")
        return descriptor(value_type, media(path), artifact)
    if value_type == "GTBool":
        if not isinstance(raw, bool):
            raise ValueError(f"Expected true or false for '{spec['parameter']}'.")
        return descriptor(value_type, raw, "bool")
    if value_type == "GTInt":
        if (
            isinstance(raw, bool)
            or not isinstance(raw, (int, float))
            or (isinstance(raw, float) and not raw.is_integer())
        ):
            raise ValueError(f"Expected a whole number for '{spec['parameter']}'.")
        return descriptor(value_type, int(raw), "int")
    if value_type == "GTFloat":
        if isinstance(raw, bool) or not isinstance(raw, (int, float)):
            raise ValueError(f"Expected a number for '{spec['parameter']}'.")
        return descriptor(value_type, float(raw), "float")
    if spec["choices"] and raw not in spec["choices"]:
        raise ValueError(f"'{raw}' is not one of {spec['choices']}.")
    return descriptor("GTText", str(raw), "str")


def _hash_padding(path: str) -> str:
    for width in range(9, 0, -1):
        path = path.replace(f"%0{width}d", "#" * width).replace(f"$F{width}", "#" * width)
    return path.replace("@", "#")


# --------------------------------------------------------------------------------------------
# Presets the panel offers, built from the same fixtures the simulation answers from
# --------------------------------------------------------------------------------------------

DEMO_HOST = "Nuke 16.0v7 shot_040 dan"
OTHER_HOST = "Nuke 16.0v7 shot_112 amy"
CLAIM_TOKEN = "{{claim_holder}}"


def reply_presets(identity: Identity) -> dict[str, list[dict[str, Any]]]:
    wfs = fixture_workflows()
    smoke, cleanup = wfs["nuke_api_smoke"], wfs["plate_cleanup"]
    supported = list(SUPPORTED_PROTOCOL_VERSIONS)
    now = round(time.time(), 3)
    connected = {
        "protocol_version": PROTOCOL_VERSION,
        "supported_protocol_versions": supported,
        "engine_version": identity.engine_version,
        "library_version": identity.library_version,
        "event_topic": identity.event_topic,
        "value_types": list(VALUE_TYPES),
        "engine_id": identity.engine_id,
        "session_id": identity.session_id,
        "engine_name": identity.engine_name,
        "host_client_name": CLAIM_TOKEN,
        "host_connected_at": now,
        "displaced_client_name": "",
    }
    smoke_outputs_after_run = {**smoke["output_values"], **copy.deepcopy(smoke["run_outputs"])}
    running = "the engine is already executing or loading a workflow. Wait for it to finish, or cancel a run with NukeCancelExecutionRequest, then retry."
    no_load = "Load one with NukeLoadWorkflowRequest."

    def p(pid: str, label: str, ok: bool, body: dict[str, Any]) -> dict[str, Any]:
        return {"id": pid, "label": label, "ok": ok, "body": body}

    return {
        Verb.CONNECT: [
            p("ok", "Connected", True, success_body("Connected on host API protocol version 1.", **connected)),
            p(
                "ok_displaced",
                "Connected with force, displacing another host",
                True,
                success_body(
                    "Connected on host API protocol version 1.", **{**connected, "displaced_client_name": OTHER_HOST}
                ),
            ),
            p(
                "ok_extra_fields",
                "Connected, with fields this host has never seen",
                True,
                success_body(
                    "Connected on host API protocol version 1.",
                    **connected,
                    execution_id_supported=True,
                    engine_capabilities=["batching", "execution_id"],
                ),
            ),
            p(
                "fail_claim",
                "Refused: another host holds the claim",
                False,
                failure_body(
                    f"to connect {DEMO_HOST}",
                    f"{OTHER_HOST} connected to this engine at 2026-11-04 09:12:44 and is the host it reports. "
                    "Send force=true to become that host instead. The other host is not disconnected, "
                    "keeps its own event subscription, and can still drive this engine.",
                    supported_protocol_versions=supported,
                    host_client_name=OTHER_HOST,
                    host_connected_at=now - 3600,
                    running=False,
                    workflow_id="",
                ),
            ),
            p(
                "fail_claim_running",
                "Refused: another host holds the claim and a run is going",
                False,
                failure_body(
                    f"to connect {DEMO_HOST}",
                    f"{OTHER_HOST} connected to this engine at 2026-11-04 09:12:44 and is the host it reports. "
                    "A workflow (plate_cleanup) is running now. "
                    "Send force=true to become that host instead. The other host is not disconnected, "
                    "keeps its own event subscription, and can still drive this engine.",
                    supported_protocol_versions=supported,
                    host_client_name=OTHER_HOST,
                    host_connected_at=now - 3600,
                    running=True,
                    workflow_id="plate_cleanup",
                ),
            ),
            p(
                "fail_version",
                "Refused: no mutual protocol version",
                False,
                failure_body(
                    "to connect a host speaking protocol version(s) [1]",
                    "this library supports [2]. Update the host plugin, or install a library version that still supports it.",
                    error="ValueError",
                    supported_protocol_versions=[2],
                    host_client_name="",
                    host_connected_at=0.0,
                    running=False,
                    workflow_id="",
                ),
            ),
            p(
                "fail_blank",
                "Refused: blank client_name",
                False,
                failure_body(
                    "to connect a host that sent no client_name",
                    "the host claim is keyed on the name, and two unnamed hosts cannot be told apart. "
                    "Send a client_name that differs per session, such as the script name and user.",
                    error="ValueError",
                    supported_protocol_versions=supported,
                    host_client_name="",
                    host_connected_at=0.0,
                    running=False,
                    workflow_id="",
                ),
            ),
        ],
        Verb.PING: [
            p("ok", "Engine is alive", True, success_body("Engine is alive.")),
            p(
                "fail",
                "Failed (the library never sends this)",
                False,
                failure_body("to answer a ping", "the engine could not handle the request."),
            ),
        ],
        Verb.DISCONNECT: [
            p(
                "ok",
                "Released",
                True,
                success_body(f"Released the host claim held by {DEMO_HOST}.", released=True, host_client_name=""),
            ),
            p(
                "ok_not_held",
                "Nothing released: another host holds it",
                True,
                success_body(
                    f"{DEMO_HOST} held no claim. {OTHER_HOST} holds it and keeps it.",
                    released=False,
                    host_client_name=OTHER_HOST,
                ),
            ),
            p(
                "fail_blank",
                "Refused: blank client_name",
                False,
                failure_body(
                    "to disconnect a host that sent no client_name",
                    "the host claim is keyed on the name. Send the client_name this host connected with.",
                    error="ValueError",
                ),
            ),
        ],
        Verb.LIST_WORKFLOWS: [
            p(
                "ok",
                "Every fixture workflow, runnable or not",
                True,
                success_body(
                    f"Listed {len(wfs)} workflow(s) for a host client.",
                    workflows=[workflow_entry(w) for w in wfs.values()],
                ),
            ),
            p(
                "ok_empty",
                "No workflows registered",
                True,
                success_body("Listed 0 workflow(s) for a host client.", workflows=[]),
            ),
            p(
                "fail_registry",
                "Registry unreadable",
                False,
                failure_body("to list workflows for a host", "the engine could not read the workflow registry."),
            ),
        ],
        Verb.DESCRIBE_WORKFLOW: [
            p(
                "ok_smoke",
                "nuke_api_smoke",
                True,
                success_body(
                    "Described workflow 'nuke_api_smoke' for a host client.",
                    workflow_id="nuke_api_smoke",
                    name=smoke["name"],
                    description=smoke["description"],
                    inputs=smoke["inputs"],
                    outputs=smoke["outputs"],
                ),
            ),
            p(
                "ok_cleanup",
                "plate_cleanup (sequence, hidden, read-only knobs)",
                True,
                success_body(
                    "Described workflow 'plate_cleanup' for a host client.",
                    workflow_id="plate_cleanup",
                    name=cleanup["name"],
                    description=cleanup["description"],
                    inputs=cleanup["inputs"],
                    outputs=cleanup["outputs"],
                ),
            ),
            p(
                "fail_unknown",
                "Unknown workflow id",
                False,
                failure_body(
                    "to describe workflow 'nope'", "no workflow with that name is registered.", workflow_id="nope"
                ),
            ),
        ],
        Verb.LOAD_WORKFLOW: [
            p(
                "ok_smoke",
                "Loaded nuke_api_smoke",
                True,
                success_body(
                    "Loaded workflow 'nuke_api_smoke' for a host client.",
                    workflow_id="nuke_api_smoke",
                    name=smoke["name"],
                    inputs=smoke["inputs"],
                    outputs=smoke["outputs"],
                    input_values=smoke["input_values"],
                    output_values=smoke["output_values"],
                    unavailable=[],
                ),
            ),
            p(
                "ok_cleanup",
                "Loaded plate_cleanup, one output unavailable",
                True,
                success_body(
                    "Loaded workflow 'plate_cleanup' for a host client.",
                    workflow_id="plate_cleanup",
                    name=cleanup["name"],
                    inputs=cleanup["inputs"],
                    outputs=cleanup["outputs"],
                    input_values=cleanup["input_values"],
                    output_values=cleanup["output_values"],
                    unavailable=cleanup["unavailable"],
                ),
            ),
            p(
                "fail_cleared",
                "Failed after the engine cleared its graph",
                False,
                failure_body(
                    "to load workflow 'plate_cleanup'",
                    "the engine could not load it, and the engine's object state was cleared before it tried, so nothing "
                    "is loaded now. A node library this workflow uses is not registered.",
                    workflow_id="plate_cleanup",
                    engine_state_cleared=True,
                ),
            ),
            p(
                "fail_running",
                "Refused: a run is in progress",
                False,
                failure_body(
                    "to load 'nuke_api_smoke'",
                    "the engine is already executing or loading a workflow, and loading discards the graph in use. "
                    "Wait for it to finish, or cancel a run with NukeCancelExecutionRequest, then retry.",
                    workflow_id="nuke_api_smoke",
                    engine_state_cleared=False,
                ),
            ),
            p(
                "fail_unknown",
                "Refused: unknown workflow id",
                False,
                failure_body(
                    "to load workflow 'nope'",
                    "no workflow with that name is registered.",
                    workflow_id="nope",
                    engine_state_cleared=False,
                ),
            ),
        ],
        Verb.EXECUTE_WORKFLOW: [
            p(
                "ok",
                "Started, every input applied",
                True,
                success_body(
                    "Started workflow 'nuke_api_smoke'.",
                    workflow_id="nuke_api_smoke",
                    applied_inputs=[{"node": "Start Flow", "parameter": "topic"}],
                    rejected_inputs=[],
                ),
            ),
            p(
                "ok_rejected",
                "Started, with rejected inputs",
                True,
                success_body(
                    "Started workflow 'nuke_api_smoke'.",
                    workflow_id="nuke_api_smoke",
                    applied_inputs=[{"node": "Start Flow", "parameter": "topic"}],
                    rejected_inputs=[
                        {
                            "node": "Start Flow",
                            "parameter": "seed",
                            "reason": "Not a declared input parameter of this workflow.",
                        },
                        {"node": "Grade1", "parameter": "*", "reason": "Expected an object of parameters."},
                        {
                            "node": "Start Flow",
                            "parameter": "size",
                            "reason": "'2048x2048' is not one of the allowed choices.",
                        },
                    ],
                ),
            ),
            p(
                "fail_running",
                "Refused: a run is in progress",
                False,
                failure_body(
                    "to execute the loaded workflow", running, workflow_id="", applied_inputs=[], rejected_inputs=[]
                ),
            ),
            p(
                "fail_not_loaded",
                "Refused: nothing loaded",
                False,
                failure_body(
                    "to execute the loaded workflow",
                    "no workflow is loaded, so there is nothing to run. Load one with NukeLoadWorkflowRequest.",
                    workflow_id="",
                    applied_inputs=[],
                    rejected_inputs=[],
                ),
            ),
            p(
                "fail_mismatch",
                "Refused: a different workflow is loaded",
                False,
                failure_body(
                    "to execute workflow 'plate_cleanup'",
                    "the engine has 'nuke_api_smoke' loaded, not 'plate_cleanup'. Load it with NukeLoadWorkflowRequest first, then execute.",
                    workflow_id="plate_cleanup",
                    applied_inputs=[],
                    rejected_inputs=[],
                ),
            ),
            p(
                "fail_unresolve",
                "Refused after inputs applied: unresolve refused",
                False,
                failure_body(
                    "to execute workflow 'nuke_api_smoke'",
                    "the engine would not unresolve the flow, so the run would have reused resolved values. Flow 'main' is executing.",
                    workflow_id="nuke_api_smoke",
                    applied_inputs=[{"node": "Start Flow", "parameter": "topic"}],
                    rejected_inputs=[],
                ),
            ),
        ],
        Verb.GET_EXECUTION_STATE: [
            p(
                "ok_idle",
                "Idle, last run succeeded",
                True,
                success_body(
                    "Read the engine's execution state.",
                    running=False,
                    active_nodes=[],
                    involved_nodes=[],
                    workflow_id="nuke_api_smoke",
                    last_outcome=ExecutionState.SUCCEEDED,
                    last_outcome_detail="Workflow finished.",
                ),
            ),
            p(
                "ok_running",
                "Running, mid-node",
                True,
                success_body(
                    "Read the engine's execution state.",
                    running=True,
                    active_nodes=["Agent"],
                    involved_nodes=smoke["nodes"],
                    workflow_id="nuke_api_smoke",
                    last_outcome="",
                    last_outcome_detail="",
                ),
            ),
            p(
                "ok_failed",
                "Idle, last run failed",
                True,
                success_body(
                    "Read the engine's execution state.",
                    running=False,
                    active_nodes=[],
                    involved_nodes=[],
                    workflow_id="nuke_api_smoke",
                    last_outcome=ExecutionState.FAILED,
                    last_outcome_detail=smoke["fail_detail"],
                ),
            ),
            p(
                "fail_not_loaded",
                "Refused: nothing loaded",
                False,
                failure_body(
                    "to read the engine's execution state",
                    f"no workflow is loaded, so there is no flow to report on. {no_load}",
                ),
            ),
        ],
        Verb.GET_PARAMETER_VALUES: [
            p(
                "ok_after_run",
                "Both sections after a successful run",
                True,
                success_body(
                    "Read 2 section(s) of parameter values for 'nuke_api_smoke'.",
                    workflow_id="nuke_api_smoke",
                    requested_sections=["inputs", "outputs"],
                    inputs=smoke["input_values"],
                    outputs=smoke_outputs_after_run,
                    unavailable=[],
                ),
            ),
            p(
                "ok_unavailable",
                "plate_cleanup outputs, one unavailable",
                True,
                success_body(
                    "Read 1 section(s) of parameter values for 'plate_cleanup'.",
                    workflow_id="plate_cleanup",
                    requested_sections=["outputs"],
                    inputs={},
                    outputs={
                        "End Flow": {**cleanup["output_values"]["End Flow"], **cleanup["run_outputs"]["End Flow"]}
                    },
                    unavailable=cleanup["unavailable"],
                ),
            ),
            p(
                "fail_section",
                "Refused: unknown section name",
                False,
                failure_body(
                    "to read declared parameter values",
                    "section(s) ['sideways'] are not recognized. Use one or more of ['inputs', 'outputs'].",
                    error="ValueError",
                ),
            ),
            p(
                "fail_not_loaded",
                "Refused: nothing loaded",
                False,
                failure_body(
                    "to read declared parameter values",
                    f"no workflow is loaded, so there are no parameters to read. {no_load}",
                ),
            ),
        ],
        Verb.SET_PARAMETER_VALUES: [
            p(
                "ok",
                "Every value applied",
                True,
                success_body(
                    "Set 1 value(s) on 'nuke_api_smoke', rejected 0.",
                    workflow_id="nuke_api_smoke",
                    applied_inputs=[{"node": "Start Flow", "parameter": "topic"}],
                    rejected_inputs=[],
                ),
            ),
            p(
                "ok_rejected",
                "One value rejected by the engine",
                True,
                success_body(
                    "Set 0 value(s) on 'plate_cleanup', rejected 1.",
                    workflow_id="plate_cleanup",
                    applied_inputs=[],
                    rejected_inputs=[
                        {
                            "node": "Start Flow",
                            "parameter": "plate",
                            "reason": "No frame sequence matches '/show/plate/frame_####.exr'.",
                        }
                    ],
                ),
            ),
            p(
                "fail_running",
                "Refused: a run is in progress",
                False,
                failure_body(
                    "to set parameter values on the loaded workflow",
                    "the engine is already executing or loading a workflow, and a value set mid-run cannot be told apart "
                    "from one that arrives in time for the node that reads it or one that arrives too late. Wait for the "
                    "current run to finish, or cancel it with NukeCancelExecutionRequest, then retry.",
                    workflow_id="nuke_api_smoke",
                ),
            ),
            p(
                "fail_empty",
                "Refused: nothing to set",
                False,
                failure_body(
                    "to set parameter values on the loaded workflow",
                    "no values were given, so there is nothing to set.",
                    error="ValueError",
                    workflow_id="nuke_api_smoke",
                ),
            ),
        ],
        Verb.CANCEL_EXECUTION: [
            p("ok", "Cancellation requested", True, success_body("Requested cancellation of the running workflow.")),
            p(
                "fail_idle",
                "Refused: nothing running",
                False,
                failure_body("to cancel the running workflow", "the engine refused. No flow is executing."),
            ),
        ],
        Verb.LIST_PROJECTS: [
            p(
                "ok",
                "Fixture projects",
                True,
                success_body(
                    "Listed 3 project(s) for a host client.",
                    projects=[
                        {
                            "id": pr["id"],
                            "name": pr["name"],
                            "file_path": pr["file_path"],
                            "current": pr["id"] == "proj-sq010",
                            "available": pr["available"],
                            "unavailable_reason": pr["unavailable_reason"],
                        }
                        for pr in fixture_projects()
                        if not pr["builtin"]
                    ],
                ),
            ),
            p(
                "fail",
                "Project registry unreadable",
                False,
                failure_body("to list projects for a host", "the engine could not read the project registry."),
            ),
        ],
        Verb.GET_CURRENT_PROJECT: [
            p(
                "ok",
                "SQ010 Comp, GOOD",
                True,
                success_body(
                    "Current project is 'proj-sq010'.",
                    project_id="proj-sq010",
                    name="SQ010 Comp",
                    workspace_dir="/projects/sq010/workspace",
                    validation_status="GOOD",
                    problems=[],
                ),
            ),
            p(
                "ok_flawed",
                "R&D Sandbox, FLAWED",
                True,
                success_body(
                    "Current project is 'proj-rnd'.",
                    project_id="proj-rnd",
                    name="R&D Sandbox",
                    workspace_dir="/projects/rnd/workspace",
                    validation_status="FLAWED",
                    problems=["Unknown key 'render_farm' was ignored."],
                ),
            ),
            p(
                "fail",
                "Refused: no current project",
                False,
                failure_body("to read the engine's current project", "the engine reports none is set."),
            ),
        ],
        Verb.SET_CURRENT_PROJECT: [
            p(
                "ok_changed",
                "Switched, workspace changed",
                True,
                success_body(
                    "Switched the current project to 'proj-rnd'.", project_id="proj-rnd", workspace_changed=True
                ),
            ),
            p(
                "ok_same",
                "Switched, same workspace",
                True,
                success_body(
                    "Switched the current project to 'proj-sq010'.", project_id="proj-sq010", workspace_changed=False
                ),
            ),
            p(
                "fail_running",
                "Refused: a run is in progress",
                False,
                failure_body("to set the current project to 'proj-rnd'", running),
            ),
        ],
        Verb.DESCRIBE_PROJECT: [
            p(
                "ok",
                "R&D Sandbox",
                True,
                success_body(
                    "Described project 'proj-rnd' for a host client.",
                    description="Scratch space for model tests.",
                    workspace_dir="/projects/rnd/workspace",
                    validation_status="FLAWED",
                    problems=["Unknown key 'render_farm' was ignored."],
                ),
            ),
            p(
                "fail",
                "Refused: unknown project id",
                False,
                failure_body("to describe project 'nope'", "no template is cached for that id.", project_id="nope"),
            ),
        ],
    }


def notification_presets() -> list[dict[str, Any]]:
    wfs = fixture_workflows()
    cleanup_out = wfs["plate_cleanup"]["run_outputs"]["End Flow"]

    def n(pid: str, payload_type: str, label: str, payload: dict[str, Any], edge: bool = False) -> dict[str, Any]:
        return {"id": pid, "payload_type": payload_type, "label": label, "payload": payload, "edge": edge}

    NS, PV, ES, EN, HD = (
        Notification.NODE_STATE,
        Notification.PARAMETER_VALUE,
        Notification.EXECUTION_STATE,
        Notification.EXECUTION_NODES,
        Notification.HOST_DISCONNECT,
    )
    return [
        n("ns_running", NS, "Agent running", {"node_name": "Agent", "state": NodeState.RUNNING, "detail": ""}),
        n("ns_resolved", NS, "Agent resolved", {"node_name": "Agent", "state": NodeState.RESOLVED, "detail": ""}),
        n(
            "ns_unresolved",
            NS,
            "Start Flow unresolved",
            {"node_name": "Start Flow", "state": NodeState.UNRESOLVED, "detail": ""},
        ),
        n(
            "ns_failed",
            NS,
            "Agent failed",
            {
                "node_name": "Agent",
                "state": NodeState.FAILED,
                "detail": "Agent: the model provider answered 429 Too Many Requests.",
            },
        ),
        n(
            "ns_unknown_state",
            NS,
            "Unknown state value, extra field",
            {"node_name": "Agent", "state": "queued", "detail": "", "queue_position": 3},
            edge=True,
        ),
        n(
            "pv_text",
            PV,
            "GTText summary",
            {
                "node_name": "End Flow",
                "parameter_name": "summary",
                "value": descriptor("GTText", "the run wrote 1 image", "str"),
            },
        ),
        n(
            "pv_bool",
            PV,
            "GTBool was_successful",
            {"node_name": "End Flow", "parameter_name": "was_successful", "value": descriptor("GTBool", True, "bool")},
        ),
        n(
            "pv_sequence",
            PV,
            "GTImage sequence",
            {"node_name": "End Flow", "parameter_name": "cleaned", "value": cleanup_out["cleaned"]},
        ),
        n(
            "pv_movie",
            PV,
            "GTMovie",
            {"node_name": "End Flow", "parameter_name": "preview", "value": cleanup_out["preview"]},
        ),
        n(
            "pv_image",
            PV,
            "GTImage single file",
            {
                "node_name": "End Flow",
                "parameter_name": "hero",
                "value": descriptor("GTImage", media("/proj/outputs/hero_v003.png"), "ImageUrlArtifact"),
            },
        ),
        n(
            "pv_list",
            PV,
            "GTInt list",
            {"node_name": "End Flow", "parameter_name": "frames_written", "value": cleanup_out["frames_written"]},
        ),
        n(
            "pv_float_whole",
            PV,
            "GTFloat holding a whole number",
            {"node_name": "Start Flow", "parameter_name": "frame_rate", "value": descriptor("GTFloat", 24, "float")},
        ),
        n(
            "pv_unset",
            PV,
            "GTImage unset (null)",
            {"node_name": "End Flow", "parameter_name": "cleaned", "value": descriptor("GTImage", None, "NoneType")},
        ),
        n(
            "pv_unknown_type",
            PV,
            "Unknown value_type",
            {
                "node_name": "End Flow",
                "parameter_name": "temp_track",
                "value": descriptor("GTAudio", media("/proj/outputs/temp_track.wav"), "AudioUrlArtifact"),
            },
            edge=True,
        ),
        n(
            "es_succeeded",
            ES,
            "Run succeeded",
            {"state": ExecutionState.SUCCEEDED, "terminal_node": "End Flow", "detail": "Workflow finished."},
        ),
        n(
            "es_failed",
            ES,
            "Run failed",
            {
                "state": ExecutionState.FAILED,
                "terminal_node": "",
                "detail": "Agent: the model provider answered 429 Too Many Requests.",
            },
        ),
        n(
            "es_cancelled",
            ES,
            "Run cancelled",
            {"state": ExecutionState.CANCELLED, "terminal_node": "", "detail": "Workflow cancelled."},
        ),
        n(
            "es_unknown",
            ES,
            "Unknown execution state",
            {"state": "paused", "terminal_node": "Agent", "detail": "Paused by the editor."},
            edge=True,
        ),
        n("en_top", EN, "Top-level node list", {"involved_nodes": wfs["nuke_api_smoke"]["nodes"]}),
        n("en_subflow", EN, "Subflow node list", {"involved_nodes": ["Loop Start", "Grade Frame", "Loop End"]}),
        n("en_done", EN, "Empty list (top-level done)", {"involved_nodes": []}),
        n(
            "hd_me",
            HD,
            "Claim taken from the current host",
            {
                "client_name": CLAIM_TOKEN,
                "cause": DisconnectCause.CLAIM_TAKEN,
                "reason": f"{OTHER_HOST} connected with force and is the host this engine now reports. "
                "Disconnect, and connect again with force to take it back.",
                "replaced_by": OTHER_HOST,
            },
        ),
        n(
            "hd_other",
            HD,
            "Claim taken from some other host",
            {
                "client_name": "Nuke 15.1v4 sh090 lee",
                "cause": DisconnectCause.CLAIM_TAKEN,
                "reason": f"{CLAIM_TOKEN} connected with force and is the host this engine now reports. "
                "Disconnect, and connect again with force to take it back.",
                "replaced_by": CLAIM_TOKEN,
            },
        ),
        n(
            "hd_unknown_cause",
            HD,
            "Unknown disconnect cause",
            {
                "client_name": CLAIM_TOKEN,
                "cause": "engine_shutdown",
                "reason": "The engine is shutting down.",
                "replaced_by": "",
            },
            edge=True,
        ),
        n(
            "future_event",
            "NukeRenderProgressEvent",
            "Nuke notification this host predates",
            {"node_name": "Write EXR", "frame": 1043},
            edge=True,
        ),
        n(
            "foreign_event",
            "OtherLibraryProgressEvent",
            "Another library's app event",
            {"progress": 0.4, "message": "Downloading weights"},
            edge=True,
        ),
    ]


SCENARIOS: list[dict[str, str]] = [
    {
        "id": "happy_run",
        "label": "Successful run",
        "description": "Node list, each node running then resolved, output values, empty list, succeeded.",
    },
    {
        "id": "failed_run",
        "label": "Run that fails mid-flow",
        "description": "The workflow's fail node reports failed with detail, then the verdict is failed.",
    },
    {
        "id": "cancelled_run",
        "label": "Run cancelled mid-node",
        "description": "A node starts, then the verdict is cancelled with no terminal node.",
    },
    {
        "id": "editor_cancel",
        "label": "Editor cancel (succeeded, then cancelled)",
        "description": "The engine can report succeeded followed by cancelled. The host should let cancelled win.",
    },
    {
        "id": "subflows",
        "label": "Subflow node lists",
        "description": "Top-level list, then a subflow's list with no flow id, then the empty completion list.",
    },
    {
        "id": "takeover",
        "label": "Forced takeover of this host",
        "description": "NukeHostDisconnectEvent naming the current claim holder. The host should close and not auto-reconnect.",
    },
    {
        "id": "chatter",
        "label": "Traffic that is not this host's",
        "description": "Another library's app event, the editor's reply with a foreign request_id, and a non-Nuke payload. The host should drop all of it.",
    },
    {
        "id": "tolerance",
        "label": "Unknown values and fields",
        "description": "Unknown node and execution states, an unknown value type, an unknown cause, extra fields, and a Nuke notification this host predates.",
    },
    {
        "id": "burst",
        "label": "Burst of 500 node states",
        "description": "500 NukeNodeStateEvent frames back to back, for a host's read thread and UI queue.",
    },
    {
        "id": "execute_refused",
        "label": "Next Execute is refused",
        "description": "Arms a one-off EventResultFailure for the next NukeExecuteWorkflowRequest, with the "
        "ExecuteWorkflow failure body (by default 'a run is in progress'), in either backend, so a real engine "
        "never sees that request. Run from Nuke: the host should show the refusal and stay idle. Execute goes "
        "back to its rule afterwards.",
        "kind": "reply",
    },
]
# Scenarios that arm a one-off reply instead of pushing events: scenario id -> the verb whose next request fails.
ARMED_FAILURE_SCENARIOS = {"execute_refused": Verb.EXECUTE_WORKFLOW}


# --------------------------------------------------------------------------------------------
# Griptape Cloud relay: pass a host's traffic to a real engine, with the mock still in the path
# --------------------------------------------------------------------------------------------

API_KEY_NAME = "GT_CLOUD_API_KEY"
DEFAULT_NODES_API = "https://api.nodes.griptape.ai"
RELAY_STATES = ("off", "no_key", "connecting", "connected", "reconnecting", "refused", "error")
# Same choice the engine's own api_client makes: engine-scoped topics are what the relay is known to route.
MIRRORED_TOPIC_PREFIXES = ("sessions/", "engines/")
PENDING_TTL_S = 300.0
_TYPE_FOR_EVENT = {
    "EventResultSuccess": "success_result",
    "EventResultFailure": "failure_result",
    "AppEvent": "app_event",
}


class RelayError(Exception):
    """The relay connection could not be opened."""


class RelayHandshakeError(RelayError):
    def __init__(self, status: int, line: str) -> None:
        super().__init__(line)
        self.status = status


@dataclass
class Credential:
    """The key itself never leaves this object: snapshots and logs carry ``source`` only."""

    key: str
    source: str


def default_relay_url() -> str:
    """Mirrors ``griptape_nodes.api_client.client.get_default_websocket_url``."""
    base = os.environ.get("GRIPTAPE_NODES_API_BASE_URL", DEFAULT_NODES_API).rstrip("/")
    return base.replace("http", "ws", 1) + "/ws/engines/events?version=v2"


def read_dotenv(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return values
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        line = line.removeprefix("export ").strip()
        name, sep, value = line.partition("=")
        if not sep:
            continue
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"":
            value = value[1:-1]
        elif " #" in value:
            value = value.split(" #", 1)[0].rstrip()
        values[name.strip()] = value
    return values


def engine_config_dir() -> Path:
    """Mirrors ``griptape_nodes.utils.engine_dirs.engine_config_dir``."""
    override = os.environ.get("GTN_ENGINE_CONFIG_DIR")
    if override and Path(override).is_absolute():
        return Path(override)
    xdg = os.environ.get("XDG_CONFIG_HOME")
    return (Path(xdg) if xdg else Path.home() / ".config") / "griptape_nodes"


def key_sources(env_file: Path | None = None) -> list[tuple[str, Path]]:
    """Searched in the engine SecretsManager's order (workspace, then global), after any file named explicitly."""
    sources: list[tuple[str, Path]] = []
    if env_file is not None:
        sources.append((str(env_file), env_file))
    config = engine_config_dir()
    try:
        workspace = json.loads((config / "griptape_nodes_config.json").read_text()).get("workspace_directory")
    except (OSError, ValueError, AttributeError):
        workspace = None
    if isinstance(workspace, str) and workspace:
        sources.append((f"{workspace}/.env", Path(workspace).expanduser() / ".env"))
    sources.append((str(config / ".env"), config / ".env"))
    return sources


def resolve_api_key(env_file: Path | None = None) -> Credential | None:
    from_env = os.environ.get(API_KEY_NAME, "").strip()
    if from_env:
        return Credential(from_env, "the environment")
    for label, path in key_sources(env_file):
        value = read_dotenv(path).get(API_KEY_NAME, "").strip()
        if value:
            return Credential(value, label)
    return None


def tls_context() -> ssl.SSLContext:
    """Standalone Pythons on macOS can ship with no CA store, so fall back to the bundles systems keep."""
    context = ssl.create_default_context()
    if context.cert_store_stats().get("x509_ca"):
        return context
    candidates: list[str] = []
    with contextlib.suppress(ImportError):
        import certifi  # type: ignore[import-not-found]

        candidates.append(certifi.where())
    candidates += ["/etc/ssl/cert.pem", "/etc/ssl/certs/ca-certificates.crt", "/etc/pki/tls/certs/ca-bundle.crt"]
    for candidate in candidates:
        if Path(candidate).is_file():
            context.load_verify_locations(candidate)
            break
    return context


def _proxy_for(host: str) -> str | None:
    if urllib.request.proxy_bypass(host):
        return None
    proxies = urllib.request.getproxies()
    return proxies.get("https") or proxies.get("all") or None


async def open_websocket(url: str, headers: dict[str, str], *, timeout: float = 15.0) -> WebSocket:
    """Client half of the handshake, over TLS and through an HTTPS proxy when the system names one."""
    parts = urlsplit(url)
    secure = parts.scheme == "wss"
    host = parts.hostname or ""
    port = parts.port or (443 if secure else 80)
    target = (parts.path or "/") + (f"?{parts.query}" if parts.query else "")
    context = tls_context() if secure else None
    proxy = _proxy_for(host) if secure else None
    if proxy:
        p = urlsplit(proxy if "://" in proxy else f"http://{proxy}")
        reader, writer = await asyncio.wait_for(asyncio.open_connection(p.hostname, p.port or 8080), timeout)
        auth = ""
        if p.username:
            token = base64.b64encode(f"{p.username}:{p.password or ''}".encode()).decode()
            auth = f"Proxy-Authorization: Basic {token}\r\n"
        writer.write(f"CONNECT {host}:{port} HTTP/1.1\r\nHost: {host}:{port}\r\n{auth}\r\n".encode())
        answer = await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), timeout)
        first_line = answer.split(b"\r\n", 1)[0].decode("latin-1")
        if " 200" not in first_line:
            raise RelayError(f"The proxy {p.hostname} refused to tunnel to {host}: {first_line}")
        if context is not None:
            if not hasattr(writer, "start_tls"):
                raise RelayError("Reaching the relay through a proxy needs Python 3.11 or newer.")
            await writer.start_tls(context, server_hostname=host)
    else:
        reader, writer = await asyncio.wait_for(
            asyncio.open_connection(host, port, ssl=context, server_hostname=host if context else None), timeout
        )
    key = base64.b64encode(os.urandom(16)).decode()
    lines = [
        f"GET {target} HTTP/1.1",
        f"Host: {host}" + (f":{parts.port}" if parts.port else ""),
        "Upgrade: websocket",
        "Connection: Upgrade",
        f"Sec-WebSocket-Key: {key}",
        "Sec-WebSocket-Version: 13",
        "User-Agent: nuketape-qa/mock_host_engine",
        *(f"{name}: {value}" for name, value in headers.items()),
    ]
    writer.write(("\r\n".join(lines) + "\r\n\r\n").encode())
    await writer.drain()
    try:
        head = await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), timeout)
    except asyncio.IncompleteReadError as e:
        raise RelayError("The relay closed the connection during the handshake.") from e
    status_line = head.split(b"\r\n", 1)[0].decode("latin-1")
    fields = status_line.split(" ")
    status = int(fields[1]) if len(fields) > 1 and fields[1].isdigit() else 0
    if status != 101:
        writer.close()
        raise RelayHandshakeError(status, status_line)
    if accept_key(key).encode() not in head:
        writer.close()
        raise RelayError("The relay's handshake answer did not match the key sent.")
    return WebSocket(reader, writer, mask=True)


DEFAULT_REGISTRY_URL = "https://cloud.griptape.ai"
REGISTRY_FALLBACK_REFRESH_S = 10.0
REGISTRY_NOT_FOUND = (404, 405, 501)


def default_registry_url() -> str:
    """Mirrors ``griptape_nodes_app.app.engine_registry``: ``GT_CLOUD_BASE_URL``, else production."""
    return (os.environ.get("GT_CLOUD_BASE_URL") or DEFAULT_REGISTRY_URL).rstrip("/")


def engine_os() -> str:
    return {"darwin": "darwin", "win32": "windows"}.get(sys.platform, "linux")


def http_json(method: str, url: str, key: str, body: Any = None, timeout: float = 5.0) -> tuple[int, Any]:
    """Blocking on purpose: run it in a thread. Status 0 means the request never got an answer."""
    data = json.dumps(body).encode() if body is not None else None
    headers = {
        "Authorization": f"Bearer {key}",
        "Accept": "application/json",
        "User-Agent": "nuketape-qa/mock_host_engine",
    }
    if data is not None:
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(url, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=timeout, context=tls_context()) as response:
            status, raw = response.status, response.read()
    except urllib.error.HTTPError as e:
        status, raw = e.code, e.read()
    except Exception as e:
        return 0, str(e) or type(e).__name__
    try:
        return status, json.loads(raw) if raw else None
    except ValueError:
        return status, raw.decode("utf-8", errors="replace")[:300]


def _parse_time(value: Any) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


class EngineRegistry:
    """Keeps the mock in Griptape Cloud's engine list the way the app's ``EngineRegistrar`` keeps an engine there.

    Discovery clients, the Nuke one included, list engines from this registry, not from heartbeats. A record
    lives for a server-set TTL, so it is refreshed at a third of that and deleted when the mock unlists.
    """

    def __init__(self, engine: MockEngine) -> None:
        self.engine = engine
        self.base_url = default_registry_url()
        self.status = "off"
        self.detail = ""
        self.refresh_s = REGISTRY_FALLBACK_REFRESH_S
        self.registered = False
        self.listing: list[dict[str, Any]] = []
        self.listing_detail = ""
        self.puts = 0
        self._sent_put = False
        self._task: asyncio.Task[Any] | None = None
        self._wake: asyncio.Event | None = None
        self._inflight: asyncio.Future[tuple[int, Any]] | None = None

    def snapshot(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "detail": self.detail,
            "base_url": self.base_url,
            "refresh_s": round(self.refresh_s, 1),
            "registered": self.registered,
            "listing": self.listing,
            "listing_detail": self.listing_detail,
            "puts": self.puts,
        }

    def _set(self, status: str, detail: str = "") -> None:
        self.status, self.detail = status, detail
        self.engine.state_changed()

    def start(self) -> None:
        if self._task is None:
            self._task = self.engine.spawn(self._loop())

    async def stop(self) -> None:
        if self._task is not None:
            self._task.cancel()
            self._task = None
        # A PUT already on the wire would land after the DELETE and list the mock again, so let it finish first.
        if self._inflight is not None and not self._inflight.done():
            with contextlib.suppress(Exception):
                await self._inflight
        if self._sent_put:
            await self._delete()
        self.listing = []
        self._set("off")

    async def _call(self, method: str, url: str, key: str, body: Any = None) -> tuple[int, Any]:
        """Shielded, so cancelling the loop leaves the request in ``_inflight`` for ``stop`` to wait on."""
        future = asyncio.ensure_future(asyncio.to_thread(http_json, method, url, key, body))
        self._inflight = future
        return await asyncio.shield(future)

    def refresh_soon(self) -> None:
        if self._wake is not None:
            self._wake.set()

    def record(self) -> dict[str, Any]:
        """The fields ``build_engine_record`` sends, with the mock's identity and, when forwarding, the real engine's state."""
        engine, relay = self.engine, self.engine.relay
        identity, sim, template = engine.identity, engine.sim, relay.heartbeat_template
        forwarding = relay.enabled and bool(template)
        active = bool(template.get("has_active_flow")) if forwarding else sim.running
        return {
            "engine_id": identity.engine_id,
            "engine_name": identity.engine_name,
            "engine_version": template.get("engine_version") or identity.engine_version,
            "engine_os": engine_os(),
            "session_id": identity.session_id,
            "is_initializing": False,
            "is_executing": active,
            "current_workflow": template.get("current_workflow") if forwarding else (sim.loaded or None),
            "has_active_flow": active,
            "clients": [],
            "transports": [
                {"kind": "websocket_api", "status": "RUNNING" if relay.connected else "STOPPED", "url": relay.url},
                {"kind": "websocket_direct", "status": "RUNNING", "bind_host": engine.host, "port": engine.port},
            ],
        }

    async def _loop(self) -> None:
        self._wake = asyncio.Event()
        relay = self.engine.relay
        loop = asyncio.get_running_loop()
        # Give discovery a moment, so the first record already carries a real engine's version.
        deadline = loop.time() + 4.0
        while not relay.heartbeat_template and loop.time() < deadline:
            await asyncio.sleep(0.2)
        backoff = 2.0
        while True:
            delay = await self._put()
            if delay is None:
                delay, backoff = backoff, min(backoff * 2, 60.0)
            else:
                backoff = 2.0
            if self.status == "no_registry":
                delay = 3600.0
            await self._list()
            waiter = asyncio.ensure_future(self._wake.wait())
            await asyncio.wait({waiter}, timeout=delay)
            waiter.cancel()
            self._wake.clear()

    async def _put(self) -> float | None:
        credential = self.engine.relay.credential
        if credential is None:
            self._set("no_key", f"No {API_KEY_NAME} found, so the mock cannot join the engine list.")
            return None
        engine_id = self.engine.identity.engine_id
        if self.status in ("off", "no_key"):
            self._set("registering", f"Registering with {self.base_url}.")
        self._sent_put = True
        status, body = await self._call(
            "PUT", f"{self.base_url}/api/engines/{engine_id}", credential.key, self.record()
        )
        self.puts += 1
        if status in REGISTRY_NOT_FOUND:
            self.registered = False
            self._set("no_registry", f"{self.base_url} has no engine list (HTTP {status}).")
            return None
        if status in (401, 403):
            self.registered = False
            self._set(
                "refused",
                f"Griptape Cloud refused the key from {credential.source} for the engine list (HTTP {status}).",
            )
            return None
        if status == 0:
            self._set("error", f"Could not reach {self.base_url}: {body}")
            return None
        if status >= 400:
            self._set("error", f"The engine list answered HTTP {status}: {str(body)[:200]}")
            return None
        if not isinstance(body, dict) or body.get("engine_id") != engine_id:
            self._set("error", f"HTTP {status} from {self.base_url} without the mock's record, so it is not listed.")
            return None
        if not self.registered:
            self.engine.note(
                f"Registered in Griptape Cloud's engine list as {self.engine.identity.engine_name}. "
                "Rediscover engines in Nuke to see it."
            )
        self.registered = True
        last_seen, expires_at = _parse_time(body.get("last_seen")), _parse_time(body.get("expires_at"))
        lifetime = (expires_at - last_seen).total_seconds() if last_seen and expires_at else 0.0
        self.refresh_s = min(max(lifetime / 3, 1.0), 60.0) if lifetime > 0 else REGISTRY_FALLBACK_REFRESH_S
        self._set("registered", f"In the engine list at {self.base_url}, refreshed every {self.refresh_s:.0f} s.")
        return self.refresh_s

    async def _delete(self) -> None:
        credential = self.engine.relay.credential
        self.registered = self._sent_put = False
        if credential is None:
            return
        url = f"{self.base_url}/api/engines/{self.engine.identity.engine_id}"
        status, _ = await asyncio.to_thread(http_json, "DELETE", url, credential.key)
        if status and status < 400:
            self.engine.note("Removed the mock from Griptape Cloud's engine list.")
        else:
            self.engine.note("Could not remove the mock from the engine list; its record expires on its own shortly.")

    async def _list(self) -> None:
        """Best effort: what a discovery client would see. An unknown shape or status just leaves it empty."""
        credential = self.engine.relay.credential
        if credential is None:
            return
        status, body = await self._call("GET", f"{self.base_url}/api/engines", credential.key)
        entries: Any = body
        if isinstance(body, dict):
            entries = next(
                (body[k] for k in ("engines", "items", "results", "data") if isinstance(body.get(k), list)), []
            )
        if not (200 <= status < 300) or not isinstance(entries, list):
            self.listing, self.listing_detail = [], f"Could not read the engine list (HTTP {status})."
            return
        mine = self.engine.identity.engine_id
        self.listing = [
            {
                "engine_id": str(e.get("engine_id") or e.get("id") or ""),
                "engine_name": str(e.get("engine_name") or e.get("name") or ""),
                "mine": (e.get("engine_id") or e.get("id")) == mine,
            }
            for e in entries
            if isinstance(e, dict)
        ]
        self.listing_detail = ""
        self.engine.state_changed()


@dataclass
class PendingRelay:
    conn_id: int
    request_id: Any
    response_topic: str
    verb: str
    sent_at: float


class CloudRelay:
    """Speaks the engine's relay protocol (``api_client.Client``) upstream and ``websocket_direct`` to hosts."""

    def __init__(self, engine: MockEngine) -> None:
        self.engine = engine
        self.url = default_relay_url()
        self.credential: Credential | None = None
        # Two reasons to hold the connection: forwarding to a real engine, and being listed as one.
        self.enabled = False
        self.listed = False
        self.status = "off"
        self.detail = ""
        self.target_engine_id = ""
        self.event_topic = ""
        # A topic no engine listens on, the way a worker answers itself on engines/<own id>/response.
        self.reply_topic = f"engines/{uuid.uuid4()}/response"
        self.mirrored: set[str] = set()
        self.pending: dict[str, PendingRelay] = {}
        self.heartbeats: set[str] = set()
        self.engines: dict[str, dict[str, Any]] = {}
        self.event_filters: dict[str, str] = {}
        self.discover_wait_s = 3.0
        self.heartbeat_template: dict[str, Any] = {}
        self.heartbeats_answered = 0
        self.ws: WebSocket | None = None
        self._task: asyncio.Task[Any] | None = None

    def configure(self, *, credential: Credential | None, url: str | None = None, engine_id: str = "") -> None:
        self.credential = credential
        if url:
            self.url = url
        if engine_id:
            self.select(engine_id)

    @property
    def active(self) -> bool:
        return self.enabled

    @property
    def wanted(self) -> bool:
        return self.enabled or self.listed

    @property
    def own_topics(self) -> tuple[str, ...]:
        """The topics an orchestrator engine subscribes to (``WorkerManager.get_topics_to_subscribe``)."""
        identity = self.engine.identity
        return (f"engines/{identity.engine_id}/request", f"sessions/{identity.session_id}/request", "request")

    @property
    def connected(self) -> bool:
        return self.ws is not None and not self.ws.closed and self.status == "connected"

    def snapshot(self) -> dict[str, Any]:
        return {
            "enabled": self.enabled,
            "listed": self.listed,
            "listed_name": self.engine.identity.engine_name,
            "listed_engine_id": self.engine.identity.engine_id,
            "heartbeats_answered": self.heartbeats_answered,
            "status": self.status,
            "detail": self.detail,
            "url": self.url,
            "key_source": self.credential.source if self.credential else "",
            "target_engine_id": self.target_engine_id,
            "event_topic": self.event_topic,
            "reply_topic": self.reply_topic,
            "pending": len(self.pending),
            "engines": list(self.engines.values()),
            "event_filters": dict(self.event_filters),
        }

    def _set(self, status: str, detail: str = "") -> None:
        self.status, self.detail = status, detail
        self.engine.state_changed()

    def enable(self, on: bool) -> None:
        """Forward verbs set to Real engine to the selected engine."""
        if on == self.enabled:
            self._connect_if_wanted()
            return
        self.enabled = on
        if not on:
            self.engine.note("Forwarding off. Verbs set to Simulate are answered by the simulation again.")
        self._connect_if_wanted()

    def list_on_cloud(self, on: bool) -> None:
        """Answer heartbeats and take requests as an engine, for hosts that only reach engines through Griptape Cloud."""
        if on == self.listed:
            self._connect_if_wanted()
            return
        self.listed = on
        if self.connected:
            for topic in self.own_topics:
                self._send({"type": "subscribe" if on else "unsubscribe", "topic": topic, "payload": {}}, log=False)
        name = self.engine.identity.engine_name
        self.engine.note(
            f"Listing on Griptape Cloud as {name}. Hosts that discover engines there can pick it."
            if on
            else f"No longer listed on Griptape Cloud as {name}."
        )
        if on and self.credential is not None:
            self.engine.registry.start()
        elif not on:
            self.engine.spawn(self.engine.registry.stop())
        self._connect_if_wanted()

    def _connect_if_wanted(self) -> None:
        if not self.wanted:
            if self._task is not None:
                self._task.cancel()
                self._task = None
            if self.ws is not None:
                self.ws.close(1000, "mock relay switched off")
                self.ws = None
            self._set("off")
            return
        if self.credential is None:
            self.enabled = self.listed = False
            self._set(
                "no_key",
                f"No {API_KEY_NAME} found. Set it in the environment, or pass --env-file with a .env that holds it.",
            )
            return
        if self._task is None:
            self._task = self.engine.spawn(self._run())
        self.engine.state_changed()

    async def stop(self) -> None:
        await self.engine.registry.stop()
        if self.wanted:
            self.enabled = self.listed = False
            self._connect_if_wanted()

    async def _run(self) -> None:
        backoff = 1.0
        assert self.credential is not None
        while self.wanted:
            self._set("connecting" if self.status != "reconnecting" else "reconnecting", self.url)
            try:
                ws = await open_websocket(self.url, {"Authorization": f"Bearer {self.credential.key}"})
            except RelayHandshakeError as e:
                if e.status in (401, 403):
                    self.enabled = self.listed = False
                    self._task = None
                    self.engine.spawn(self.engine.registry.stop())
                    self._set(
                        "refused",
                        f"The relay refused the key from {self.credential.source} (HTTP {e.status}). "
                        "Check it is a Griptape Cloud API key for the account the engine is signed in to.",
                    )
                    self.engine.note(self.detail)
                    return
                self._set("error", f"The relay answered the handshake with {e}.")
            except Exception as e:
                hint = " Set SSL_CERT_FILE to your CA bundle." if isinstance(e, ssl.SSLError) else ""
                self._set("error", f"Could not reach {self.url}: {e or type(e).__name__}.{hint}")
            else:
                backoff = 1.0
                self.ws = ws
                self._set("connected", self.url)
                self.engine.note(f"Relay connected to {self.url} with the key from {self.credential.source}.")
                own = list(self.own_topics) if self.listed else []
                for topic in [self.reply_topic, *sorted(self.mirrored), *own]:
                    self._send({"type": "subscribe", "topic": topic, "payload": {}}, log=False)
                if not self.target_engine_id or self.listed:
                    # A listed mock also borrows the account fields of a real engine's heartbeat for its own.
                    self.engine.spawn(self.discover(self.discover_wait_s))
                while True:
                    text = await ws.recv()
                    if text is None:
                        break
                    self.on_message(text)
                self.ws = None
                if not self.wanted:
                    return
                self._set("reconnecting", "The relay closed the connection.")
                self.engine.note("Relay connection dropped. Reconnecting; requests in flight will get no reply.")
            await asyncio.sleep(backoff)
            backoff = min(backoff * 2, 30.0)

    def _send(self, frame: dict[str, Any], *, log: bool = True, conn_id: int | None = None, note: str = "") -> bool:
        if not self.connected or self.ws is None:
            return False
        self.ws.send_text(json.dumps(frame))
        if log:
            label = f"To Griptape Cloud: {frame.get('payload', {}).get('request_type') or frame.get('type')}"
            self.engine.log_frame("up", "relay", label, frame, conn_id=conn_id, topic=frame.get("topic"), note=note)
        return True

    def publish_frame(self, frame: dict[str, Any]) -> bool:
        """Publish as an engine does: the relay routes the frame by its own ``topic``."""
        return self._send(frame, log=False)

    def mirror(self, topic: str) -> None:
        mine = topic == self.reply_topic or topic in self.own_topics or topic == self.engine.identity.event_topic
        if not topic.startswith(MIRRORED_TOPIC_PREFIXES) or mine or topic in self.mirrored:
            return
        self.mirrored.add(topic)
        self._send({"type": "subscribe", "topic": topic, "payload": {}}, log=False)
        self.engine.note(f"Relay subscribed to {topic} so the host sees what the real engine publishes there.")

    def select(self, engine_id: str) -> None:
        self.target_engine_id = engine_id.strip()
        known = self.engines.get(self.target_engine_id, {})
        session = known.get("session_id") or ""
        topic = f"sessions/{session}/response" if session else f"engines/{self.target_engine_id}/response"
        if self.target_engine_id:
            self.event_topic = topic
            self.mirror(topic)
        self.engine.state_changed()

    def forward(self, conn: HostConnection, envelope: dict[str, Any], response_topic: str) -> None:
        verb = str(envelope.get("request_type") or "")
        if not self.connected:
            self.engine.note(
                f"{verb} not forwarded: the relay is {self.status}. The host gets no reply.", conn_id=conn.id
            )
            return
        if not self.target_engine_id:
            self.engine.note(f"{verb} not forwarded: no engine is selected. Pick one under Backend.", conn_id=conn.id)
            return
        self._sweep()
        relay_id = uuid.uuid4().hex
        self.pending[relay_id] = PendingRelay(conn.id, envelope.get("request_id"), response_topic, verb, time.time())
        payload = copy.deepcopy(envelope)
        payload["event_type"] = "EventRequest"
        payload["request_id"] = relay_id
        payload["response_topic"] = self.reply_topic
        inner = payload.get("request")
        if isinstance(inner, dict) and "request_id" in inner:
            inner["request_id"] = relay_id
        self._send(
            {"type": "EventRequest", "payload": payload, "topic": f"engines/{self.target_engine_id}/request"},
            conn_id=conn.id,
            note="request_id and response_topic are swapped for the relay's and restored on the reply.",
        )
        self.engine.state_changed()

    async def discover(self, wait_s: float = 3.0) -> None:
        if not self.connected:
            return
        heartbeat = uuid.uuid4().hex
        request_id = f"heartbeat-{heartbeat}"
        self.heartbeats.add(request_id)
        self._send(
            {
                "type": "EventRequest",
                "payload": {
                    "event_type": "EventRequest",
                    "request_type": "EngineHeartbeatRequest",
                    "request": {"heartbeat_id": heartbeat, "request_id": request_id},
                    "request_id": request_id,
                    "response_topic": self.reply_topic,
                },
                "topic": "request",
            },
            note="Every engine signed in to this account answers on the broadcast topic.",
        )
        await asyncio.sleep(wait_s)
        self.heartbeats.discard(request_id)
        orchestrators = [e for e in self.engines.values() if not e.get("orchestrator_engine_id")]
        if not self.target_engine_id and len(orchestrators) == 1:
            self.select(orchestrators[0]["engine_id"])
            self.engine.note(f"Relay selected the only engine that answered: {orchestrators[0]['engine_name']}.")
        elif not self.engines:
            self.engine.note("No engine answered the heartbeat. Is one running and signed in to this account?")
        self.engine.state_changed()

    def _record_engine(self, result: dict[str, Any]) -> None:
        engine_id = result.get("engine_id")
        if not isinstance(engine_id, str) or not engine_id or engine_id == self.engine.identity.engine_id:
            return
        if not result.get("orchestrator_engine_id"):
            # A real engine on this account is the closest template for the mock's own heartbeat.
            self.heartbeat_template = copy.deepcopy(result)
            self.engine.registry.refresh_soon()
        self.engines[engine_id] = {
            "engine_id": engine_id,
            "engine_name": result.get("engine_name") or engine_id,
            "engine_version": result.get("engine_version") or "",
            "session_id": result.get("session_id") or "",
            "current_workflow": result.get("current_workflow") or "",
            "has_active_flow": bool(result.get("has_active_flow")),
            "engine_os": result.get("engine_os") or "",
            "orchestrator_engine_id": result.get("orchestrator_engine_id") or "",
        }
        if engine_id == self.target_engine_id:
            self.select(engine_id)

    def _sweep(self) -> None:
        cutoff = time.time() - PENDING_TTL_S
        for relay_id in [r for r, p in self.pending.items() if p.sent_at < cutoff]:
            self.pending.pop(relay_id, None)

    def on_message(self, text: str) -> None:
        try:
            frame = json.loads(text)
        except json.JSONDecodeError:
            self.engine.log_frame("down", "relay", "Unparseable frame from Griptape Cloud", text)
            return
        if not isinstance(frame, dict):
            return
        payload = frame.get("payload")
        if not isinstance(payload, dict):
            payload = {}
        if not frame.get("type") and payload.get("event_type") in _TYPE_FOR_EVENT:
            frame["type"] = _TYPE_FOR_EVENT[payload["event_type"]]
        request_id = payload.get("request_id")
        topic = frame.get("topic")

        is_request = payload.get("event_type") in ("EventRequest", "EventRequestBatch") or frame.get("type") in (
            "EventRequest",
            "EventRequestBatch",
        )
        if is_request:
            if self.listed and topic in self.own_topics and request_id not in self.heartbeats:
                self.engine.on_cloud_request(str(topic), payload)
            return

        if isinstance(request_id, str) and request_id in self.heartbeats:
            result = payload.get("result")
            if isinstance(result, dict):
                self._record_engine(result)
            self.engine.log_frame("down", "relay", "Engine heartbeat", frame)
            self.engine.state_changed()
            return

        if isinstance(request_id, str) and request_id in self.pending:
            self._deliver_reply(frame, payload, self.pending.pop(request_id), request_id)
            return

        if isinstance(topic, str) and topic in self.mirrored:
            payload_type = str(payload.get("payload_type") or "")
            if frame.get("type") == "app_event" and self.event_filters.get(payload_type) == "drop":
                self.engine.log_frame(
                    "down",
                    "relay",
                    f"Dropped real {payload_type}",
                    frame,
                    note="Dropped by the real-notification filter under Backend.",
                )
                return
            kind = {"app_event": "event", "success_result": "success", "failure_result": "failure"}.get(
                str(frame.get("type")), "raw"
            )
            label = payload_type or str(payload.get("result_type") or frame.get("type") or "frame")
            self._pass_through(topic, frame, kind, label)
            return
        self.engine.log_frame(
            "down",
            "relay",
            f"Relay frame on {topic}",
            frame,
            note="Not on a topic any host asked for, so not delivered.",
        )

    def _pass_through(self, topic: str, frame: dict[str, Any], kind: str, label: str) -> None:
        """Local hosts listen on the real topic; cloud hosts were told the mock's, so they get a copy there."""
        engine = self.engine
        local = any(not c.cloud and topic in c.subscriptions for c in engine.connections.values())
        # In Simulation the real engine's traffic is not the hosts' business, so it is neither passed on nor logged.
        forwarding = self.enabled
        cloud_hosts = any(c.cloud for c in engine.connections.values())
        to_cloud = forwarding and self.listed and topic == self.event_topic and cloud_hosts
        if to_cloud:
            mine = engine.identity.event_topic
            engine.publish(mine, {**frame, "topic": mine}, kind=kind, label=label, note="From the real engine.")
        if local or (forwarding and not to_cloud):
            engine.publish(topic, frame, kind=kind, label=label, note="From the real engine.")

    def _deliver_reply(
        self, frame: dict[str, Any], payload: dict[str, Any], pending: PendingRelay, relay_id: str
    ) -> None:
        payload["request_id"] = pending.request_id
        payload["response_topic"] = pending.response_topic
        echoed = payload.get("request")
        if isinstance(echoed, dict) and echoed.get("request_id") == relay_id:
            echoed["request_id"] = pending.request_id
        frame["topic"] = pending.response_topic
        result = payload.get("result") if isinstance(payload.get("result"), dict) else {}
        result_type = str(payload.get("result_type") or "")
        if result_type == "NukeConnectResultSuccess" and isinstance(result, dict):
            topic = result.get("event_topic")
            if isinstance(topic, str) and topic:
                self.event_topic = topic
                self.mirror(topic)
            if isinstance(result.get("host_client_name"), str):
                conn = self.engine.connections.get(pending.conn_id)
                if conn is not None:
                    conn.client_name = result["host_client_name"]
        conn = self.engine.connections.get(pending.conn_id)
        if conn is None:
            self.engine.note(f"The real engine answered {pending.verb}, but host #{pending.conn_id} is gone.")
            return
        if conn.cloud:
            # This host found the mock as an engine, so every identity it is handed must stay the mock's.
            identity = self.engine.identity
            payload["engine_id"], payload["session_id"] = identity.engine_id, identity.session_id
            if result_type == "NukeConnectResultSuccess" and isinstance(result, dict):
                result.update(
                    event_topic=identity.event_topic, engine_id=identity.engine_id, session_id=identity.session_id
                )
        ok = frame.get("type") != "failure_result"
        self.engine.publish(
            pending.response_topic,
            frame,
            kind="success" if ok else "failure",
            label=result_type or pending.verb,
            origin=conn.id,
            note=f"Answered by the real engine in {round((time.time() - pending.sent_at) * 1000)} ms.",
        )
        self.engine.reply_sent(pending.verb, ok)
        self.engine.state_changed()


# --------------------------------------------------------------------------------------------
# Engine: routing, rules, holds, panel fan-out
# --------------------------------------------------------------------------------------------


class MockEngine:
    def __init__(
        self, *, host: str = DEFAULT_HOST, port: int = DEFAULT_ENGINE_PORT, panel_port: int = DEFAULT_PANEL_PORT
    ) -> None:
        self.host = host
        self.port = port
        self.panel_port = panel_port
        session = uuid.uuid4().hex
        self.identity = Identity(
            engine_id=str(uuid.uuid4()),
            session_id=session,
            engine_name=f"Nuke host API mock - {socket.gethostname()}",
            engine_version="0.0.0-mock",
            library_version=library_version(),
        )
        self.connections: dict[int, HostConnection] = {}
        self.rules: dict[str, VerbRule] = {verb: VerbRule() for verb in VERBS}
        self.held: dict[str, HeldRequest] = {}
        self.sim = Simulation(self)
        self.log: deque[dict[str, Any]] = deque(maxlen=3000)
        self.panels: set[WebSocket] = set()
        self._next_conn = 1
        self._seq = 0
        self._tasks: set[asyncio.Task[Any]] = set()
        self._state_dirty = False
        self.engine_server: asyncio.Server | None = None
        self.panel_server: asyncio.Server | None = None
        self.relay = CloudRelay(self)
        self.registry = EngineRegistry(self)
        self.freeze = Freeze()
        self._recover_handle: asyncio.TimerHandle | None = None
        self._unlisting: asyncio.Task[Any] | None = None
        # Verbs whose next request gets a failure once, armed from Scenarios; the rule applies again after.
        self.armed_failures: dict[str, str] = {}

    # -- lifecycle -----------------------------------------------------------------------------

    async def start(self) -> None:
        self.engine_server = await asyncio.start_server(self._accept_host, self.host, self.port)
        if self.panel_port >= 0:
            self.panel_server = await asyncio.start_server(self._accept_panel, self.host, self.panel_port)
        self.port = self.engine_server.sockets[0].getsockname()[1]
        if self.panel_server is not None:
            self.panel_port = self.panel_server.sockets[0].getsockname()[1]

    async def stop(self) -> None:
        if self._recover_handle is not None:
            self._recover_handle.cancel()
        await self.relay.stop()
        for conn in list(self.connections.values()):
            if conn.ws is not None:
                conn.ws.close(1001, "mock engine stopping")
        for server in (self.engine_server, self.panel_server):
            if server is not None:
                server.close()
                with contextlib.suppress(Exception):
                    await asyncio.wait_for(server.wait_closed(), 1)
        for task in list(self._tasks):
            task.cancel()

    def spawn(self, coro: Any) -> asyncio.Task[Any]:
        task = asyncio.ensure_future(coro)
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)
        return task

    @property
    def relaying(self) -> bool:
        return self.relay.active

    @property
    def event_topic(self) -> str:
        """The real engine's topic while relaying, so pushed events land where the host is listening."""
        if self.relaying and self.relay.event_topic:
            return self.relay.event_topic
        return self.identity.event_topic

    @property
    def engine_url(self) -> str:
        return f"ws://{self.host}:{self.port}/"

    @property
    def panel_url(self) -> str:
        return f"http://{self.host}:{self.panel_port}/"

    # -- host side -----------------------------------------------------------------------------

    async def _accept_host(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        request = await read_http_request(reader)
        if request is None:
            writer.close()
            return
        if request.path not in ENGINE_PATHS:
            self.note(f"Refused a handshake on {request.path}: the transport only accepts {list(ENGINE_PATHS)}.")
            await respond(writer, "404 Not Found", b"Not Found", "text/plain; charset=utf-8")
            return
        if not request.wants_websocket:
            await respond(writer, "426 Upgrade Required", b"This port speaks WebSocket.", "text/plain; charset=utf-8")
            return
        ws = await upgrade(request, reader, writer)
        peer = writer.get_extra_info("peername")
        conn = HostConnection(
            id=self._next_conn,
            peer=f"{peer[0]}:{peer[1]}" if peer else "?",
            path=request.target,
            ws=ws,
            connected_at=time.time(),
        )
        self._next_conn += 1
        self.connections[conn.id] = conn
        self.note(f"Host #{conn.id} connected from {conn.peer} on {request.target}.", conn_id=conn.id)
        self.state_changed()
        try:
            while True:
                text = await ws.recv()
                if text is None:
                    break
                await self.handle_host_text(conn, text)
        finally:
            ws.close()
            self.connections.pop(conn.id, None)
            for hold_id in [h for h, held in self.held.items() if held.conn_id == conn.id]:
                self.held.pop(hold_id, None)
            self.note(f"Host #{conn.id} disconnected.", conn_id=conn.id)
            self.state_changed()

    async def handle_host_text(self, conn: HostConnection, text: str) -> None:
        conn.frames_in += 1
        try:
            frame = json.loads(text)
        except json.JSONDecodeError:
            self.log_frame(
                "in", "raw", "Unparseable frame", text, conn_id=conn.id, note="Not JSON. The real engine drops it."
            )
            return
        if not isinstance(frame, dict):
            self.log_frame("in", "raw", "Frame is not an object", frame, conn_id=conn.id)
            return
        frame_type = frame.get("type")
        if frame_type in ("subscribe", "unsubscribe"):
            topic = str(frame.get("topic") or "")
            if frame_type == "subscribe":
                conn.subscriptions.add(topic)
                if self.relaying:
                    self.relay.mirror(topic)
            else:
                conn.subscriptions.discard(topic)
            self.log_frame("in", "control", f"{frame_type} {topic}", frame, conn_id=conn.id)
            self.state_changed()
            return
        if frame_type == "ping" and conn.ws is not None:
            conn.ws.send_text(json.dumps({"type": "pong", "id": frame.get("id")}))
            conn.frames_out += 1
            self.log_frame(
                "in", "control", "ping", frame, conn_id=conn.id, note="Answered with pong on this connection."
            )
            return
        payload = frame.get("payload")
        if not isinstance(payload, dict):
            self.log_frame("in", "raw", "Frame with no payload", frame, conn_id=conn.id)
            return
        event_type = payload.get("event_type")
        if event_type == "EventRequestBatch":
            inner = [r for r in payload.get("requests") or [] if isinstance(r, dict)]
            self.log_frame("in", "control", f"EventRequestBatch of {len(inner)}", frame, conn_id=conn.id)
            for envelope in inner:
                self.spawn(self.handle_request(conn, envelope, batched=True))
            return
        if event_type == "EventRequest" or "request_type" in payload:
            self.spawn(self.handle_request(conn, payload))
            return
        self.log_frame("in", "raw", f"Unhandled event_type {event_type!r}", frame, conn_id=conn.id)

    async def handle_request(
        self, conn: HostConnection, envelope: dict[str, Any], *, batched: bool = False, waited_s: float | None = None
    ) -> None:
        verb = str(envelope.get("request_type") or "")
        request_id = envelope.get("request_id")
        if self.freeze.active:
            self._withhold_request(conn, envelope, batched)
            return
        default_topic = self.identity.event_topic if conn.cloud else self.event_topic
        response_topic = str(envelope.get("response_topic") or default_topic)
        raw_request = envelope.get("request")
        sent: dict[str, Any] = raw_request if isinstance(raw_request, dict) else {}
        notes = ["In a batch."] if batched else []
        if waited_s is not None:
            notes.append(f"Arrived {round(waited_s, 1)} s ago while the engine was unresponsive; handled on recovery.")
        if not envelope.get("response_topic"):
            notes.append(
                "No response_topic, so the reply goes to the engine's default topic, which is the event topic."
            )
        if verb not in REQUEST_FIELDS and self.relaying:
            notes.append("Not a Nuke verb, so no rule applies and it goes straight to the real engine.")
        elif verb not in REQUEST_FIELDS:
            notes.append("The mock implements only the Nuke host API, so it answers this as an unknown request type.")
        elif not self.sim.verbs_registered:
            notes.append("Library verbs are switched off, as after a reload into a project that drops this library.")
        self.log_frame("in", "request", verb or "(no request_type)", envelope, conn_id=conn.id, note=" ".join(notes))

        if verb not in REQUEST_FIELDS and self.relaying:
            self.relay.forward(conn, envelope, response_topic)
            return
        if verb not in REQUEST_FIELDS or not self.sim.verbs_registered:
            self.send_result(conn, verb, sent, request_id, response_topic, self._unregistered(verb, request_id))
            return
        missing = missing_required(verb, sent)
        if missing and not self.relaying:
            body = failure_body(
                f"to read a '{verb}' request",
                f"it is missing required field(s) {missing}.",
                error="TypeError",
            )
            self.send_result(conn, verb, sent, request_id, response_topic, Reply(False, body, "GenericResultFailure"))
            return

        request = echo_request(verb, sent, request_id)
        if verb in self.armed_failures:
            scenario = self.armed_failures.pop(verb)
            reply = await self.reply_for(verb, request, conn, "failure")
            self.note(
                f"Answered {verb} ({request_id}) with the failure armed by '{scenario}'. "
                "Its rule applies again from the next request.",
                conn_id=conn.id,
            )
            self.send_result(conn, verb, request, request_id, response_topic, reply)
            self.state_changed()
            return
        rule = self.rules[verb]
        if rule.mode == "drop":
            self.note(f"Dropped {verb} ({request_id}) by rule. The host should time out.", conn_id=conn.id)
            return
        if rule.mode == "hold":
            held = HeldRequest(
                hold_id=uuid.uuid4().hex[:8],
                conn_id=conn.id,
                verb=verb,
                request_id=request_id,
                response_topic=response_topic,
                request=request,
                received_at=time.time(),
                envelope=copy.deepcopy(envelope),
            )
            self.held[held.hold_id] = held
            self.note(f"Holding {verb} ({request_id}) for a manual reply.", conn_id=conn.id)
            self.state_changed()
            return
        if rule.delay_ms > 0:
            await asyncio.sleep(rule.delay_ms / 1000)
        if rule.mode == "auto" and self.relaying:
            self.relay.forward(conn, envelope, response_topic)
            return
        reply = await self.reply_for(verb, request, conn, rule.mode)
        self.send_result(conn, verb, request, request_id, response_topic, reply)

    async def reply_for(self, verb: str, request: dict[str, Any], conn: HostConnection, mode: str) -> Reply:
        if mode in ("success", "failure"):
            ok = mode == "success"
            rule = self.rules[verb]
            body = (rule.success if ok else rule.failure) or self.default_preset(verb, ok)
            return Reply(ok, self.fill_tokens(copy.deepcopy(body)))
        return await self.sim.answer(verb, request, conn)

    def default_preset(self, verb: str, ok: bool) -> dict[str, Any]:
        preset = next(p for p in reply_presets(self.identity)[verb] if p["ok"] == ok)
        return preset["body"]

    def fill_tokens(self, value: Any) -> Any:
        holder = self.sim.claim.client_name if self.sim.claim else DEMO_HOST
        if isinstance(value, str):
            return value.replace(CLAIM_TOKEN, holder)
        if isinstance(value, list):
            return [self.fill_tokens(v) for v in value]
        if isinstance(value, dict):
            return {k: self.fill_tokens(v) for k, v in value.items()}
        return value

    def _unregistered(self, verb: str, request_id: Any) -> Reply:
        """The real envelope for this case is the engine's own and not pinned by this library; this is a close stand-in."""
        message = f"No manager found to handle request of type '{verb}'."
        body = {
            "result_details": {"result_details": [{"level": 40, "message": message}]},
            "altered_workflow_state": False,
            "exception": {"type": "builtins.TypeError", "message": message, "traceback": None},
        }
        return Reply(False, body, "GenericResultFailure")

    def send_result(
        self,
        conn: HostConnection,
        verb: str,
        request: dict[str, Any],
        request_id: Any,
        response_topic: str,
        reply: Reply,
        *,
        bypass_freeze: bool = False,
    ) -> None:
        result_type = reply.result_type or result_type_for(verb, reply.ok)
        frame = {
            "type": "success_result" if reply.ok else "failure_result",
            "topic": response_topic,
            "payload": {
                "event_type": "EventResultSuccess" if reply.ok else "EventResultFailure",
                "request_type": verb,
                "request": request,
                "result_type": result_type,
                "result": reply.body,
                "request_id": request_id,
                "response_topic": response_topic,
                "engine_id": self.identity.engine_id,
                "session_id": self.identity.session_id,
            },
        }
        self.publish(
            response_topic,
            frame,
            kind="success" if reply.ok else "failure",
            label=result_type,
            origin=conn.id,
            bypass_freeze=bypass_freeze,
        )
        if reply.after is not None:
            reply.after()
        self.reply_sent(verb, reply.ok)

    async def release_held(self, hold_id: str, kind: str, body: dict[str, Any] | None) -> None:
        held = self.held.pop(hold_id, None)
        if held is None:
            return
        self.state_changed()
        conn = self.connections.get(held.conn_id)
        if conn is None:
            self.note(f"Host #{held.conn_id} is gone, so the held {held.verb} has nobody to answer.")
            return
        if kind == "drop":
            self.note(f"Dropped held {held.verb} ({held.request_id}).", conn_id=conn.id)
            return
        if kind == "auto" and self.relaying and held.envelope is not None:
            self.relay.forward(conn, held.envelope, held.response_topic)
            return
        if kind == "auto":
            reply = await self.sim.answer(held.verb, held.request, conn)
        else:
            ok = kind == "success"
            reply = Reply(ok, self.fill_tokens(body if body is not None else self.default_preset(held.verb, ok)))
        # A reply written in the panel goes out even while the engine is unresponsive; the mock's own answer waits.
        self.send_result(
            conn,
            held.verb,
            held.request,
            held.request_id,
            held.response_topic,
            reply,
            bypass_freeze=kind in ("success", "failure"),
        )

    # -- publishing ----------------------------------------------------------------------------

    def publish(
        self,
        topic: str,
        frame: dict[str, Any] | str,
        *,
        kind: str,
        label: str,
        origin: int | None = None,
        note: str = "",
        bypass_freeze: bool = False,
    ) -> list[int]:
        if self.freeze.active and not bypass_freeze:
            self._withhold_frame(HeldFrame(topic, frame, kind, label, origin, note, time.time()))
            return []
        text = frame if isinstance(frame, str) else json.dumps(frame)
        local = [c for c in self.connections.values() if not c.cloud and topic in c.subscriptions]
        cloud = [c for c in self.connections.values() if c.cloud and topic in c.subscriptions]
        for conn in local:
            if conn.ws is not None:
                conn.ws.send_text(text)
            conn.frames_out += 1
        sent_cloud = False
        if self.relay.listed and (cloud or topic == self.identity.event_topic):
            sent_cloud = self._publish_on_cloud(topic, frame)
            if sent_cloud:
                for conn in cloud:
                    conn.frames_out += 1
            elif cloud:
                note = (note + " " if note else "") + "Could not reach Griptape Cloud, so cloud hosts missed this."
        delivered = [c.id for c in local] + ([c.id for c in cloud] if sent_cloud else [])
        if not delivered:
            note = (note + " " if note else "") + f"No connection is subscribed to {topic}, so no host received this."
        self.log_frame("out", kind, label, frame, conn_id=origin, topic=topic, delivered=delivered, note=note)
        return delivered

    def _publish_on_cloud(self, topic: str, frame: dict[str, Any] | str) -> bool:
        if isinstance(frame, str):
            try:
                parsed = json.loads(frame)
            except json.JSONDecodeError:
                parsed = None
            if not isinstance(parsed, dict):
                self.note("Not sent over Griptape Cloud: the relay routes by topic, so a frame must be a JSON object.")
                return False
            frame = parsed
        return self.relay.publish_frame({**frame, "topic": topic})

    # -- cloud hosts ---------------------------------------------------------------------------

    def cloud_host_for(self, response_topic: str) -> HostConnection:
        """A cloud host is known only by the topic it asks replies on, so that topic is its identity here."""
        for conn in self.connections.values():
            if conn.cloud and conn.path == response_topic:
                return conn
        conn = HostConnection(
            id=self._next_conn,
            peer="Griptape Cloud",
            path=response_topic,
            ws=None,
            connected_at=time.time(),
            subscriptions={response_topic, self.identity.event_topic},
            cloud=True,
        )
        self._next_conn += 1
        self.connections[conn.id] = conn
        self.note(f"Cloud host #{conn.id} sent its first request, replies on {response_topic}.", conn_id=conn.id)
        self.state_changed()
        return conn

    def on_cloud_request(self, topic: str, payload: dict[str, Any]) -> None:
        if topic == "request":
            # The broadcast topic carries the editor's and every tool's traffic; a listed engine answers discovery.
            if payload.get("request_type") == "EngineHeartbeatRequest":
                self.answer_heartbeat(payload)
            return
        if payload.get("event_type") == "EventRequestBatch":
            inner = [r for r in payload.get("requests") or [] if isinstance(r, dict)]
            for envelope in inner:
                conn = self.cloud_host_for(str(envelope.get("response_topic") or self.identity.event_topic))
                conn.frames_in += 1
                self.spawn(self.handle_request(conn, envelope, batched=True))
            return
        if payload.get("request_type") == "EngineHeartbeatRequest":
            self.answer_heartbeat(payload)
            return
        conn = self.cloud_host_for(str(payload.get("response_topic") or self.identity.event_topic))
        conn.frames_in += 1
        self.spawn(self.handle_request(conn, payload))

    def answer_heartbeat(self, payload: dict[str, Any]) -> None:
        """Shaped like ``EngineHeartbeatResultSuccess``; account fields come from a real engine's heartbeat when seen."""
        request = payload.get("request") if isinstance(payload.get("request"), dict) else {}
        assert isinstance(request, dict)
        response_topic = str(payload.get("response_topic") or "")
        if not response_topic:
            return
        if self.freeze.active and self.freeze.mode != "keep_heartbeats":
            self.freeze.unanswered_heartbeats += 1
            self.state_changed()
            return
        template = self.relay.heartbeat_template
        forwarding = self.relaying and bool(template)
        result = {
            "instance_type": None,
            "instance_region": None,
            "instance_provider": None,
            "deployment_type": None,
            "user": None,
            "user_organization": None,
            **{k: copy.deepcopy(v) for k, v in template.items() if k not in ("result_details", "exception")},
            "heartbeat_id": request.get("heartbeat_id", ""),
            "engine_version": template.get("engine_version") or self.identity.engine_version,
            "engine_id": self.identity.engine_id,
            "session_id": self.identity.session_id,
            "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime()),
            "current_workflow": template.get("current_workflow") if forwarding else (self.sim.loaded or None),
            "workflow_file_path": template.get("workflow_file_path") if forwarding else None,
            "has_active_flow": bool(template.get("has_active_flow")) if forwarding else self.sim.running,
            "engine_name": self.identity.engine_name,
            "is_initializing": False,
            "orchestrator_engine_id": None,
            "engine_os": engine_os(),
            "clients": [],
            "result_details": {"result_details": [{"level": 10, "message": "Engine heartbeat successful"}]},
            "altered_workflow_state": False,
        }
        frame = {
            "type": "success_result",
            "topic": response_topic,
            "payload": {
                "event_type": "EventResultSuccess",
                "request_type": "EngineHeartbeatRequest",
                "request": request,
                "result_type": "EngineHeartbeatResultSuccess",
                "result": result,
                "request_id": payload.get("request_id"),
                "response_topic": response_topic,
                "engine_id": self.identity.engine_id,
                "session_id": self.identity.session_id,
            },
        }
        if self.relay.publish_frame(frame):
            self.relay.heartbeats_answered += 1
            if self.relay.heartbeats_answered <= 3 or self.relay.heartbeats_answered % 50 == 0:
                self.log_frame(
                    "up",
                    "relay",
                    f"Heartbeat answered as {self.identity.engine_name}",
                    frame,
                    topic=response_topic,
                    note="Anything discovering engines on this account now lists the mock, the Griptape Nodes editor "
                    f"included. {self.relay.heartbeats_answered} answered so far; only some are logged.",
                )
            self.state_changed()

    def notify(
        self,
        payload_type: str,
        payload: dict[str, Any],
        *,
        through_bridge: bool,
        topic: str | None = None,
        bypass_freeze: bool = False,
    ) -> list[int]:
        if through_bridge and not self.sim.bridge_installed:
            self.log_frame(
                "note",
                "event",
                payload_type,
                payload,
                note="Not published: the event bridge installs on NukeConnectRequest and a project switch tears it "
                "down. The real engine would publish nothing here either.",
            )
            return []
        targets = [topic] if topic else self.live_event_topics()
        delivered: list[int] = []
        for target in targets:
            frame = app_event_frame(target, payload_type, payload)
            delivered += self.publish(target, frame, kind="event", label=payload_type, bypass_freeze=bypass_freeze)
        return delivered

    def send_raw(self, text: str, *, conn_id: int | None, topic: str | None, binary: bool = False) -> None:
        if conn_id is not None:
            conn = self.connections.get(conn_id)
            if conn is None:
                return
            if conn.ws is None:
                self.publish(
                    conn.path, text, kind="raw", label="Raw frame to a cloud host", origin=conn.id, bypass_freeze=True
                )
                return
            if binary:
                conn.ws.send_binary(text.encode())
            else:
                conn.ws.send_text(text)
            conn.frames_out += 1
            self.log_frame(
                "out", "raw", "Raw frame" + (" (binary)" if binary else ""), text, conn_id=conn_id, delivered=[conn_id]
            )
            return
        for target in [topic] if topic else self.live_event_topics():
            self.publish(target, text, kind="raw", label="Raw frame", bypass_freeze=True)

    # -- unresponsive engine -------------------------------------------------------------------

    def reply_sent(self, verb: str, ok: bool) -> None:
        """An armed freeze waits for a run to start, so the host has seen the run begin before the silence."""
        if not (self.freeze.armed and ok and verb == Verb.EXECUTE_WORKFLOW):
            return
        self.freeze.armed = False
        delay = max(self.freeze.arm_delay_ms, 0) / 1000
        self.note(f"Execute started; the engine goes unresponsive in {self.freeze.arm_delay_ms} ms.")
        with contextlib.suppress(RuntimeError):
            asyncio.get_running_loop().call_later(delay, self.go_unresponsive, "armed on Execute")
        self.state_changed()

    def go_unresponsive(self, reason: str = "from the panel") -> None:
        freeze = self.freeze
        if freeze.active:
            return
        freeze.active, freeze.since, freeze.reason = True, time.time(), reason
        freeze.dropped_frames = freeze.dropped_requests = freeze.unanswered_heartbeats = 0
        freeze.frames.clear()
        freeze.requests.clear()
        how = {
            "silent": "answers nothing, heartbeats included",
            "keep_heartbeats": "answers heartbeats only, so it still looks alive",
            "vanish": "answers nothing and leaves Griptape Cloud's engine list",
        }[freeze.mode]
        keep = "held for recovery" if freeze.backlog == "hold" else "dropped"
        self.note(
            f"Engine unresponsive ({reason}): it {how}. What it would send is {keep}. NukePingRequest goes unanswered; transport pings still answer."
        )
        if freeze.mode == "vanish" and self.relay.listed:
            self._unlisting = self.spawn(self.registry.stop())
        if freeze.recover_after_s > 0:
            with contextlib.suppress(RuntimeError):
                self._recover_handle = asyncio.get_running_loop().call_later(freeze.recover_after_s, self.recover)
        self.state_changed()

    def recover(self) -> None:
        freeze = self.freeze
        if self._recover_handle is not None:
            self._recover_handle.cancel()
            self._recover_handle = None
        if not freeze.active:
            return
        freeze.active = False
        held_frames, held_requests = list(freeze.frames), list(freeze.requests)
        freeze.frames.clear()
        freeze.requests.clear()
        took = round(time.time() - freeze.since, 1)
        self.note(
            f"Engine responsive again after {took} s. Releasing {len(held_frames)} held frame(s) and "
            f"{len(held_requests)} held request(s); dropped {freeze.dropped_frames} frame(s) and "
            f"{freeze.dropped_requests} request(s); {freeze.unanswered_heartbeats} heartbeat(s) went unanswered."
        )
        if freeze.mode == "vanish" and self.relay.listed:
            self.spawn(self._relist())
        # A stalled engine flushes what it had already queued, then works through what arrived meanwhile.
        now = time.time()
        for held in held_frames:
            waited = round(now - held.at, 1)
            note = (held.note + " " if held.note else "") + f"Held {waited} s while the engine was unresponsive."
            self.publish(held.topic, held.frame, kind=held.kind, label=held.label, origin=held.origin, note=note)
        for conn_id, envelope, batched, at in held_requests:
            conn = self.connections.get(conn_id)
            if conn is not None:
                self.spawn(self.handle_request(conn, envelope, batched=batched, waited_s=now - at))
        self.state_changed()

    async def _relist(self) -> None:
        """Back in the engine list, once the DELETE from vanishing has landed so it cannot remove the new record."""
        if self._unlisting is not None:
            with contextlib.suppress(Exception):
                await self._unlisting
            self._unlisting = None
        if self.relay.listed and not self.freeze.active:
            self.registry.start()

    def _withhold_frame(self, held: HeldFrame) -> None:
        freeze = self.freeze
        if freeze.backlog == "hold":
            freeze.frames.append(held)
            note = "Held: the engine is unresponsive."
        else:
            freeze.dropped_frames += 1
            note = "Dropped: the engine is unresponsive."
        self.log_frame("note", held.kind, held.label, held.frame, conn_id=held.origin, topic=held.topic, note=note)
        self.state_changed()

    def _withhold_request(self, conn: HostConnection, envelope: dict[str, Any], batched: bool) -> None:
        freeze = self.freeze
        verb = str(envelope.get("request_type") or "")
        if freeze.backlog == "hold":
            freeze.requests.append((conn.id, copy.deepcopy(envelope), batched, time.time()))
            note = "Held unanswered: the engine is unresponsive. It is answered on recovery."
        else:
            freeze.dropped_requests += 1
            note = "Never answered: the engine is unresponsive."
        self.log_frame("in", "request", verb or "(no request_type)", envelope, conn_id=conn.id, note=note)
        self.state_changed()

    def freeze_snapshot(self) -> dict[str, Any]:
        f = self.freeze
        return {
            "mode": f.mode,
            "backlog": f.backlog,
            "arm_delay_ms": f.arm_delay_ms,
            "recover_after_s": f.recover_after_s,
            "armed": f.armed,
            "active": f.active,
            "since": f.since,
            "reason": f.reason,
            "held_frames": len(f.frames),
            "held_requests": len(f.requests),
            "dropped_frames": f.dropped_frames,
            "dropped_requests": f.dropped_requests,
            "unanswered_heartbeats": f.unanswered_heartbeats,
        }

    def event_topics(self) -> list[str]:
        """Every event topic a host can be on: the mock's own, plus the real engine's while forwarding.

        A local host forwarded to the real engine is told the real topic; a cloud host is always told the
        mock's, so in Real engine mode the two kinds of host listen in different places.
        """
        topics = [self.identity.event_topic]
        if self.relaying and self.relay.event_topic and self.relay.event_topic not in topics:
            topics.append(self.relay.event_topic)
        return topics

    def live_event_topics(self) -> list[str]:
        """The event topics some host is on, so a push reaches each host once and logs no stray "to nobody"."""
        live = [t for t in self.event_topics() if any(t in c.subscriptions for c in self.connections.values())]
        return live or [self.event_topic]

    # -- scenarios -----------------------------------------------------------------------------

    async def play(self, scenario: str, step_ms: int) -> None:
        if scenario in ARMED_FAILURE_SCENARIOS:
            verb = ARMED_FAILURE_SCENARIOS[scenario]
            self.armed_failures[verb] = scenario
            self.note(f"Armed: the next {verb} gets EventResultFailure once, instead of its rule.")
            self.state_changed()
            return
        step = max(step_ms, 0) / 1000
        wf = self.sim.default_run_workflow()
        nodes: list[str] = wf["nodes"] or ["Start Flow", "End Flow"]
        holder = self.sim.claim.client_name if self.sim.claim else DEMO_HOST
        emit = self._scenario_emit
        self.note(f"Scenario '{scenario}' started on {wf['id']}.")

        async def run_nodes(fail_at: str | None = None, cancel_at: str | None = None) -> str:
            emit(Notification.EXECUTION_NODES, {"involved_nodes": nodes})
            terminal = ""
            for node in nodes:
                emit(Notification.NODE_STATE, {"node_name": node, "state": NodeState.RUNNING, "detail": ""})
                await asyncio.sleep(step)
                if node == cancel_at:
                    return "cancelled"
                if node == fail_at:
                    emit(
                        Notification.NODE_STATE,
                        {"node_name": node, "state": NodeState.FAILED, "detail": wf["fail_detail"]},
                    )
                    return "failed"
                for name, value in wf["run_outputs"].get(node, {}).items():
                    emit(Notification.PARAMETER_VALUE, {"node_name": node, "parameter_name": name, "value": value})
                emit(Notification.NODE_STATE, {"node_name": node, "state": NodeState.RESOLVED, "detail": ""})
                terminal = node
            emit(Notification.EXECUTION_NODES, {"involved_nodes": []})
            return terminal

        if scenario == "happy_run":
            terminal = await run_nodes()
            emit(
                Notification.EXECUTION_STATE,
                {"state": ExecutionState.SUCCEEDED, "terminal_node": terminal, "detail": "Workflow finished."},
            )
        elif scenario == "failed_run":
            await run_nodes(fail_at=wf["fail_node"] or nodes[-1])
            emit(
                Notification.EXECUTION_STATE,
                {"state": ExecutionState.FAILED, "terminal_node": "", "detail": wf["fail_detail"]},
            )
        elif scenario == "cancelled_run":
            await run_nodes(cancel_at=nodes[min(1, len(nodes) - 1)])
            emit(
                Notification.EXECUTION_STATE,
                {"state": ExecutionState.CANCELLED, "terminal_node": "", "detail": "Workflow cancelled."},
            )
        elif scenario == "editor_cancel":
            emit(Notification.EXECUTION_NODES, {"involved_nodes": nodes})
            emit(Notification.NODE_STATE, {"node_name": nodes[0], "state": NodeState.RUNNING, "detail": ""})
            await asyncio.sleep(step)
            emit(
                Notification.EXECUTION_STATE,
                {"state": ExecutionState.SUCCEEDED, "terminal_node": nodes[0], "detail": "Workflow finished."},
            )
            await asyncio.sleep(min(step, 0.15))
            emit(
                Notification.EXECUTION_STATE,
                {"state": ExecutionState.CANCELLED, "terminal_node": "", "detail": "Workflow cancelled."},
            )
        elif scenario == "subflows":
            emit(Notification.EXECUTION_NODES, {"involved_nodes": nodes})
            await asyncio.sleep(step)
            emit(Notification.EXECUTION_NODES, {"involved_nodes": ["Loop Start", "Grade Frame", "Loop End"]})
            for node in ("Loop Start", "Grade Frame", "Loop End"):
                emit(Notification.NODE_STATE, {"node_name": node, "state": NodeState.RESOLVED, "detail": ""})
                await asyncio.sleep(step / 3)
            emit(Notification.EXECUTION_NODES, {"involved_nodes": []})
        elif scenario == "takeover":
            emit(
                Notification.HOST_DISCONNECT,
                {
                    "client_name": holder,
                    "cause": DisconnectCause.CLAIM_TAKEN,
                    "reason": f"{OTHER_HOST} connected with force and is the host this engine now reports. "
                    "Disconnect, and connect again with force to take it back.",
                    "replaced_by": OTHER_HOST,
                },
            )
            if self.sim.claim is not None:
                self.sim.claim = Claim(OTHER_HOST, time.time())
                self.state_changed()
        elif scenario == "chatter":
            topic = self.live_event_topics()[0]
            self.publish(
                topic,
                app_event_frame(topic, "OtherLibraryProgressEvent", {"progress": 0.4}),
                kind="event",
                label="OtherLibraryProgressEvent",
            )
            await asyncio.sleep(step / 2)
            foreign = {
                "type": "success_result",
                "topic": topic,
                "payload": {
                    "event_type": "EventResultSuccess",
                    "request_type": Verb.GET_EXECUTION_STATE,
                    "request": echo_request(Verb.GET_EXECUTION_STATE, {}, "editor-" + uuid.uuid4().hex[:8]),
                    "result_type": result_type_for(Verb.GET_EXECUTION_STATE, True),
                    "result": success_body(
                        "Read the engine's execution state.",
                        running=True,
                        active_nodes=["Agent"],
                        involved_nodes=nodes,
                        workflow_id="someone_elses_graph",
                        last_outcome="",
                        last_outcome_detail="",
                    ),
                    "request_id": "editor-" + uuid.uuid4().hex[:8],
                    "response_topic": topic,
                    "engine_id": self.identity.engine_id,
                    "session_id": self.identity.session_id,
                },
            }
            self.publish(topic, foreign, kind="success", label="Foreign reply (editor's request_id)")
            await asyncio.sleep(step / 2)
            self.publish(
                topic,
                app_event_frame(topic, "NodeResolvedEvent", {"node_name": "Agent"}),
                kind="event",
                label="NodeResolvedEvent (engine chatter)",
            )
        elif scenario == "tolerance":
            emit(Notification.NODE_STATE, {"node_name": nodes[0], "state": "queued", "detail": "", "queue_position": 2})
            await asyncio.sleep(step / 2)
            emit(
                Notification.PARAMETER_VALUE,
                {
                    "node_name": "End Flow",
                    "parameter_name": "temp_track",
                    "value": descriptor("GTAudio", media("/proj/outputs/temp_track.wav"), "AudioUrlArtifact"),
                    "sequence_hint": None,
                },
            )
            await asyncio.sleep(step / 2)
            emit("NukeRenderProgressEvent", {"node_name": "Write EXR", "frame": 1043})
            await asyncio.sleep(step / 2)
            emit(
                Notification.EXECUTION_STATE,
                {"state": "paused", "terminal_node": nodes[0], "detail": "Paused.", "execution_id": "a1b2"},
            )
            await asyncio.sleep(step / 2)
            emit(
                Notification.HOST_DISCONNECT,
                {
                    "client_name": "Nuke 15.1v4 sh090 lee",
                    "cause": "engine_shutdown",
                    "reason": "The engine is shutting down.",
                    "replaced_by": "",
                },
            )
        elif scenario == "burst":
            for i in range(500):
                emit(
                    Notification.NODE_STATE,
                    {
                        "node_name": nodes[i % len(nodes)],
                        "state": NodeState.RUNNING if i % 2 == 0 else NodeState.RESOLVED,
                        "detail": "",
                    },
                )
        self.note(f"Scenario '{scenario}' finished.")

    def _scenario_emit(self, payload_type: str, payload: dict[str, Any]) -> None:
        # Played from the panel, so it reaches the host even while the engine is unresponsive.
        self.notify(payload_type, payload, through_bridge=False, bypass_freeze=True)

    # -- panel side ----------------------------------------------------------------------------

    async def _accept_panel(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        request = await read_http_request(reader)
        if request is None:
            writer.close()
            return
        origin = request.headers.get("origin")
        allowed = {
            f"http://{self.host}:{self.panel_port}",
            f"http://localhost:{self.panel_port}",
            f"http://127.0.0.1:{self.panel_port}",
        }
        if request.path == "/control" and request.wants_websocket:
            # The control socket drives the mock, so refuse pages served from anywhere else.
            if origin is not None and origin not in allowed:
                await respond(writer, "403 Forbidden", b"Cross-origin control is refused.", "text/plain; charset=utf-8")
                return
            ws = await upgrade(request, reader, writer)
            await self._serve_panel(ws)
            return
        if request.path in ("/", "/index.html"):
            try:
                body = PANEL_HTML.read_bytes()
            except OSError:
                body = b"<p>mock_host_engine.html is missing next to mock_host_engine.py.</p>"
            await respond(writer, "200 OK", body, "text/html; charset=utf-8")
            return
        if request.path == "/api/state":
            await respond(writer, "200 OK", json.dumps(self.snapshot()).encode(), "application/json")
            return
        await respond(writer, "404 Not Found", b"Not Found", "text/plain; charset=utf-8")

    async def _serve_panel(self, ws: WebSocket) -> None:
        self.panels.add(ws)
        ws.send_text(
            json.dumps(
                {
                    "t": "hello",
                    "state": self.snapshot(),
                    "verbs": list(VERBS),
                    "notifications": list(NOTIFICATIONS),
                    "reply_presets": reply_presets(self.identity),
                    "notification_presets": notification_presets(),
                    "scenarios": SCENARIOS,
                    "log": list(self.log)[-600:],
                    "modes": list(RULE_MODES),
                    "run_plans": list(RUN_PLANS),
                    "load_plans": list(LOAD_PLANS),
                }
            )
        )
        try:
            while True:
                text = await ws.recv()
                if text is None:
                    break
                try:
                    message = json.loads(text)
                except json.JSONDecodeError:
                    continue
                if isinstance(message, dict):
                    try:
                        await self.handle_panel(message)
                    except Exception as e:
                        self.note(f"Panel command {message.get('op')!r} failed: {e}")
        finally:
            self.panels.discard(ws)

    async def handle_panel(self, message: dict[str, Any]) -> None:
        op = message.get("op")
        if op == "set_rule":
            verb = str(message.get("verb"))
            if verb in self.rules:
                rule = self.rules[verb]
                mode = str(message.get("mode", rule.mode))
                rule.mode = mode if mode in RULE_MODES else rule.mode
                rule.delay_ms = max(0, int(message.get("delay_ms", rule.delay_ms) or 0))
                if "success" in message:
                    rule.success = message["success"] if isinstance(message["success"], dict) else None
                if "failure" in message:
                    rule.failure = message["failure"] if isinstance(message["failure"], dict) else None
                self.state_changed()
        elif op == "notify":
            payload = message.get("payload")
            if isinstance(payload, dict):
                self.notify(
                    str(message.get("payload_type") or ""),
                    self.fill_tokens(payload),
                    through_bridge=False,
                    topic=message.get("topic") or None,
                    bypass_freeze=True,
                )
        elif op == "scenario":
            self.spawn(self.play(str(message.get("id")), int(message.get("step_ms", self.sim.step_ms))))
        elif op == "reply_held":
            body = message.get("body")
            await self.release_held(
                str(message.get("hold_id")), str(message.get("kind")), body if isinstance(body, dict) else None
            )
        elif op == "raw":
            conn = message.get("conn")
            self.send_raw(
                str(message.get("text", "")),
                conn_id=int(conn) if conn not in (None, "") else None,
                topic=message.get("topic") or None,
                binary=bool(message.get("binary")),
            )
        elif op == "close_conn":
            conn = self.connections.get(int(message.get("conn", 0)))
            if conn is not None and conn.ws is None:
                self.connections.pop(conn.id, None)
                self.note(f"Forgot cloud host #{conn.id}. It reappears on its next request.", conn_id=conn.id)
                self.state_changed()
            elif conn is not None and conn.ws is not None:
                if message.get("abrupt"):
                    self.note(f"Aborted host #{conn.id}'s TCP connection with no close frame.", conn_id=conn.id)
                    conn.ws.abort()
                else:
                    self.note(f"Closed host #{conn.id} with close code 1001.", conn_id=conn.id)
                    conn.ws.close(1001, "mock engine closed this connection")
        elif op == "sim":
            self._set_sim(str(message.get("key")), message.get("value"))
            self.state_changed()
        elif op == "release_claim":
            self.sim.claim = None
            self.state_changed()
        elif op == "reset_sim":
            if self.sim.run_task is not None:
                self.sim.run_task.cancel()
            self.sim.reset()
            self.rules = {verb: VerbRule() for verb in VERBS}
            self.held.clear()
            self.note("Mock state, rules, and held requests reset.")
            self.state_changed()
        elif op == "clear_log":
            self.log.clear()
            self._broadcast({"t": "log_cleared"})
        elif op == "relay_enable":
            self.relay.enable(bool(message.get("on")))
        elif op == "disarm_failure":
            if self.armed_failures.pop(str(message.get("verb") or ""), None) is not None:
                self.note(f"Disarmed the one-off failure for {message.get('verb')}.")
            self.state_changed()
        elif op == "freeze_config":
            freeze = self.freeze
            if message.get("mode") in FREEZE_MODES:
                freeze.mode = str(message["mode"])
            if message.get("backlog") in FREEZE_BACKLOGS:
                freeze.backlog = str(message["backlog"])
            if "arm_delay_ms" in message:
                freeze.arm_delay_ms = max(0, int(message.get("arm_delay_ms") or 0))
            if "recover_after_s" in message:
                freeze.recover_after_s = max(0.0, float(message.get("recover_after_s") or 0))
            self.state_changed()
        elif op == "freeze_arm":
            self.freeze.armed = bool(message.get("on"))
            self.note(
                "Armed: the engine goes unresponsive after the next Execute starts."
                if self.freeze.armed
                else "Disarmed."
            )
            self.state_changed()
        elif op == "freeze_now":
            self.go_unresponsive()
        elif op == "recover":
            self.recover()
        elif op == "cloud_list":
            self.relay.list_on_cloud(bool(message.get("on")))
        elif op == "relay_select":
            self.relay.select(str(message.get("engine_id") or ""))
        elif op == "relay_discover":
            self.spawn(self.relay.discover(self.relay.discover_wait_s))
        elif op == "relay_event_filter":
            payload_type = str(message.get("payload_type") or "")
            if message.get("action") == "drop":
                self.relay.event_filters[payload_type] = "drop"
            else:
                self.relay.event_filters.pop(payload_type, None)
            self.state_changed()

    def _set_sim(self, key: str, value: Any) -> None:
        sim = self.sim
        if key == "run_plan" and value in RUN_PLANS:
            sim.run_plan = value
        elif key == "load_plan" and value in LOAD_PLANS:
            sim.load_plan = value
        elif key == "step_ms":
            sim.step_ms = max(0, int(value or 0))
        elif key == "verbs_registered":
            sim.verbs_registered = bool(value)
        elif key == "bridge_installed":
            sim.bridge_installed = bool(value)
        elif key == "supported_versions":
            versions = [int(v) for v in str(value).replace(" ", "").split(",") if v.strip().lstrip("-").isdigit()]
            sim.supported_versions = versions or list(SUPPORTED_PROTOCOL_VERSIONS)
        elif key == "loaded":
            wf = sim.workflow(str(value))
            if wf is None:
                sim._clear_loaded()
            else:
                sim.loaded = wf["id"]
                sim.values = {
                    "inputs": copy.deepcopy(wf["input_values"]),
                    "outputs": copy.deepcopy(wf["output_values"]),
                }
                sim.unavailable = copy.deepcopy(wf["unavailable"])
        elif key == "current_project" and sim._project(value) is not None:
            sim.current_project = str(value)

    def snapshot(self) -> dict[str, Any]:
        identity = self.identity
        return {
            "engine": {
                "url": self.engine_url,
                "port": self.port,
                "engine_id": identity.engine_id,
                "session_id": identity.session_id,
                "event_topic": self.event_topic,
                "event_topics": self.event_topics(),
                "live_event_topics": self.live_event_topics(),
                "engine_name": identity.engine_name,
                "engine_version": identity.engine_version,
                "library_version": identity.library_version,
                "protocol_version": PROTOCOL_VERSION,
            },
            "connections": [
                {
                    "id": c.id,
                    "peer": c.peer,
                    "path": c.path,
                    "connected_at": c.connected_at,
                    "subscriptions": sorted(c.subscriptions),
                    "client_name": c.client_name,
                    "frames_in": c.frames_in,
                    "frames_out": c.frames_out,
                    "on_event_topic": self.event_topic in c.subscriptions or c.cloud,
                    "cloud": c.cloud,
                }
                for c in self.connections.values()
            ],
            "rules": {
                verb: {"mode": r.mode, "delay_ms": r.delay_ms, "success": r.success, "failure": r.failure}
                for verb, r in self.rules.items()
            },
            "held": [
                {
                    "hold_id": h.hold_id,
                    "conn_id": h.conn_id,
                    "verb": h.verb,
                    "request_id": h.request_id,
                    "request": h.request,
                    "received_at": h.received_at,
                }
                for h in self.held.values()
            ],
            "sim": self.sim.snapshot(),
            "relay": self.relay.snapshot(),
            "registry": self.registry.snapshot(),
            "freeze": self.freeze_snapshot(),
            "armed_failures": sorted(self.armed_failures),
        }

    def state_changed(self) -> None:
        if self._state_dirty:
            return
        self._state_dirty = True
        with contextlib.suppress(RuntimeError):
            asyncio.get_running_loop().call_later(0.03, self._flush_state)

    def _flush_state(self) -> None:
        self._state_dirty = False
        self._broadcast({"t": "state", "state": self.snapshot()})

    def _broadcast(self, message: dict[str, Any]) -> None:
        if not self.panels:
            return
        text = json.dumps(message)
        for ws in list(self.panels):
            ws.send_text(text)

    # -- log -----------------------------------------------------------------------------------

    def log_frame(
        self,
        direction: str,
        kind: str,
        label: str,
        frame: Any,
        *,
        conn_id: int | None = None,
        topic: str | None = None,
        delivered: list[int] | None = None,
        note: str = "",
    ) -> None:
        self._seq += 1
        entry = {
            "seq": self._seq,
            "ts": time.time(),
            "dir": direction,
            "kind": kind,
            "label": label,
            "conn": conn_id,
            "topic": topic,
            "delivered": delivered,
            "note": note,
            "frame": frame,
        }
        self.log.append(entry)
        self._broadcast({"t": "log", "entry": entry})

    def note(self, text: str, *, conn_id: int | None = None) -> None:
        self.log_frame("note", "note", text, None, conn_id=conn_id)


async def serve(args: argparse.Namespace) -> None:
    engine = MockEngine(host=args.host, port=args.port, panel_port=args.panel_port)
    credential = resolve_api_key(Path(args.env_file).expanduser() if args.env_file else None)
    engine.relay.configure(credential=credential, url=args.relay_url, engine_id=args.engine_id)
    if args.registry_url:
        engine.registry.base_url = args.registry_url.rstrip("/")
    try:
        await engine.start()
    except OSError as e:
        print(
            f"Could not bind {args.host}:{args.port} or :{args.panel_port} ({e.strerror}).\n"
            "If a real engine is running with websocket_direct enabled it already owns 18125: stop it, or start the "
            "mock on another port with --port 18135 and point the Nuke client at that URL.",
            file=sys.stderr,
        )
        raise SystemExit(2) from e
    print(f"Mock engine listening on {engine.engine_url}  (also /ws/engines/events)")
    print(f"Control panel at        {engine.panel_url}")
    print(f"Event topic             {engine.identity.event_topic}")
    if credential is None:
        print(f"Griptape Cloud relay    unavailable: no {API_KEY_NAME} in the environment or a .env")
    else:
        doing = [d for flag, d in ((args.cloud, "listed as an engine"), (args.relay, "forwarding")) if flag]
        print(
            f"Griptape Cloud relay    key from {credential.source}, "
            + (" and ".join(doing) if doing else "off until switched on in the panel")
        )
    if args.cloud:
        print(f"Listed on Griptape Cloud as {engine.identity.engine_name}")
    if args.cloud:
        engine.relay.list_on_cloud(True)
    if args.relay:
        engine.relay.enable(True)
    if args.open:
        webbrowser.open(engine.panel_url)
    # Either signal stops cleanly, so a listed mock deletes its record instead of leaving it to expire.
    stopping = asyncio.Event()
    for sig in (signal.SIGINT, signal.SIGTERM):
        with contextlib.suppress(NotImplementedError, RuntimeError):
            asyncio.get_running_loop().add_signal_handler(sig, stopping.set)
    try:
        await stopping.wait()
        print("Stopping the mock engine.")
    finally:
        await engine.stop()


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default=DEFAULT_HOST, help="Bind address. Keep it on loopback.")
    parser.add_argument("--port", type=int, default=DEFAULT_ENGINE_PORT, help="Port the Nuke client connects to.")
    parser.add_argument(
        "--panel-port", type=int, default=DEFAULT_PANEL_PORT, help="Port the control panel is served on."
    )
    parser.add_argument("--open", action="store_true", help="Open the control panel in a browser.")
    parser.add_argument(
        "--relay",
        action="store_true",
        help=f"Start relaying to a real engine through Griptape Cloud, authenticated with {API_KEY_NAME}.",
    )
    parser.add_argument(
        "--cloud",
        action="store_true",
        help="List the mock as an engine on Griptape Cloud, for hosts that only reach engines through it.",
    )
    parser.add_argument("--engine-id", default="", help="Engine to relay to. Omit to pick the only one that answers.")
    parser.add_argument(
        "--env-file", default="", help=f"A .env holding {API_KEY_NAME}, searched before the engine's own."
    )
    parser.add_argument("--relay-url", default="", help="Relay WebSocket URL. Defaults to the engine's own default.")
    parser.add_argument(
        "--registry-url",
        default="",
        help="Griptape Cloud base URL for the engine list. Defaults to GT_CLOUD_BASE_URL, else cloud.griptape.ai.",
    )
    args = parser.parse_args(argv)
    with contextlib.suppress(KeyboardInterrupt):
        asyncio.run(serve(args))


if __name__ == "__main__":
    main()
