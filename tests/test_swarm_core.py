"""Unit tests for Hermes Swarm core engine, storage, settings, subagent bridge, tools, and CLI."""

from __future__ import annotations

import contextvars
import json
import os
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from swarm_core.cli import slash_handler
from swarm_core.engine import SwarmEngine, extract_mentions, validate_worker_name
from swarm_core.roles import default_settings, find_role
from swarm_core.storage import SwarmStore
from swarm_core import tools as swarm_tools


_FAKE_PARENT_CV: contextvars.ContextVar[str | None] = contextvars.ContextVar("fake_parent_session", default=None)


class _FakeHandle:
    def __init__(self, subagent_id: str, provider: str | None, model: str | None, parent_session_id: str | None = None):
        self.subagent_id = subagent_id
        self.provider = provider
        self.model = model
        self.parent_session_id = parent_session_id

    def to_dict(self):
        return {"subagent_id": self.subagent_id, "provider": self.provider, "model": self.model}


class _FakeLifecycle:
    """Deterministic stand-in for Hermes SubagentLifecycleService, enforcing ContextVar parent check."""

    def __init__(self, *, hold_event: threading.Event | None = None, fail: bool = False, enforce_context: bool = False):
        self.launched: list[dict] = []
        self.steered: list[tuple[str, str]] = []
        self.cancelled: list[tuple[str, str]] = []
        self.hold_event = hold_event
        self.fail = fail
        self.enforce_context = enforce_context
        self._counter = 0

    def _check_parent(self, handle) -> bool:
        if not self.enforce_context:
            return True
        return _FAKE_PARENT_CV.get() == handle.parent_session_id

    def launch(self, req: dict):
        self._counter += 1
        self.launched.append(dict(req))
        return _FakeHandle(f"sub-{self._counter}", req.get("provider"), req.get("model"), _FAKE_PARENT_CV.get())

    def wait(self, handle):
        if not self._check_parent(handle):
            return SimpleNamespace(completed=True, diagnostic="UNKNOWN_HANDLE")
        if self.hold_event is not None:
            self.hold_event.wait(timeout=3.0)
        return SimpleNamespace(completed=True, diagnostic=None)

    def result(self, handle):
        if not self._check_parent(handle):
            return SimpleNamespace(
                terminal_state=SimpleNamespace(value="UNKNOWN"),
                summary=None,
                error_message=None,
                error_classification="UNKNOWN_HANDLE",
                usage_metadata={},
                tool_execution_summary={},
            )
        if self.fail:
            return SimpleNamespace(
                terminal_state=SimpleNamespace(value="FAILED"),
                summary=None,
                error_message="Simulated rate limit",
                error_classification="FAILED",
                usage_metadata={"api_calls": 1},
                tool_execution_summary={"duration_seconds": 0.2},
            )
        return SimpleNamespace(
            terminal_state=SimpleNamespace(value="SUCCEEDED"),
            summary=f"Completed work for {handle.subagent_id}",
            error_message=None,
            error_classification=None,
            usage_metadata={"api_calls": 3},
            tool_execution_summary={"duration_seconds": 1.4},
        )

    def steer(self, handle, text: str) -> bool:
        if not self._check_parent(handle):
            return False
        self.steered.append((handle.subagent_id, text))
        return True

    def cancel(self, handle, *, reason: str):
        if not self._check_parent(handle):
            return SimpleNamespace(accepted=False)
        self.cancelled.append((handle.subagent_id, reason))
        if self.hold_event is not None:
            self.hold_event.set()
        return SimpleNamespace(accepted=True)


class SwarmCoreTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmpdir = tempfile.TemporaryDirectory()
        self.data_dir = Path(self.tmpdir.name)
        os.environ["HERMES_SWARM_DATA_DIR"] = str(self.data_dir)
        self.store = SwarmStore(self.data_dir)
        self.engine = SwarmEngine(self.store)

    def tearDown(self) -> None:
        os.environ.pop("HERMES_SWARM_DATA_DIR", None)
        self.tmpdir.cleanup()

    def test_worker_name_and_mentions(self):
        self.assertEqual(validate_worker_name("Parser_1"), "parser_1")
        with self.assertRaises(ValueError):
            validate_worker_name("coordinator")
        with self.assertRaises(ValueError):
            validate_worker_name("all")
        with self.assertRaises(ValueError):
            validate_worker_name("bad name!")
        self.assertEqual(extract_mentions("@parser check #3 with @verifier and @#ui"), ["parser", "verifier", "#ui"])

    def test_settings_role_model_routing_and_custom_role(self):
        s = default_settings()
        s["roles"].append({
            "id": "security",
            "label": "Security Auditor",
            "provider": "anthropic",
            "model": "claude-opus-4",
            "toolset_preset": "research",
            "instructions": "Audit auth boundaries.",
        })
        saved = self.engine.update_settings(s)
        sec = find_role(saved, "security")
        self.assertEqual(sec["provider"], "anthropic")
        self.assertEqual(sec["model"], "claude-opus-4")
        self.assertFalse(sec["builtin"])

        # Sync model catalog and verify credential-free fields survive
        self.engine.sync_models({
            "provider": "openrouter",
            "model": "google/gemini-2.5-pro",
            "providers": [
                {
                    "slug": "openrouter",
                    "name": "OpenRouter",
                    "authenticated": True,
                    "is_current": True,
                    "api_key": "SHOULD_BE_STRIPPED",
                    "models": ["google/gemini-2.5-pro", {"id": "anthropic/claude-sonnet-4", "featured": True}],
                }
            ],
        })
        raw_cache = json.loads(self.store.model_cache_path.read_text(encoding="utf-8"))
        self.assertNotIn("SHOULD_BE_STRIPPED", json.dumps(raw_cache))
        models = self.engine.get_models()
        self.assertTrue(any(p["slug"] == "openrouter" for p in models["providers"]))

    def test_subagent_launch_steer_switch_and_auto_done(self):
        hold = threading.Event()
        lifecycle = _FakeLifecycle(hold_event=hold, enforce_context=True)
        self.engine.bind_context(SimpleNamespace(subagent_lifecycle=lifecycle, session_cwd=lambda: "/tmp/demo"))

        # Configure builder role to use a specific provider/model
        s = self.engine.get_settings()
        for r in s["roles"]:
            if r["id"] == "builder":
                r["provider"] = "openai-codex"
                r["model"] = "gpt-5.4"
        self.engine.update_settings(s)

        swarm = self.engine.create_swarm("Refactor parser", goal_line="Split lexer and parser cleanly")
        sid = swarm["id"]

        # Simulate Hermes binding _ACTIVE_PARENT_AGENT only during the launch tool call,
        # then resetting it after the tool returns (while watcher/steer run on other threads!).
        tok = _FAKE_PARENT_CV.set("parent-sess-42")
        try:
            res = self.engine.add_worker(
                sid,
                name="parser",
                role="builder",
                piece="Own src/parser.py",
                brief="Fix all three failing parser tests.",
                launch=True,
            )
        finally:
            _FAKE_PARENT_CV.reset(tok)
        self.assertTrue(res["execution"]["launched"])
        self.assertEqual(lifecycle.launched[0]["provider"], "openai-codex")
        self.assertEqual(lifecycle.launched[0]["model"], "gpt-5.4")

        # Steer from a completely unbound context (simulating a FastAPI HTTP thread!)
        post = self.engine.post_board_message(sid, author="user", body="@parser prioritize test_nested first")
        self.assertEqual(post["steered_count"], 1)
        self.assertEqual(len(lifecycle.steered), 1)
        self.assertIn("prioritize test_nested", lifecycle.steered[0][1])

        # Release worker to finish and wait briefly for watcher thread (which must still see parent-sess-42!)
        hold.set()
        for _ in range(40):
            snap = self.engine.get_swarm_snapshot(sid)
            w = snap["workers"][0]
            if w["status"] == "done":
                break
            time.sleep(0.05)

        snap = self.engine.get_swarm_snapshot(sid)
        w = snap["workers"][0]
        self.assertEqual(w["status"], "done")
        self.assertEqual(w["api_calls"], 3)
        self.assertIn("Completed work", w["summary"])
        # Auto-posted [done] message should be on the board
        self.assertTrue(any(m["is_done"] and m["author"] == "parser" for m in snap["messages"]))

        # Switch worker model live & verify target_label stays in sync
        sw = self.engine.switch_worker_model(sid, "parser", provider="anthropic", model="claude-sonnet-4")
        self.assertEqual(sw["worker"]["provider"], "anthropic")
        self.assertEqual(sw["worker"]["model"], "claude-sonnet-4")
        self.assertEqual(sw["worker"]["target_label"], "anthropic/claude-sonnet-4")

        # Kill worker
        killed = self.engine.kill_worker(sid, "parser", reason="Task complete")
        self.assertTrue(killed["killed"])
        self.assertEqual(killed["worker"]["status"], "killed")

    def test_tools_and_slash_command(self):
        # Reset singleton so tools use this test's HERMES_SWARM_DATA_DIR
        from swarm_core import engine as eng_mod

        eng_mod._ENGINE = self.engine
        created = json.loads(swarm_tools.HANDLERS["swarm_create"]({"title": "Ship v2 API", "goal_line": "Build & verify"}))
        self.assertTrue(created["ok"])
        sid = created["swarm_id"]

        added = json.loads(swarm_tools.HANDLERS["swarm_add_worker"]({
            "swarm_id": sid,
            "name": "verifier",
            "role": "verifier",
            "piece": "Run integration suite",
            "brief": "Verify all endpoints pass.",
            "launch": False,
        }))
        self.assertTrue(added["ok"])

        status = json.loads(swarm_tools.HANDLERS["swarm_status"]({"swarm_id": sid}))
        self.assertEqual(len(status["workers"]), 1)

        slash_out = slash_handler("status")
        self.assertIn("Ship v2 API", slash_out)
        self.assertIn("@verifier", slash_out)

        roles_out = slash_handler("roles")
        self.assertIn("Builder / Coder", roles_out)

    def test_templates_and_markdown_export(self):
        snap = self.engine.create_swarm(
            "Launch feature X",
            goal_line="End-to-end build & test",
            template_id="feature-build",
        )
        names = [w["name"] for w in snap["workers"]]
        self.assertEqual(names, ["architect", "core", "surface", "verifier"])
        self.engine.post_board_message(snap["id"], author="verifier", body="@coordinator [done] All tests green")
        md = self.engine.export_swarm_markdown(snap["id"])
        self.assertIn("# Swarm Report: Launch feature X", md)
        self.assertIn("@architect", md)
        self.assertIn("@verifier", md)
        self.assertIn("All tests green", md)

        attached = self.engine.attach_coordinator_session(snap["id"], "local-sess-123")
        self.assertEqual(attached["coordinator"]["session_id"], "local-sess-123")

    def test_hybrid_profile_external_targets_and_progress_reel(self):
        # Configure a profile role and an external custom-command role (using python3 echo as safe test CLI)
        s = self.engine.get_settings()
        s["roles"].append({
            "id": "profile-coder",
            "label": "Coder Profile",
            "target_type": "profile",
            "target_profile": "coder",
            "accessory": "wrench",
        })
        s["roles"].append({
            "id": "ext-echo",
            "label": "External Test Runner",
            "target_type": "external",
            "external_adapter": "custom",
            "external_command": f"{sys.executable} -c \"import sys; print('EXT_OK:' + sys.argv[1][:24])\" {{prompt}}",
            "accessory": "terminal",
        })
        saved = self.engine.update_settings(s)
        self.assertEqual(find_role(saved, "profile-coder")["target_type"], "profile")
        self.assertEqual(find_role(saved, "ext-echo")["target_type"], "external")

        # Launch the external CLI worker and verify it executes and auto-posts [done]
        swarm = self.engine.create_swarm("Hybrid & Reel Test", goal_line="Verify external CLI + screenshots")
        sid = swarm["id"]
        res = self.engine.add_worker(
            sid,
            name="extbot",
            role="ext-echo",
            piece="Run external smoke",
            brief="Verify external runner works.",
            launch=True,
        )
        self.assertTrue(res["execution"]["launched"])
        for _ in range(60):
            snap = self.engine.get_swarm_snapshot(sid)
            if snap["workers"][0]["status"] == "done":
                break
            time.sleep(0.05)
        snap = self.engine.get_swarm_snapshot(sid)
        w = snap["workers"][0]
        self.assertEqual(w["status"], "done")
        self.assertEqual(w["target_type"], "external")
        self.assertIn("EXT_OK:", w["summary"])

        # Screenshot Progress Reel: create a real tiny 1x1 PNG and test auto-extraction from board post!
        png_bytes = (
            b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
            b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc\xf8\xcf\xc0\x00\x00\x03\x01\x01\x00"
            b"\x18\xdd\x8d\xb0\x00\x00\x00\x00IEND\xaeB`\x82"
        )
        img_path = self.data_dir / "step1.png"
        img_path.write_bytes(png_bytes)
        self.engine.post_board_message(
            sid,
            author="extbot",
            body=f"@coordinator Updated layout\nScreenshot: {img_path} | Header aligned cleanly",
        )
        frames = self.engine.get_reel_frames(sid, include_data_urls=True)
        self.assertEqual(len(frames), 1)
        self.assertEqual(frames[0]["caption"], "Header aligned cleanly")
        self.assertTrue(frames[0]["data_url"].startswith("data:image/png;base64,"))

        # Follow-up turn on an external CLI worker must re-dispatch via CLI (not subagent)
        # AND wait_for_board must receive the auto-posted [done] without racing to empty all_idle!
        head_before = self.engine.get_swarm_snapshot(sid)["head_seq"]
        turn = self.engine.run_worker_turn(sid, "extbot", instruction="")
        self.assertEqual(turn["mode"], "launched")
        self.assertEqual(turn["execution"].get("target_type"), "external")
        waited = self.engine.wait_for_board(sid, since=turn["seq"], mentions_only=True, timeout_seconds=5.0)
        self.assertTrue(waited["woke"])
        self.assertEqual(waited["reason"], "messages")
        self.assertTrue(any(m["is_done"] and m["author"] == "extbot" for m in waited["messages"]))
        self.assertGreater(waited["head_seq"], head_before)

    def test_external_adapter_defaults_and_target_prompt(self):
        # Switching a role to external with empty adapter must default to 'claude'
        s = self.engine.get_settings()
        s["roles"].append({
            "id": "ext-default",
            "label": "Default External",
            "target_type": "external",
            "external_adapter": "",
        })
        saved = self.engine.update_settings(s)
        role = find_role(saved, "ext-default")
        self.assertEqual(role["external_adapter"], "claude")

        # External/profile prompts should NOT instruct workers to call swarm_post_message
        _, ext_ctx = self.engine._build_worker_prompt(
            swarm_id="swarm-1",
            name="extbot",
            role_spec=role,
            piece="Audit",
            brief="Check code",
            channel="main",
            brief_seq=1,
            target_type="external",
        )
        self.assertNotIn("swarm_post_message", ext_ctx)
        self.assertIn("automatically", ext_ctx)

        _, sub_ctx = self.engine._build_worker_prompt(
            swarm_id="swarm-1",
            name="subbot",
            role_spec=role,
            piece="Audit",
            brief="Check code",
            channel="main",
            brief_seq=1,
            target_type="model",
        )
        self.assertIn("swarm_post_message", sub_ctx)


if __name__ == "__main__":
    unittest.main()
