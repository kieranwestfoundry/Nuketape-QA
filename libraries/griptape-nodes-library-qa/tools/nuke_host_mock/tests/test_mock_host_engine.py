from __future__ import annotations

import asyncio
import base64
import dataclasses
import importlib
import json
import os
from pathlib import Path
from typing import TYPE_CHECKING, Any, ClassVar

import pytest

import mock_host_engine as mock
import nuke_host_protocol
from nuke_host_protocol import ExecutionState, Notification, Verb


def _optional(module: str) -> Any:
    try:
        return importlib.import_module(module)
    except ImportError:
        return None


# The drift guards compare the mock with griptape-nodes-library-nuke itself, so they run only where that library
# and its engine import: from the library's own environment (see README.md). Everything else runs anywhere.
events = _optional("nuke_host_api.events")
library_protocol = _optional("nuke_host_api.protocol")
app_events = _optional("griptape_nodes.retained_mode.events.app_events")
needs_library = pytest.mark.skipif(
    events is None or library_protocol is None,
    reason="griptape-nodes-library-nuke is not importable here; run the tests from its environment",
)

if TYPE_CHECKING:
    from collections.abc import AsyncIterator

REPLY_TOPIC = "nuke/reply"
_RESULT_FRAMEWORK_FIELDS = {"result_details", "altered_workflow_state", "exception"}
_REQUEST_FRAMEWORK_FIELDS = {"broadcast_result", "request_id", "failure_log_level", "fields"}


def _fields(cls: type) -> set[str]:
    return {f.name for f in dataclasses.fields(cls)}


class _Host:
    """A minimal Nuke-side client: masked frames out, a pump that records notifications."""

    def __init__(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        self.reader = reader
        self.writer = writer
        self.events: list[tuple[str, dict[str, Any]]] = []
        self._seq = 0

    @classmethod
    async def open(cls, port: int, path: str = "/") -> _Host:
        reader, writer = await asyncio.open_connection("127.0.0.1", port)
        key = base64.b64encode(os.urandom(16)).decode()
        writer.write(
            (
                f"GET {path} HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n"
            ).encode()
        )
        head = await reader.readuntil(b"\r\n\r\n")
        assert b"101" in head.split(b"\r\n")[0]
        assert mock.accept_key(key).encode() in head
        return cls(reader, writer)

    def send(self, frame: dict[str, Any]) -> None:
        self.writer.write(mock.encode_frame(mock.OP_TEXT, json.dumps(frame).encode(), mask=True))

    def subscribe(self, topic: str) -> None:
        self.send({"type": "subscribe", "topic": topic})

    def request(self, verb: str, body: dict[str, Any] | None = None, *, topic: str | None = REPLY_TOPIC) -> str:
        self._seq += 1
        request_id = f"req-{self._seq}"
        payload: dict[str, Any] = {
            "event_type": "EventRequest",
            "request_type": verb,
            "request": body or {},
            "request_id": request_id,
        }
        if topic is not None:
            payload["response_topic"] = topic
        self.send({"payload": payload})
        return request_id

    async def frame(self, timeout: float = 2.0) -> dict[str, Any]:
        _fin, _opcode, data = await asyncio.wait_for(mock.read_frame(self.reader), timeout)
        return json.loads(data)

    async def reply(self, request_id: str, timeout: float = 2.0) -> dict[str, Any]:
        loop = asyncio.get_running_loop()
        deadline = loop.time() + timeout
        while True:
            frame = await self.frame(max(deadline - loop.time(), 0.01))
            payload = frame.get("payload") or {}
            if frame.get("type") == "app_event":
                self.events.append((payload["payload_type"], payload["payload"]))
            elif payload.get("request_id") == request_id:
                return frame

    async def until_event(self, payload_type: str, timeout: float = 5.0) -> dict[str, Any]:
        loop = asyncio.get_running_loop()
        deadline = loop.time() + timeout
        while True:
            frame = await self.frame(max(deadline - loop.time(), 0.01))
            if frame.get("type") == "app_event":
                payload = frame["payload"]
                self.events.append((payload["payload_type"], payload["payload"]))
                if payload["payload_type"] == payload_type:
                    return payload["payload"]

    async def connect(self, name: str = "Nuke 16.0v7 test", **extra: Any) -> dict[str, Any]:
        self.subscribe(REPLY_TOPIC)
        frame = await self.reply(self.request(Verb.CONNECT, {"client_name": name, **extra}))
        if frame["type"] == "success_result":
            self.subscribe(frame["payload"]["result"]["event_topic"])
        return frame

    def close(self) -> None:
        self.writer.close()


@pytest.fixture
async def engine() -> AsyncIterator[mock.MockEngine]:
    running = mock.MockEngine(port=0, panel_port=0)
    running.sim.step_ms = 0
    await running.start()
    yield running
    await running.stop()


@needs_library
def test_protocol_snapshot_matches_the_library() -> None:
    def constants(module: Any) -> dict[str, Any]:
        found: dict[str, Any] = {}
        for name, value in vars(module).items():
            if name.startswith("_") or name == "annotations":
                continue
            if isinstance(value, type):
                found[name] = {k: v for k, v in vars(value).items() if not k.startswith("_")}
            elif isinstance(value, (int, str, tuple)):
                found[name] = value
        return found

    assert constants(nuke_host_protocol) == constants(library_protocol), (
        "nuke_host_protocol.py is out of date: copy the library's nuke_host_api/protocol.py over it, "
        "then update the mock for whatever changed"
    )


@needs_library
def test_request_field_table_matches_the_request_dataclasses() -> None:
    for verb, table in mock.REQUEST_FIELDS.items():
        request_cls = getattr(events, verb)
        declared = {f.name: f for f in dataclasses.fields(request_cls) if f.name not in _REQUEST_FRAMEWORK_FIELDS}
        assert set(table) == set(declared), verb
        for name, f in declared.items():
            if f.default is not dataclasses.MISSING:
                assert table[name] == f.default, f"{verb}.{name}"
            elif f.default_factory is not dataclasses.MISSING:
                assert table[name] == f.default_factory(), f"{verb}.{name}"
            else:
                assert table[name] is mock._REQUIRED, f"{verb}.{name}"


def test_every_verb_has_a_handler_and_both_kinds_of_preset() -> None:
    presets = mock.reply_presets(mock.MockEngine().identity)
    for verb in mock.VERBS:
        assert hasattr(mock.Simulation, "_" + verb.removeprefix("Nuke").removesuffix("Request").lower()), verb
        assert {p["ok"] for p in presets[verb]} == {True, False}, verb


@needs_library
def test_reply_presets_carry_every_result_field_and_extras_only_where_labelled() -> None:
    for verb, presets in mock.reply_presets(mock.MockEngine().identity).items():
        for preset in presets:
            result_cls = getattr(events, mock.result_type_for(verb, preset["ok"]))
            declared = _fields(result_cls) - _RESULT_FRAMEWORK_FIELDS
            carried = set(preset["body"]) - _RESULT_FRAMEWORK_FIELDS
            assert declared <= carried, f"{verb}/{preset['id']} is missing {declared - carried}"
            if "extra" not in preset["id"]:
                assert carried == declared, f"{verb}/{preset['id']} carries {carried - declared}"


@needs_library
def test_notification_presets_match_their_payload_dataclasses_unless_marked_edge() -> None:
    for preset in mock.notification_presets():
        if preset["edge"] or preset["payload_type"] not in mock.NOTIFICATIONS:
            continue
        assert set(preset["payload"]) == _fields(getattr(events, preset["payload_type"])), preset["id"]


@pytest.mark.parametrize("size", [0, 5, 125, 126, 300, 65535, 70000])
async def test_frames_round_trip_masked_at_every_length_encoding(size: int) -> None:
    payload = os.urandom(size)
    reader = asyncio.StreamReader()
    reader.feed_data(mock.encode_frame(mock.OP_BINARY, payload, mask=True))
    fin, opcode, data = await mock.read_frame(reader)
    assert (fin, opcode, data) == (True, mock.OP_BINARY, payload)


async def test_handshake_on_an_unknown_path_is_refused_with_404(engine: mock.MockEngine) -> None:
    reader, writer = await asyncio.open_connection("127.0.0.1", engine.port)
    writer.write(b"GET /nope HTTP/1.1\r\nUpgrade: websocket\r\nSec-WebSocket-Key: x\r\n\r\n")
    head = await reader.readuntil(b"\r\n\r\n")
    assert head.startswith(b"HTTP/1.1 404")
    writer.close()


async def test_reply_is_published_only_to_a_subscribed_reply_topic(engine: mock.MockEngine) -> None:
    host = await _Host.open(engine.port, "/ws/engines/events")
    host.request(Verb.LIST_WORKFLOWS)
    with pytest.raises(asyncio.TimeoutError):
        await host.frame(timeout=0.3)
    host.subscribe(REPLY_TOPIC)
    frame = await host.reply(host.request(Verb.LIST_WORKFLOWS))
    assert frame["type"] == "success_result"
    assert frame["topic"] == REPLY_TOPIC
    assert frame["payload"]["result_type"] == "NukeListWorkflowsResultSuccess"
    assert frame["payload"]["request"]["runnable_only"] is True
    host.close()


async def test_events_wait_for_connect_and_a_run_ends_with_one_verdict(engine: mock.MockEngine) -> None:
    host = await _Host.open(engine.port)
    host.subscribe(engine.identity.event_topic)
    connected = await host.connect()
    assert connected["payload"]["result"]["event_topic"] == engine.identity.event_topic

    loaded = await host.reply(host.request(Verb.LOAD_WORKFLOW, {"workflow_id": "nuke_api_smoke"}))
    assert loaded["payload"]["result"]["input_values"]["Start Flow"]["topic"]["value_type"] == "GTText"

    started = await host.reply(
        host.request(
            Verb.EXECUTE_WORKFLOW,
            {"workflow_id": "nuke_api_smoke", "inputs": {"Start Flow": {"topic": "harbour", "seed": 3}, "Grade1": 4}},
        )
    )
    result = started["payload"]["result"]
    assert result["applied_inputs"] == [{"node": "Start Flow", "parameter": "topic"}]
    assert {(r["node"], r["parameter"]) for r in result["rejected_inputs"]} == {("Start Flow", "seed"), ("Grade1", "*")}

    verdict = await host.until_event(Notification.EXECUTION_STATE)
    assert verdict["state"] == ExecutionState.SUCCEEDED
    kinds = [kind for kind, _ in host.events]
    assert kinds[0] == Notification.EXECUTION_NODES
    assert host.events[-2] == (Notification.EXECUTION_NODES, {"involved_nodes": []})

    values = await host.reply(host.request(Verb.GET_PARAMETER_VALUES, {"sections": ["outputs"]}))
    assert values["payload"]["result"]["outputs"]["End Flow"]["was_successful"]["value"] is True
    host.close()


async def test_second_execute_mid_run_is_refused(engine: mock.MockEngine) -> None:
    engine.sim.run_plan = "hang"
    host = await _Host.open(engine.port)
    await host.connect()
    await host.reply(host.request(Verb.LOAD_WORKFLOW, {"workflow_id": "nuke_api_smoke"}))
    await host.reply(host.request(Verb.EXECUTE_WORKFLOW))
    second = await host.reply(host.request(Verb.EXECUTE_WORKFLOW))
    assert second["payload"]["result_type"] == "NukeExecuteWorkflowResultFailure"
    await host.reply(host.request(Verb.CANCEL_EXECUTION))
    verdict = await host.until_event(Notification.EXECUTION_STATE)
    assert verdict["state"] == ExecutionState.CANCELLED
    host.close()


async def test_forced_connect_asks_the_displaced_host_to_disconnect(engine: mock.MockEngine) -> None:
    first = await _Host.open(engine.port)
    await first.connect("Nuke shot_040 dan")
    second = await _Host.open(engine.port)
    refused = await second.connect("Nuke shot_112 amy")
    assert refused["payload"]["result"]["host_client_name"] == "Nuke shot_040 dan"
    forced = await second.connect("Nuke shot_112 amy", force=True)
    assert forced["payload"]["result"]["displaced_client_name"] == "Nuke shot_040 dan"
    notice = await first.until_event(Notification.HOST_DISCONNECT)
    assert notice["client_name"] == "Nuke shot_040 dan"
    assert notice["replaced_by"] == "Nuke shot_112 amy"
    first.close()
    second.close()


async def test_project_switch_silences_run_events_until_the_host_reconnects(engine: mock.MockEngine) -> None:
    host = await _Host.open(engine.port)
    await host.connect()
    switched = await host.reply(host.request(Verb.SET_CURRENT_PROJECT, {"project_id": "proj-rnd"}))
    assert switched["payload"]["result"]["workspace_changed"] is True
    assert engine.sim.bridge_installed is False
    await host.connect()
    assert engine.sim.bridge_installed is True
    host.close()


async def test_held_request_is_answered_with_the_body_the_panel_sends(engine: mock.MockEngine) -> None:
    host = await _Host.open(engine.port)
    await host.connect()
    await engine.handle_panel({"op": "set_rule", "verb": Verb.GET_EXECUTION_STATE, "mode": "hold"})
    request_id = host.request(Verb.GET_EXECUTION_STATE)
    for _ in range(50):
        if engine.held:
            break
        await asyncio.sleep(0.01)
    (hold_id,) = engine.held
    body = mock.failure_body("to read the engine's execution state", "the panel said so.")
    await engine.handle_panel({"op": "reply_held", "hold_id": hold_id, "kind": "failure", "body": body})
    frame = await host.reply(request_id)
    assert frame["type"] == "failure_result"
    assert frame["payload"]["result_type"] == "NukeGetExecutionStateResultFailure"
    assert frame["payload"]["result"]["result_details"]["result_details"][0]["message"].endswith("the panel said so.")
    host.close()


async def test_batch_fans_out_into_individually_correlated_replies(engine: mock.MockEngine) -> None:
    host = await _Host.open(engine.port)
    host.subscribe(REPLY_TOPIC)
    inner = [
        {
            "event_type": "EventRequest",
            "request_type": verb,
            "request": {},
            "request_id": rid,
            "response_topic": REPLY_TOPIC,
        }
        for verb, rid in ((Verb.LIST_PROJECTS, "b-1"), (Verb.GET_CURRENT_PROJECT, "b-2"))
    ]
    host.send({"payload": {"event_type": "EventRequestBatch", "requests": inner}})
    assert (await host.reply("b-1"))["payload"]["result_type"] == "NukeListProjectsResultSuccess"
    assert (await host.reply("b-2"))["payload"]["result_type"] == "NukeGetCurrentProjectResultSuccess"
    host.close()


async def test_panel_control_socket_refuses_another_origin(engine: mock.MockEngine) -> None:
    reader, writer = await asyncio.open_connection("127.0.0.1", engine.panel_port)
    writer.write(
        b"GET /control HTTP/1.1\r\nOrigin: https://example.com\r\nUpgrade: websocket\r\n"
        b"Connection: Upgrade\r\nSec-WebSocket-Key: dGhlIHNhbXBsZSBub25jZQ==\r\n\r\n"
    )
    head = await reader.readuntil(b"\r\n\r\n")
    assert head.startswith(b"HTTP/1.1 403")
    writer.close()


async def test_ping_is_answered_with_a_pong_echoing_its_id(engine: mock.MockEngine) -> None:
    host = await _Host.open(engine.port)
    host.send({"type": "ping", "id": "hb-1"})
    assert await host.frame() == {"type": "pong", "id": "hb-1"}
    host.close()


async def test_request_missing_a_required_field_fails_without_reaching_the_simulation(engine: mock.MockEngine) -> None:
    host = await _Host.open(engine.port)
    host.subscribe(REPLY_TOPIC)
    frame = await host.reply(host.request(Verb.DESCRIBE_WORKFLOW, {}))
    assert frame["type"] == "failure_result"
    assert frame["payload"]["result_type"] == "GenericResultFailure"
    host.close()


async def test_unregistered_verbs_fail_at_the_engine_dispatch_layer(engine: mock.MockEngine) -> None:
    engine.sim.verbs_registered = False
    host = await _Host.open(engine.port)
    frame = await host.connect()
    assert frame["payload"]["result_type"] == "GenericResultFailure"
    assert "No manager found" in frame["payload"]["result"]["result_details"]["result_details"][0]["message"]
    host.close()


async def test_drop_rule_never_answers(engine: mock.MockEngine) -> None:
    engine.rules[Verb.LIST_WORKFLOWS].mode = "drop"
    host = await _Host.open(engine.port)
    host.subscribe(REPLY_TOPIC)
    host.request(Verb.LIST_WORKFLOWS)
    with pytest.raises(asyncio.TimeoutError):
        await host.frame(timeout=0.3)
    host.close()


@pytest.mark.parametrize("scenario", [s["id"] for s in mock.SCENARIOS if s.get("kind") != "reply"])
async def test_every_scenario_reaches_a_subscribed_host(engine: mock.MockEngine, scenario: str) -> None:
    host = await _Host.open(engine.port)
    await host.connect()
    for _ in range(100):
        if any(engine.identity.event_topic in c.subscriptions for c in engine.connections.values()):
            break
        await asyncio.sleep(0.01)
    await engine.play(scenario, step_ms=0)
    frame = await host.frame()
    assert frame["topic"] == engine.identity.event_topic
    host.close()


class _FakeRelay:
    """Routes frames by topic like the Griptape Cloud relay, with one engine listening behind it."""

    KEY = "gt-test-key-not-real"
    ENGINE_ID = "engine-1"
    SESSION = "session-1"
    USER: ClassVar[dict[str, str]] = {"id": "user-1", "email": "qa@example.com", "name": "QA"}

    def __init__(self) -> None:
        self.subs: dict[str, set[mock.WebSocket]] = {}
        self.seen: list[dict[str, Any]] = []
        self.omit_type = False
        self.registry: dict[str, dict[str, Any]] = {}
        self.port = 0
        self._server: asyncio.Server | None = None

    @property
    def event_topic(self) -> str:
        return f"sessions/{self.SESSION}/response"

    async def start(self) -> None:
        self._server = await asyncio.start_server(self._accept, "127.0.0.1", 0)
        self.port = self._server.sockets[0].getsockname()[1]

    def close(self) -> None:
        if self._server is not None:
            self._server.close()

    async def _accept(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        request = await mock.read_http_request(reader)
        assert request is not None
        if request.headers.get("authorization") != f"Bearer {self.KEY}":
            await mock.respond(writer, "401 Unauthorized", b"", "text/plain")
            return
        if not request.wants_websocket:
            await self._registry(request, reader, writer)
            return
        ws = await mock.upgrade(request, reader, writer)
        while (text := await ws.recv()) is not None:
            frame = json.loads(text)
            self.seen.append(frame)
            if frame["type"] == "subscribe":
                self.subs.setdefault(frame["topic"], set()).add(ws)
            elif frame["type"] == "unsubscribe":
                self.subs.get(frame["topic"], set()).discard(ws)
            else:
                self.publish(frame["topic"], frame)
                if frame["type"] == "EventRequest":
                    self._answer(frame)

    async def _registry(
        self, request: mock.HttpRequest, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        """The engine list: PUT upserts a record with a 30 s lifetime, GET lists, DELETE removes."""
        length = int(request.headers.get("content-length") or 0)
        body = await reader.readexactly(length) if length else b""
        engine_id = request.path.removeprefix("/api/engines").strip("/")
        answer: Any = None
        if request.method == "GET" and not engine_id:
            answer = {"engines": list(self.registry.values())}
        elif request.method == "PUT" and engine_id:
            answer = {
                **json.loads(body),
                "last_seen": "2026-11-05T11:00:00+00:00",
                "expires_at": "2026-11-05T11:00:30Z",
            }
            self.registry[engine_id] = answer
        elif request.method == "DELETE" and engine_id:
            self.registry.pop(engine_id, None)
            await mock.respond(writer, "204 No Content", b"", "text/plain")
            return
        else:
            await mock.respond(writer, "404 Not Found", b"", "text/plain")
            return
        await mock.respond(writer, "200 OK", json.dumps(answer).encode(), "application/json")

    def publish(self, topic: str, frame: dict[str, Any]) -> None:
        for ws in self.subs.get(topic, set()):
            ws.send_text(json.dumps(frame))

    def _answer(self, frame: dict[str, Any]) -> None:
        payload = frame["payload"]
        verb = payload["request_type"]
        if frame["topic"] == "request" and verb == "EngineHeartbeatRequest":
            result: dict[str, Any] = {
                "engine_id": self.ENGINE_ID,
                "engine_name": "Kieran's Mac",
                "engine_version": "0.107.0",
                "session_id": self.SESSION,
                "orchestrator_engine_id": None,
                "user": self.USER,
            }
        elif frame["topic"] == f"engines/{self.ENGINE_ID}/request":
            result = {}
            if verb == Verb.CONNECT:
                result = {"event_topic": self.event_topic, "host_client_name": payload["request"]["client_name"]}
            elif verb == Verb.EXECUTE_WORKFLOW:
                state = {"state": ExecutionState.SUCCEEDED, "terminal_node": "End Flow", "detail": "Workflow finished."}
                self.publish(
                    self.event_topic, mock.app_event_frame(self.event_topic, Notification.EXECUTION_STATE, state)
                )
        else:
            return
        reply: dict[str, Any] = {
            "type": "success_result",
            "topic": payload["response_topic"],
            "payload": {
                "event_type": "EventResultSuccess",
                "request_type": verb,
                "request": {**payload["request"], "request_id": payload["request_id"]},
                "result_type": verb.removesuffix("Request") + "ResultSuccess",
                "result": result,
                "request_id": payload["request_id"],
                "response_topic": payload["response_topic"],
            },
        }
        if self.omit_type:
            del reply["type"]
        self.publish(payload["response_topic"], reply)


async def _until(condition: Any, timeout: float = 3.0) -> None:
    loop = asyncio.get_running_loop()
    deadline = loop.time() + timeout
    while not condition():
        if loop.time() > deadline:
            raise TimeoutError
        await asyncio.sleep(0.01)


@pytest.fixture
async def relay() -> AsyncIterator[_FakeRelay]:
    fake = _FakeRelay()
    await fake.start()
    yield fake
    fake.close()


async def _relay_to(
    engine: mock.MockEngine, relay: _FakeRelay, *, key: str = _FakeRelay.KEY, engine_id: str = ""
) -> None:
    engine.relay.discover_wait_s = 0.2
    engine.relay.configure(
        credential=mock.Credential(key, "a test .env"),
        url=f"ws://127.0.0.1:{relay.port}/ws/engines/events?version=v2",
        engine_id=engine_id,
    )
    engine.relay.enable(True)
    await _until(lambda: engine.relay.status in ("connected", "refused", "error"))


async def test_relay_stops_on_a_refused_key_and_never_exposes_it(engine: mock.MockEngine, relay: _FakeRelay) -> None:
    await _relay_to(engine, relay, key="gt-wrong-key")
    assert engine.relay.status == "refused"
    assert engine.relay.enabled is False
    exposed = json.dumps(engine.snapshot()) + json.dumps(list(engine.log), default=str)
    assert "gt-wrong-key" not in exposed
    assert "a test .env" in exposed


async def test_relay_forwards_to_the_engine_topic_and_restores_the_hosts_ids(
    engine: mock.MockEngine, relay: _FakeRelay
) -> None:
    await _relay_to(engine, relay, engine_id=_FakeRelay.ENGINE_ID)
    host = await _Host.open(engine.port)
    frame = await host.connect("Nuke shot_040 kieran")
    assert frame["topic"] == REPLY_TOPIC
    assert frame["payload"]["request_id"] == "req-1"
    assert frame["payload"]["response_topic"] == REPLY_TOPIC
    assert frame["payload"]["request"]["request_id"] == "req-1"
    upstream = next(f for f in relay.seen if f["type"] == "EventRequest")
    assert upstream["topic"] == f"engines/{_FakeRelay.ENGINE_ID}/request"
    assert upstream["payload"]["request_id"] != "req-1"
    assert upstream["payload"]["response_topic"] == engine.relay.reply_topic
    host.close()


async def test_relay_passes_real_events_through_unless_filtered(engine: mock.MockEngine, relay: _FakeRelay) -> None:
    await _relay_to(engine, relay, engine_id=_FakeRelay.ENGINE_ID)
    host = await _Host.open(engine.port)
    await host.connect()
    await _until(lambda: relay.event_topic in relay.subs)
    # The fake engine publishes the verdict before its reply, so the reply pump records it.
    await host.reply(host.request(Verb.EXECUTE_WORKFLOW))
    verdicts = [p for kind, p in host.events if kind == Notification.EXECUTION_STATE]
    assert verdicts == [
        {"state": ExecutionState.SUCCEEDED, "terminal_node": "End Flow", "detail": "Workflow finished."}
    ]

    await engine.handle_panel(
        {"op": "relay_event_filter", "payload_type": Notification.EXECUTION_STATE, "action": "drop"}
    )
    host.events.clear()
    await host.reply(host.request(Verb.EXECUTE_WORKFLOW))
    with pytest.raises(asyncio.TimeoutError):
        await host.until_event(Notification.EXECUTION_STATE, timeout=0.3)
    assert not [kind for kind, _ in host.events if kind == Notification.EXECUTION_STATE]
    host.close()


async def test_relay_selects_the_only_engine_that_answers_the_heartbeat(
    engine: mock.MockEngine, relay: _FakeRelay
) -> None:
    await _relay_to(engine, relay)
    await _until(lambda: engine.relay.target_engine_id == _FakeRelay.ENGINE_ID)
    assert engine.event_topic == relay.event_topic


async def test_rules_still_intercept_verbs_while_relaying(engine: mock.MockEngine, relay: _FakeRelay) -> None:
    await _relay_to(engine, relay, engine_id=_FakeRelay.ENGINE_ID)
    engine.rules[Verb.LIST_WORKFLOWS].mode = "failure"
    host = await _Host.open(engine.port)
    host.subscribe(REPLY_TOPIC)
    frame = await host.reply(host.request(Verb.LIST_WORKFLOWS))
    assert frame["payload"]["result_type"] == "NukeListWorkflowsResultFailure"
    assert not [f for f in relay.seen if f.get("payload", {}).get("request_type") == Verb.LIST_WORKFLOWS]
    host.close()


async def test_relay_frames_without_a_type_reach_the_host_in_direct_framing(
    engine: mock.MockEngine, relay: _FakeRelay
) -> None:
    relay.omit_type = True
    await _relay_to(engine, relay, engine_id=_FakeRelay.ENGINE_ID)
    host = await _Host.open(engine.port)
    host.subscribe(REPLY_TOPIC)
    frame = await host.reply(host.request(Verb.GET_CURRENT_PROJECT))
    assert frame["type"] == "success_result"
    host.close()


def test_api_key_comes_from_the_environment_before_any_env_file(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("GTN_ENGINE_CONFIG_DIR", str(tmp_path / "config"))
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / ".env").write_text("GT_CLOUD_API_KEY=from-global\n")
    explicit = tmp_path / "explicit.env"
    explicit.write_text('export GT_CLOUD_API_KEY="from-explicit"  \n')

    monkeypatch.setenv("GT_CLOUD_API_KEY", "from-env")
    assert mock.resolve_api_key(explicit) == mock.Credential("from-env", "the environment")
    monkeypatch.delenv("GT_CLOUD_API_KEY")
    assert mock.resolve_api_key(explicit) == mock.Credential("from-explicit", str(explicit))
    credential = mock.resolve_api_key()
    assert credential is not None
    assert credential.key == "from-global"
    (tmp_path / "config" / ".env").write_text("# GT_CLOUD_API_KEY=commented\nOTHER=1\n")
    assert mock.resolve_api_key() is None
    # The QA repo is on GitHub, so a .env inside it is never a key source: only the engine's own files are.
    assert [path for _, path in mock.key_sources()] == [tmp_path / "config" / ".env"]


class _CloudHost:
    """A Nuke-side client that reaches engines only through Griptape Cloud, the way the shipping one does."""

    def __init__(self, ws: mock.WebSocket) -> None:
        self.ws = ws
        self.reply_topic = f"engines/{os.urandom(8).hex()}/response"
        self.events: list[tuple[str, dict[str, Any]]] = []
        self._seq = 0

    @classmethod
    async def open(cls, relay: _FakeRelay) -> _CloudHost:
        url = f"ws://127.0.0.1:{relay.port}/ws/engines/events?version=v2"
        host = cls(await mock.open_websocket(url, {"Authorization": f"Bearer {_FakeRelay.KEY}"}))
        host.subscribe(host.reply_topic)
        return host

    def subscribe(self, topic: str) -> None:
        self.ws.send_text(json.dumps({"type": "subscribe", "topic": topic, "payload": {}}))

    def request(self, topic: str, verb: str, body: dict[str, Any] | None = None) -> str:
        self._seq += 1
        request_id = f"cloud-{self._seq}"
        payload = {
            "event_type": "EventRequest",
            "request_type": verb,
            "request": body or {},
            "request_id": request_id,
            "response_topic": self.reply_topic,
        }
        self.ws.send_text(json.dumps({"type": "EventRequest", "payload": payload, "topic": topic}))
        return request_id

    async def frame(self, timeout: float = 2.0) -> dict[str, Any]:
        text = await asyncio.wait_for(self.ws.recv(), timeout)
        assert text is not None
        return json.loads(text)

    async def reply(self, request_id: str, timeout: float = 2.0) -> dict[str, Any]:
        loop = asyncio.get_running_loop()
        deadline = loop.time() + timeout
        while True:
            frame = await self.frame(max(deadline - loop.time(), 0.01))
            payload = frame.get("payload") or {}
            if frame.get("type") == "app_event":
                self.events.append((payload["payload_type"], payload["payload"]))
            elif payload.get("request_id") == request_id and payload.get("event_type", "").startswith("EventResult"):
                return frame

    async def heartbeat(self, wait_s: float = 0.4) -> list[dict[str, Any]]:
        request_id = self.request("request", "EngineHeartbeatRequest", {"heartbeat_id": "hb-1"})
        results: list[dict[str, Any]] = []
        loop = asyncio.get_running_loop()
        deadline = loop.time() + wait_s
        while (left := deadline - loop.time()) > 0:
            try:
                frame = await self.frame(left)
            except asyncio.TimeoutError:
                break
            payload = frame.get("payload") or {}
            if payload.get("request_id") == request_id and payload.get("event_type") == "EventResultSuccess":
                results.append(payload["result"])
        return results

    async def until_event(self, payload_type: str, timeout: float = 3.0) -> dict[str, Any]:
        for kind, payload in self.events:
            if kind == payload_type:
                return payload
        loop = asyncio.get_running_loop()
        deadline = loop.time() + timeout
        while True:
            frame = await self.frame(max(deadline - loop.time(), 0.01))
            if frame.get("type") == "app_event":
                payload = frame["payload"]
                self.events.append((payload["payload_type"], payload["payload"]))
                if payload["payload_type"] == payload_type:
                    return payload["payload"]

    async def connect(self, engine: mock.MockEngine, relay: _FakeRelay) -> dict[str, Any]:
        frame = await self.reply(self.request(_mine(engine), Verb.CONNECT, {"client_name": "Nuke 16 cloud"}))
        topic = frame["payload"]["result"]["event_topic"]
        self.subscribe(topic)
        await _until(lambda: topic in relay.subs)
        return frame


def _mine(engine: mock.MockEngine) -> str:
    return f"engines/{engine.identity.engine_id}/request"


async def _listed(engine: mock.MockEngine, relay: _FakeRelay, *, forward: bool = False, engine_id: str = "") -> None:
    engine.relay.discover_wait_s = 0.2
    engine.registry.base_url = f"http://127.0.0.1:{relay.port}"
    engine.relay.configure(
        credential=mock.Credential(_FakeRelay.KEY, "a test .env"),
        url=f"ws://127.0.0.1:{relay.port}/ws/engines/events?version=v2",
        engine_id=engine_id,
    )
    engine.relay.list_on_cloud(True)
    if forward:
        engine.relay.enable(True)
    await _until(lambda: _mine(engine) in relay.subs and "request" in relay.subs)


async def test_listed_mock_answers_discovery_beside_the_real_engine(engine: mock.MockEngine, relay: _FakeRelay) -> None:
    await _listed(engine, relay)
    await _until(lambda: bool(engine.relay.heartbeat_template))
    host = await _CloudHost.open(relay)
    results = {r["engine_id"]: r for r in await host.heartbeat()}
    assert set(results) == {_FakeRelay.ENGINE_ID, engine.identity.engine_id}
    mine = results[engine.identity.engine_id]
    assert mine["engine_name"].startswith("Nuke host API mock")
    assert mine["user"] == _FakeRelay.USER
    assert mine["engine_version"] == "0.107.0"
    if app_events is not None:
        assert _fields(app_events.EngineHeartbeatResultSuccess) - _RESULT_FRAMEWORK_FIELDS <= set(mine)
    host.ws.close()


async def test_cloud_host_runs_a_simulated_workflow_through_the_relay(
    engine: mock.MockEngine, relay: _FakeRelay
) -> None:
    await _listed(engine, relay)
    host = await _CloudHost.open(relay)
    connected = await host.connect(engine, relay)
    assert connected["payload"]["result"]["event_topic"] == engine.identity.event_topic
    await host.reply(host.request(_mine(engine), Verb.LOAD_WORKFLOW, {"workflow_id": "nuke_api_smoke"}))
    await host.reply(host.request(_mine(engine), Verb.EXECUTE_WORKFLOW))
    verdict = await host.until_event(Notification.EXECUTION_STATE)
    assert verdict["state"] == ExecutionState.SUCCEEDED
    (cloud,) = [c for c in engine.connections.values() if c.cloud]
    assert cloud.client_name == "Nuke 16 cloud"
    assert cloud.path == host.reply_topic
    host.ws.close()


async def test_panel_events_and_rules_reach_a_cloud_host(engine: mock.MockEngine, relay: _FakeRelay) -> None:
    await _listed(engine, relay)
    host = await _CloudHost.open(relay)
    await host.connect(engine, relay)
    state = {"node_name": "Agent", "state": "queued", "detail": ""}
    await engine.handle_panel({"op": "notify", "payload_type": Notification.NODE_STATE, "payload": state})
    assert await host.until_event(Notification.NODE_STATE) == state
    engine.rules[Verb.LIST_WORKFLOWS].mode = "failure"
    frame = await host.reply(host.request(_mine(engine), Verb.LIST_WORKFLOWS))
    assert frame["payload"]["result_type"] == "NukeListWorkflowsResultFailure"
    host.ws.close()


async def test_cloud_host_reaches_the_real_engine_through_the_mock(engine: mock.MockEngine, relay: _FakeRelay) -> None:
    await _listed(engine, relay, forward=True, engine_id=_FakeRelay.ENGINE_ID)
    host = await _CloudHost.open(relay)
    connected = await host.connect(engine, relay)
    payload = connected["payload"]
    assert payload["result"]["event_topic"] == engine.identity.event_topic
    assert payload["engine_id"] == engine.identity.engine_id
    forwarded = [f for f in relay.seen if f["topic"] == f"engines/{_FakeRelay.ENGINE_ID}/request"]
    assert forwarded[0]["payload"]["request_type"] == Verb.CONNECT
    await _until(lambda: relay.event_topic in relay.subs)

    await host.reply(host.request(_mine(engine), Verb.EXECUTE_WORKFLOW))
    verdict = await host.until_event(Notification.EXECUTION_STATE)
    assert verdict["state"] == ExecutionState.SUCCEEDED
    host.ws.close()


async def test_simulation_keeps_the_real_engines_events_away_from_cloud_hosts(
    engine: mock.MockEngine, relay: _FakeRelay
) -> None:
    await _listed(engine, relay, engine_id=_FakeRelay.ENGINE_ID)
    await _until(lambda: relay.event_topic in relay.subs)
    host = await _CloudHost.open(relay)
    await host.connect(engine, relay)
    state = {"state": ExecutionState.FAILED, "terminal_node": "", "detail": "real engine"}
    relay.publish(relay.event_topic, mock.app_event_frame(relay.event_topic, Notification.EXECUTION_STATE, state))
    with pytest.raises(asyncio.TimeoutError):
        await host.until_event(Notification.EXECUTION_STATE, timeout=0.3)
    host.ws.close()


async def test_listed_mock_joins_the_engine_list_and_leaves_it_on_stop(
    engine: mock.MockEngine, relay: _FakeRelay
) -> None:
    await _listed(engine, relay)
    mine = engine.identity.engine_id
    await _until(lambda: mine in relay.registry, timeout=8)
    record = relay.registry[mine]
    assert record["engine_name"].startswith("Nuke host API mock")
    assert record["engine_version"] == "0.107.0"
    assert {t["kind"] for t in record["transports"]} == {"websocket_api", "websocket_direct"}
    await _until(lambda: any(e["mine"] for e in engine.registry.listing))
    assert engine.registry.refresh_s == 10.0
    await engine.relay.stop()
    assert mine not in relay.registry


async def test_unlisting_removes_the_mock_from_the_engine_list(engine: mock.MockEngine, relay: _FakeRelay) -> None:
    await _listed(engine, relay)
    await _until(lambda: engine.identity.engine_id in relay.registry, timeout=8)
    await engine.handle_panel({"op": "cloud_list", "on": False})
    await _until(lambda: engine.registry.status == "off")
    assert engine.identity.engine_id not in relay.registry


def _pushes_since(engine: mock.MockEngine, seq: int) -> list[dict[str, Any]]:
    return [e for e in engine.log if e["seq"] > seq and e["dir"] == "out" and e["kind"] == "event"]


async def test_pushes_reach_a_cloud_host_once_while_forwarding(engine: mock.MockEngine, relay: _FakeRelay) -> None:
    await _listed(engine, relay, forward=True, engine_id=_FakeRelay.ENGINE_ID)
    host = await _CloudHost.open(relay)
    await host.connect(engine, relay)
    (cloud,) = [c for c in engine.connections.values() if c.cloud]
    mark = engine.log[-1]["seq"]

    state = {"node_name": "Agent", "state": "running", "detail": ""}
    await engine.handle_panel(
        {"op": "notify", "payload_type": Notification.NODE_STATE, "payload": state, "topic": None}
    )
    assert await host.until_event(Notification.NODE_STATE) == state
    await engine.play("happy_run", step_ms=0)
    await host.until_event(Notification.EXECUTION_STATE)

    pushed = _pushes_since(engine, mark)
    assert pushed
    assert all(e["topic"] == engine.identity.event_topic for e in pushed)
    assert all(e["delivered"] == [cloud.id] for e in pushed)
    assert not [e for e in pushed if "No connection is subscribed" in e["note"]]
    host.ws.close()


async def test_pushes_reach_a_local_host_on_the_real_engines_topic(engine: mock.MockEngine, relay: _FakeRelay) -> None:
    await _relay_to(engine, relay, engine_id=_FakeRelay.ENGINE_ID)
    host = await _Host.open(engine.port)
    await host.connect()
    await _until(lambda: any(relay.event_topic in c.subscriptions for c in engine.connections.values()))
    state = {"node_name": "Agent", "state": "resolved", "detail": ""}
    await engine.handle_panel({"op": "notify", "payload_type": Notification.NODE_STATE, "payload": state})
    assert await host.until_event(Notification.NODE_STATE) == state
    assert engine.live_event_topics() == [relay.event_topic]
    host.close()


async def _unresponsive(engine: mock.MockEngine, **config: Any) -> None:
    await engine.handle_panel({"op": "freeze_config", **config})
    await engine.handle_panel({"op": "freeze_now"})
    assert engine.freeze.active


async def _silent(host: _Host, request_id: str, wait_s: float = 0.3) -> None:
    with pytest.raises(asyncio.TimeoutError):
        await host.reply(request_id, timeout=wait_s)


async def test_armed_engine_goes_silent_once_execute_is_answered(engine: mock.MockEngine) -> None:
    engine.sim.step_ms = 30
    host = await _Host.open(engine.port)
    await host.connect()
    await host.reply(host.request(Verb.LOAD_WORKFLOW, {"workflow_id": "nuke_api_smoke"}))
    await engine.handle_panel({"op": "freeze_config", "mode": "silent", "backlog": "drop"})
    await engine.handle_panel({"op": "freeze_arm", "on": True})

    started = await host.reply(host.request(Verb.EXECUTE_WORKFLOW))
    assert started["type"] == "success_result"
    await _until(lambda: engine.freeze.active)
    assert not engine.freeze.armed
    await _silent(host, host.request(Verb.GET_EXECUTION_STATE))
    await _until(lambda: not engine.sim.running)
    assert not host.events, "nothing from the run may reach the host after Execute is answered"
    assert engine.freeze.dropped_frames > 0
    assert engine.freeze.dropped_requests == 1

    host.send({"type": "ping", "id": "still-there"})
    assert await host.frame() == {"type": "pong", "id": "still-there"}

    await engine.handle_panel({"op": "recover"})
    state = await host.reply(host.request(Verb.GET_EXECUTION_STATE))
    assert state["payload"]["result"]["running"] is False
    assert not host.events, "a dropped backlog stays dropped"
    host.close()


async def test_armed_engine_waits_for_an_execute_that_starts(engine: mock.MockEngine) -> None:
    host = await _Host.open(engine.port)
    await host.connect()
    await engine.handle_panel({"op": "freeze_arm", "on": True})
    refused = await host.reply(host.request(Verb.EXECUTE_WORKFLOW, {"workflow_id": "not-loaded"}))
    assert refused["type"] == "failure_result"
    await asyncio.sleep(0.05)
    assert engine.freeze.armed
    assert not engine.freeze.active
    host.close()


async def test_held_backlog_reaches_the_host_in_order_on_recovery(engine: mock.MockEngine) -> None:
    host = await _Host.open(engine.port)
    await host.connect()
    await host.reply(host.request(Verb.LOAD_WORKFLOW, {"workflow_id": "nuke_api_smoke"}))
    await engine.handle_panel({"op": "freeze_config", "backlog": "hold", "arm_delay_ms": 0})
    await engine.handle_panel({"op": "freeze_arm", "on": True})
    await host.reply(host.request(Verb.EXECUTE_WORKFLOW))
    await _until(lambda: engine.freeze.active)
    request_id = host.request(Verb.GET_EXECUTION_STATE)
    await _silent(host, request_id)
    await _until(lambda: not engine.sim.running)
    assert len(engine.freeze.requests) == 1

    await engine.handle_panel({"op": "recover"})
    late = await host.reply(request_id)
    assert late["payload"]["result"]["running"] is False
    kinds = [kind for kind, _ in host.events]
    assert kinds[0] == Notification.EXECUTION_NODES
    assert Notification.EXECUTION_STATE in kinds, "the stale run events arrive before the late reply"
    assert not engine.freeze.frames
    host.close()


async def test_panel_sends_still_reach_the_host_while_unresponsive(engine: mock.MockEngine) -> None:
    host = await _Host.open(engine.port)
    await host.connect()
    topic = engine.identity.event_topic
    await _until(lambda: any(topic in c.subscriptions for c in engine.connections.values()))
    await _unresponsive(engine)
    state = {"node_name": "Agent", "state": "running", "detail": ""}
    await engine.handle_panel({"op": "notify", "payload_type": Notification.NODE_STATE, "payload": state})
    assert await host.until_event(Notification.NODE_STATE, timeout=1) == state
    await engine.handle_panel({"op": "set_rule", "verb": Verb.LIST_PROJECTS, "mode": "hold"})
    await engine.handle_panel({"op": "recover"})
    request_id = host.request(Verb.LIST_PROJECTS)
    await _until(lambda: bool(engine.held))
    await _unresponsive(engine)
    (hold_id,) = engine.held
    await engine.handle_panel({"op": "reply_held", "hold_id": hold_id, "kind": "success", "body": {"projects": []}})
    assert (await host.reply(request_id))["type"] == "success_result"
    host.close()


async def test_unresponsive_engine_recovers_by_itself_after_the_set_time(engine: mock.MockEngine) -> None:
    host = await _Host.open(engine.port)
    await host.connect()
    await _unresponsive(engine, recover_after_s=0.2, backlog="hold")
    request_id = host.request(Verb.LIST_PROJECTS)
    late = await host.reply(request_id, timeout=2)
    assert late["payload"]["result_type"] == "NukeListProjectsResultSuccess"
    assert not engine.freeze.active
    host.close()


async def test_heartbeats_answer_only_when_the_mode_keeps_them(engine: mock.MockEngine, relay: _FakeRelay) -> None:
    await _listed(engine, relay)
    await _until(lambda: bool(engine.relay.heartbeat_template))
    host = await _CloudHost.open(relay)
    mine = engine.identity.engine_id

    await _unresponsive(engine, mode="silent")
    assert {r["engine_id"] for r in await host.heartbeat()} == {_FakeRelay.ENGINE_ID}
    assert engine.freeze.unanswered_heartbeats == 1
    await engine.handle_panel({"op": "recover"})

    await _unresponsive(engine, mode="keep_heartbeats")
    assert mine in {r["engine_id"] for r in await host.heartbeat()}
    with pytest.raises(asyncio.TimeoutError):
        await host.reply(host.request(_mine(engine), Verb.LIST_WORKFLOWS), timeout=0.3)
    host.ws.close()


async def test_vanishing_leaves_the_engine_list_until_recovery(engine: mock.MockEngine, relay: _FakeRelay) -> None:
    await _listed(engine, relay)
    mine = engine.identity.engine_id
    await _until(lambda: mine in relay.registry, timeout=8)
    await _unresponsive(engine, mode="vanish")
    await _until(lambda: mine not in relay.registry)
    await engine.handle_panel({"op": "recover"})
    await _until(lambda: mine in relay.registry, timeout=8)


async def test_unresponsive_relay_withholds_the_real_engine_until_recovery(
    engine: mock.MockEngine, relay: _FakeRelay
) -> None:
    await _relay_to(engine, relay, engine_id=_FakeRelay.ENGINE_ID)
    host = await _Host.open(engine.port)
    await host.connect()
    await _until(lambda: any(relay.event_topic in c.subscriptions for c in engine.connections.values()))
    await _unresponsive(engine, backlog="hold")

    state = {"state": ExecutionState.SUCCEEDED, "terminal_node": "End Flow", "detail": "real engine"}
    relay.publish(relay.event_topic, mock.app_event_frame(relay.event_topic, Notification.EXECUTION_STATE, state))
    request_id = host.request(Verb.LIST_WORKFLOWS)
    await _silent(host, request_id)
    assert not host.events
    assert not [f for f in relay.seen if (f.get("payload") or {}).get("request_type") == Verb.LIST_WORKFLOWS]

    await engine.handle_panel({"op": "recover"})
    assert await host.until_event(Notification.EXECUTION_STATE, timeout=2) == state
    assert (await host.reply(request_id))["type"] == "success_result"
    host.close()


async def test_execute_refused_scenario_fails_only_the_next_execute(engine: mock.MockEngine) -> None:
    host = await _Host.open(engine.port)
    await host.connect()
    await host.reply(host.request(Verb.LOAD_WORKFLOW, {"workflow_id": "nuke_api_smoke"}))
    await engine.play("execute_refused", step_ms=0)
    assert engine.snapshot()["armed_failures"] == [Verb.EXECUTE_WORKFLOW]

    refused = await host.reply(host.request(Verb.EXECUTE_WORKFLOW))
    assert refused["type"] == "failure_result"
    assert refused["payload"]["event_type"] == "EventResultFailure"
    assert refused["payload"]["result_type"] == "NukeExecuteWorkflowResultFailure"
    assert refused["payload"]["result"]["exception"]["type"].startswith("builtins.")
    assert not engine.sim.running
    assert engine.armed_failures == {}

    started = await host.reply(host.request(Verb.EXECUTE_WORKFLOW))
    assert started["type"] == "success_result"
    await host.until_event(Notification.EXECUTION_STATE)
    host.close()


async def test_execute_refused_scenario_keeps_the_request_from_the_real_engine(
    engine: mock.MockEngine, relay: _FakeRelay
) -> None:
    await _relay_to(engine, relay, engine_id=_FakeRelay.ENGINE_ID)
    host = await _Host.open(engine.port)
    await host.connect()
    await engine.handle_panel({"op": "scenario", "id": "execute_refused", "step_ms": 0})
    await _until(lambda: bool(engine.armed_failures))
    refused = await host.reply(host.request(Verb.EXECUTE_WORKFLOW))
    assert refused["payload"]["event_type"] == "EventResultFailure"
    assert not [f for f in relay.seen if (f.get("payload") or {}).get("request_type") == Verb.EXECUTE_WORKFLOW]
    host.close()


async def test_an_armed_failure_can_be_disarmed(engine: mock.MockEngine) -> None:
    await engine.play("execute_refused", step_ms=0)
    await engine.handle_panel({"op": "disarm_failure", "verb": Verb.EXECUTE_WORKFLOW})
    assert engine.armed_failures == {}


async def test_ping_answers_until_the_engine_goes_unresponsive(engine: mock.MockEngine) -> None:
    host = await _Host.open(engine.port)
    await host.connect()
    alive = await host.reply(host.request(Verb.PING))
    assert alive["payload"]["result_type"] == "NukePingResultSuccess"
    assert alive["payload"]["result"]["result_details"]["result_details"][0]["message"] == "Engine is alive."
    await _unresponsive(engine)
    await _silent(host, host.request(Verb.PING))
    host.close()


async def test_templates_only_lists_library_workflows(engine: mock.MockEngine) -> None:
    host = await _Host.open(engine.port)
    await host.connect()
    every = await host.reply(host.request(Verb.LIST_WORKFLOWS, {"runnable_only": False}))
    entries = {w["id"]: w for w in every["payload"]["result"]["workflows"]}
    assert entries["smoke_template"]["template"] is True
    assert entries["smoke_template"]["library_provided"] is True
    assert entries["nuke_api_smoke"]["template"] is False
    templates = await host.reply(host.request(Verb.LIST_WORKFLOWS, {"templates_only": True}))
    assert [w["id"] for w in templates["payload"]["result"]["workflows"]] == ["smoke_template"]
    host.close()


async def test_a_claim_refusal_says_whether_a_run_is_going(engine: mock.MockEngine) -> None:
    engine.sim.run_plan = "hang"
    first = await _Host.open(engine.port)
    await first.connect("Nuke first")
    await first.reply(first.request(Verb.LOAD_WORKFLOW, {"workflow_id": "plate_cleanup"}))
    await first.reply(first.request(Verb.EXECUTE_WORKFLOW))
    second = await _Host.open(engine.port)
    refused = await second.connect("Nuke second")
    result = refused["payload"]["result"]
    assert refused["type"] == "failure_result"
    assert (result["running"], result["workflow_id"]) == (True, "plate_cleanup")
    assert "A workflow (plate_cleanup) is running now." in result["result_details"]["result_details"][0]["message"]
    first.close()
    second.close()


async def test_current_project_carries_its_id(engine: mock.MockEngine) -> None:
    host = await _Host.open(engine.port)
    await host.connect()
    current = await host.reply(host.request(Verb.GET_CURRENT_PROJECT))
    assert current["payload"]["result"]["project_id"] == engine.sim.current_project
    host.close()


async def test_described_parameters_carry_defaults_and_file_formats(engine: mock.MockEngine) -> None:
    host = await _Host.open(engine.port)
    await host.connect()
    described = await host.reply(host.request(Verb.DESCRIBE_WORKFLOW, {"workflow_id": "plate_cleanup"}))
    inputs = {p["parameter"]: p for p in described["payload"]["result"]["inputs"]}
    assert inputs["plate"]["file_format"] == "image"
    assert inputs["mode"]["default_value"] == "inpaint"
    assert inputs["prompt"]["default_value"] is None
    host.close()
