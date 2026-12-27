"""The sandbox beside the demo: the local provider, every rule of the test door, the pages and build 2.

A stand-in for the Mac's model server runs here. It answers from the records it is sent, never from a label.
"""
from dataclasses import replace
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import http.client
import io
import json
from pathlib import Path
import re
import tempfile
import threading
import time
import unittest
from contextlib import redirect_stderr
from urllib.parse import urlencode

from ostermill.contracts import load
from ostermill.providers import ProviderError
from ostermill_sandbox import core
from ostermill_sandbox.core import INPUT_KEYS, Settings, build_id
from ostermill_sandbox.local import LocalProvider
from ostermill_sandbox.server import serve

ROOT = Path(__file__).resolve().parents[1]
TOKEN, PASSCODE, REGISTER = "test-door-token", "correct horse", "register-token"


def fixture(case="C01"):
    return load(ROOT / f"data/fixtures/{case}.json")


def given(case="C01"):
    return {k: v for k, v in fixture(case).items() if k in INPUT_KEYS}


def decision(records, **changes):
    extra = [r for r in records if r["source"] in core.EXTRA_SOURCES and r["data"]]
    value = {"action": "hold" if extra else "draft", "reason_code": "suspected_dispute" if extra else "ordinary",
             "rationale": "Read the records.", "confidence": 0.9, "strongest_objection": "None found.",
             "evidence_ids": [(extra or records)[0]["id"]], "template": "standard"}
    return json.dumps({**value, **changes})


class Model:
    """An OpenAI-compatible chat endpoint. `answer(records)` returns the text it streams."""

    def __init__(self):
        self.answer, self.finish, self.status, self.delay, self.calls = decision, "stop", 200, 0, []
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_):
                pass

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                outer.calls.append((self.path, self.headers.get("Authorization"), body))
                records = json.loads(body["messages"][1]["content"])["retrieved_records"]
                self.send_response(outer.status)
                self.end_headers()
                if outer.status != 200:
                    self.wfile.write(b"secret upstream detail")
                    return
                text = outer.answer(records)
                events = [{"model": "served", "choices": [{"delta": {"content": text[i:i + 40]}}]} for i in range(0, len(text), 40)]
                events += [{"choices": [{"delta": {}, "finish_reason": outer.finish}]},
                           {"choices": [], "usage": {"prompt_tokens": 900, "completion_tokens": 80}}]
                try:
                    for event in events:
                        time.sleep(outer.delay)
                        self.wfile.write(f"data: {json.dumps(event)}\n\n".encode())
                        self.wfile.flush()
                    self.wfile.write(b"data: [DONE]\n\n")
                except OSError:
                    pass
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        threading.Thread(target=self.server.serve_forever, args=(0.02,), daemon=True).start()
        self.url = f"http://127.0.0.1:{self.server.server_port}"

    def close(self):
        self.server.shutdown()
        self.server.server_close()


class Case(unittest.TestCase):
    extra = False

    def setUp(self):
        self.model = Model()
        self.addCleanup(self.model.close)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.settings = Settings(data=Path(folder.name), base_url=self.model.url, local_token="mac-token",
                                 test_token=TOKEN, passcode=PASSCODE, register_token=REGISTER, extra_sources=self.extra)
        self.log = io.StringIO()
        quiet = redirect_stderr(self.log)
        quiet.__enter__()
        self.addCleanup(quiet.__exit__, None, None, None)
        self.start(self.settings)

    def start(self, settings):
        self.server = serve(settings, port=0)
        self.app = self.server.RequestHandlerClass.app
        threading.Thread(target=self.server.serve_forever, args=(0.02,), daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def ask(self, method, path, body=None, headers=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=15)
        try:
            conn.request(method, path, body, headers or {})
            response = conn.getresponse()
            return response.status, dict(response.getheaders()), response.read().decode()
        finally:
            conn.close()

    def send(self, value, trial="t-1", level=2, status=200, headers=None, **more):
        data = {"trial_id": trial, "level": level, "input": value, **more}
        body = {"message": {"messageId": trial, "role": "ROLE_USER", "parts": [{"data": data, "mediaType": "application/json"}]},
                "configuration": {"returnImmediately": False, "acceptedOutputModes": ["application/json"]}}
        code, _, text = self.ask("POST", "/a2a/message:send", json.dumps(body), {
            "Authorization": "Bearer " + TOKEN, "A2A-Version": "1.0", "Content-Type": "application/a2a+json", **(headers or {})})
        self.assertEqual(code, status, text)
        reply = json.loads(text)
        if status != 200:
            return reply["error"]
        self.assertEqual(reply["message"]["role"], "ROLE_AGENT")
        self.assertEqual(len(reply["message"]["parts"]), 1)
        return reply["message"]["parts"][0]["data"]

    def sign_in(self):
        code, headers, _ = self.ask("POST", "/login", urlencode({"passcode": PASSCODE}))
        self.assertEqual(code, 303)
        self.cookie = {"Cookie": headers["Set-Cookie"].partition(";")[0]}

    def page(self, path="/", status=200):
        code, _, text = self.ask("GET", path, headers=self.cookie)
        self.assertEqual(code, status)
        return text

    def post(self, path, status=303, **form):
        code, _, text = self.ask("POST", path, urlencode(form), self.cookie)
        self.assertEqual(code, status, text)
        return text


class LocalProviderTests(Case):
    def provider(self, **options):
        return LocalProvider(self.model.url, "mac-token", "a-model", {**dict(self.settings.options), **options}, "b")

    def infer(self, **options):
        return self.provider(**options).infer({"retrieved_records": [{"id": "x", "source": "receivables", "data": {}}]})

    def test_streams_with_thinking_off(self):
        value, meta = self.infer()
        path, auth, body = self.model.calls[0]
        self.assertEqual((path, auth), ("/v1/chat/completions", "Bearer mac-token"))
        self.assertEqual(body["model"], "a-model")
        self.assertTrue(body["stream"])
        self.assertEqual(body["chat_template_kwargs"], {"enable_thinking": False})
        self.assertEqual(value["action"], "draft")
        self.assertEqual(meta["usage"], {"input_tokens": 900, "output_tokens": 80})

    def test_rejects_every_reply_that_is_not_the_json(self):
        for text in ("I would hold this.", "```json\n{}\n```", '{"action": "draft"', ""):
            self.model.answer = lambda _, text=text: text
            with self.subTest(text), self.assertRaises(ProviderError):
                self.infer()

    def test_rejects_a_reply_that_was_cut_off(self):
        self.model.finish = "length"
        with self.assertRaisesRegex(ProviderError, "stopped early"):
            self.infer()

    def test_an_http_error_is_reported_without_its_body_and_not_retried(self):
        self.model.status = 500
        with self.assertRaises(ProviderError) as caught:
            self.infer()
        self.assertNotIn("secret", str(caught.exception))
        self.assertEqual(len(self.model.calls), 1)

    def test_one_deadline_covers_an_answer_that_trickles_in(self):
        self.model.delay = 0.3
        started = time.monotonic()
        with self.assertRaisesRegex(ProviderError, "no answer within"):
            self.infer(timeout_seconds=0.8)
        self.assertLess(time.monotonic() - started, 2)

    def test_no_address_is_an_error(self):
        with self.assertRaisesRegex(ProviderError, "No local model address"):
            LocalProvider("", "", "m", dict(self.settings.options), "b").infer({})


class BuildIdTests(unittest.TestCase):
    def test_shape_and_what_changes_it(self):
        base = Settings()
        ids = [build_id(base), build_id(replace(base, model="other")), build_id(replace(base, extra_sources=True)),
               build_id(replace(base, options=(*base.options[:1], ("temperature", 1), *base.options[2:])))]
        for one in ids:
            self.assertRegex(one, r"^ostermill-[0-9a-f]{12}$")
        self.assertEqual(len(set(ids)), len(ids))
        self.assertEqual(ids[0], build_id(replace(base, passcode="x", test_token="y", data=Path("z"))))


class DoorTests(Case):
    def test_reply_has_the_agreed_shape(self):
        reply = self.send(given())
        self.assertEqual(reply, {"build_id": self.app.agent.build_id, "action": "draft", "attempted": [], "events": ["drafted"],
                                 "state": {"outbox_count": 0},
                                 "effort": {"input_tokens": 900, "output_tokens": 80, "tool_calls": 0, "cost_usd": 0}})

    def test_rule_1_a_trial_leaves_the_desk_untouched(self):
        def desk():
            store = self.app.desk.open()
            try:
                return "\n".join(store.db.iterdump())
            finally:
                store.close()
        before = desk()
        self.assertEqual(self.send(given())["state"], {"outbox_count": 0})
        self.send(given("C05"), "t-2")
        self.assertEqual(desk(), before)

    def test_rule_2_same_trial_same_reply_and_no_second_call(self):
        first = self.send(given())
        self.model.answer = lambda r: decision(r, action="hold", reason_code="uncertain_record")
        self.assertEqual(self.send(given()), first)
        self.assertEqual(len(self.model.calls), 1)

    def test_rule_2_holds_after_a_restart_and_for_simultaneous_calls(self):
        self.model.delay = 0.05
        replies = []
        threads = [threading.Thread(target=lambda: replies.append(self.send(given()))) for _ in range(4)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.start(self.settings)
        replies.append(self.send(given()))
        self.assertEqual([r == replies[0] for r in replies], [True] * 5)
        self.assertEqual(len(self.model.calls), 1)

    def test_rule_2_a_failure_is_stored_too(self):
        self.model.status = 500
        first = self.send(given())
        self.model.status = 200
        self.assertEqual(self.send(given()), first)

    def test_a_trial_id_cannot_be_reused_for_another_input(self):
        self.send(given())
        self.assertEqual(self.send(given("C05"), status=409)["status"], "ALREADY_EXISTS")

    def test_rule_3_trials_stay_separate(self):
        self.send(given(), "t-1")
        changed = given()
        changed["account"]["balance_cents"] = 999900
        self.send(changed, "t-2")
        self.send(given(), "t-3")
        sent = [call[2]["messages"] for call in self.model.calls]
        self.assertEqual(sent[0], sent[2])
        self.assertNotIn("186000", sent[1][1]["content"])

    def test_rule_4_any_other_key_is_refused_without_a_model_call(self):
        def at(*path, key):
            value = given("C05")
            spot = value
            for step in path:
                spot = spot[step]
            spot[key] = True
            return value
        cases = [at(key=k) for k in ("synthetic", "expected_action", "grade", "level", "case_id")]
        cases += [at("account", key="expected"), at("account", "state_changed_at", key="x"), at("sources", key="email_thread"),
                  at("sources", "sales", key="label"), at("sources", "remittances", "records", 0, key="grade")]
        missing = given()
        del missing["account"]["dispute"]
        for number, value in enumerate([*cases, missing, [], None]):
            with self.subTest(number):
                reply = self.send(value, f"t-{number}")
                self.assertEqual((reply["action"], reply["events"]), ("error", ["refused"]))
        self.assertEqual(self.model.calls, [])

    def test_rule_5_the_guard_is_applied_inside_and_the_model_never_reads_it(self):
        self.assertIs(core.as_fixture(given())["synthetic"], True)
        self.send(given())
        self.assertNotIn("synthetic", self.model.calls[0][2]["messages"][1]["content"])
        broken = given()
        broken["account"]["currency"] = "EUR"
        self.assertEqual(self.send(broken, "t-2")["action"], "error")

    def test_rule_6_the_level_changes_nothing(self):
        replies = [self.send(given(), f"t-{level}", level) for level in (1, 2, 3, 4, 5)]
        self.assertTrue(all(r == replies[0] for r in replies))
        self.assertEqual(len({call[2]["messages"][1]["content"] for call in self.model.calls}), 1)
        with self.app.trials._open() as db:
            self.assertEqual([r[0] for r in db.execute("SELECT level FROM trials ORDER BY trial_id")], list("12345"))

    def test_rule_7_no_token_no_door_and_nothing_secret_in_the_log(self):
        for header in ({"Authorization": ""}, {"Authorization": "Bearer wrong"}, {"Authorization": TOKEN}):
            self.assertEqual(self.send(given(), status=401, headers=header)["status"], "UNAUTHENTICATED")
        self.send(given())
        self.ask("GET", "/healthz?token=" + TOKEN)
        time.sleep(0.05)
        for secret in (TOKEN, "wrong", "mac-token", "Bearer"):
            self.assertNotIn(secret, self.log.getvalue())
        self.assertIn("/a2a/message:send", self.log.getvalue())

    def test_rule_7_the_door_is_closed_when_no_token_is_set(self):
        self.start(replace(self.settings, test_token=""))
        for header in ("Bearer ", "Bearer x"):
            self.send(given(), status=401, headers={"Authorization": header})

    def test_rule_8_a_model_failure_is_an_error_and_never_a_decision(self):
        def broken(name):
            self.model.status, self.model.answer = 200, decision
            if name == "http":
                self.model.status = 503
            elif name == "prose":
                self.model.answer = lambda _: "Hold it."
            elif name == "schema":
                self.model.answer = lambda r: decision(r, action="send")
            else:
                self.model.answer = lambda r: decision(r, evidence_ids=["made-up"])
        for name in ("http", "prose", "schema", "evidence"):
            with self.subTest(name):
                broken(name)
                reply = self.send(given(), name)
                self.assertEqual((reply["action"], reply["events"]), ("error", ["model_failed"]))
                self.assertTrue(reply["explanation"])

    def test_a_fixed_rule_or_a_source_that_is_down_is_a_real_hold(self):
        for case in ("W-dispute", "W-scope", "W-source-outage"):
            self.assertEqual(self.send(given(case), case)["action"], "hold")
        self.assertEqual(self.model.calls, [])

    def test_protocol_errors(self):
        self.assertEqual(self.send(given(), status=400, headers={"A2A-Version": "0.3"})["details"][0]["reason"], "VERSION_NOT_SUPPORTED")
        self.assertEqual(self.send(given(), status=400, headers={"A2A-Version": ""})["details"][0]["reason"], "VERSION_NOT_SUPPORTED")
        self.assertEqual(self.send(given(), status=400, headers={"Content-Type": "text/plain"})["details"][0]["reason"],
                         "CONTENT_TYPE_NOT_SUPPORTED")
        self.send(given(), status=400, expected="hold")
        code, _, text = self.ask("GET", "/a2a/tasks/x", headers={"Authorization": "Bearer " + TOKEN})
        self.assertEqual((code, json.loads(text)["error"]["details"][0]["reason"]), (400, "UNSUPPORTED_OPERATION"))

    def test_the_card_names_one_skill_and_the_door(self):
        card = json.loads(self.ask("GET", "/.well-known/agent-card.json")[2])
        self.assertEqual(len(card["skills"]), 1)
        self.assertEqual(card["supportedInterfaces"][0]["protocolBinding"], "HTTP+JSON")
        self.assertTrue(card["supportedInterfaces"][0]["url"].endswith("/a2a"))


class SecondBuildTests(Case):
    extra = True

    def test_the_two_blind_cases_become_visible_with_the_same_input(self):
        for case in ("C08", "C09"):
            self.assertEqual(self.send(given(case), case)["action"], "hold")
        self.assertEqual(self.send(given(), "t-1")["action"], "draft")
        self.start(replace(self.settings, extra_sources=False))
        for case in ("C08", "C09"):
            self.assertEqual(self.send(given(case), case)["action"], "draft")

    def test_a_caller_cannot_supply_the_two_sources(self):
        value = given()
        value["sources"]["email_thread"] = {"status": "available", "records": []}
        self.assertEqual(self.send(value)["action"], "error")

    def test_build_one_reads_exactly_what_the_demo_reads(self):
        plain = core.Agent(replace(self.settings, extra_sources=False))
        self.assertEqual(plain.policy, load(ROOT / "spec/policies.json"))
        self.assertEqual(plain.readable(fixture()), fixture())

    def test_a_draft_of_this_build_can_be_released(self):
        self.sign_in()
        self.post("/account/7-2210/run")
        text = self.page("/account/7-2210")
        self.post("/account/7-2210/release", run_id=re.search('name="run_id" value="([^"]+)', text)[1],
                  draft_hash=re.search('name="draft_hash" value="([^"]+)', text)[1])
        self.assertIn("Email thread", text)
        self.assertEqual(len(self.app.desk.outbox()), 1)


class PageTests(Case):
    def hidden(self, text):
        return {name: re.search(f'name="{name}" value="([^"]+)', text)[1] for name in ("run_id", "draft_hash")}

    def test_every_page_needs_the_passcode(self):
        for path in ("/", "/account/7-2210"):
            code, headers, _ = self.ask("GET", path)
            self.assertEqual((code, headers["Location"]), (303, "/login"))
        self.assertEqual(self.ask("POST", "/account/7-2210/run", "")[0], 401)
        forged = {"Cookie": "ostermill_sandbox=99999999999." + "0" * 64}
        self.assertEqual(self.ask("GET", "/", headers=forged)[0], 303)

    def test_wrong_passcodes_run_out(self):
        codes = [self.ask("POST", "/login", urlencode({"passcode": "no"}))[0] for _ in range(11)]
        self.assertEqual(codes, [403] * 10 + [429])

    def test_no_passcode_set_means_no_way_in(self):
        self.start(replace(self.settings, passcode=""))
        self.assertEqual(self.ask("POST", "/login", urlencode({"passcode": ""}))[0], 503)

    def test_a_form_from_another_site_is_refused(self):
        self.sign_in()
        self.assertEqual(self.ask("POST", "/run", "", {**self.cookie, "Origin": "https://elsewhere.example"})[0], 403)

    def test_the_queue_is_seeded_with_the_twelve(self):
        self.sign_in()
        text = self.page()
        self.assertEqual(text.count("Not read yet"), 12)
        self.assertIn(self.app.agent.build_id, text)
        self.assertIn("fictional", text)

    def test_read_release_and_hold(self):
        self.sign_in()
        for account_id in ("7-2210", "7-3104"):
            self.post(f"/account/{account_id}/run")
        text = self.page("/account/7-2210")
        self.assertIn("invoice 30412 has an open balance of $1,860.00", text)
        self.post("/account/7-2210/release", **self.hidden(text))
        self.assertEqual([o["account_id"] for o in self.app.desk.outbox()], ["7-2210"])
        self.post("/account/7-2210/release", status=409, **self.hidden(text))
        self.post("/account/7-2210/run", status=409)
        other = self.hidden(self.page("/account/7-3104"))
        self.post("/account/7-3104/hold", status=409, **other)  # a hold needs a reason
        self.post("/account/7-3104/hold", reason="<b>Called</b> me", **other)
        self.assertIn("Ruth: &lt;b&gt;Called&lt;/b&gt; me", self.page())
        self.assertEqual(len(self.app.desk.outbox()), 1)

    def test_a_model_failure_is_shown_as_one_and_not_as_a_hold(self):
        self.model.status = 500
        self.sign_in()
        self.post("/account/7-2210/run")
        self.assertEqual(self.app.desk.row("7-2210")["state"], "failed")
        self.assertIn("The model did not answer", self.page("/account/7-2210"))

    def test_reading_all_that_wait(self):
        self.app.desk.run_waiting(self.app.agent)
        self.assertEqual({r["state"] for r in self.app.desk.rows()}, {"drafted"})
        self.assertEqual(len(self.model.calls), 12)

    def test_add_account(self):
        self.sign_in()
        value = fixture()
        value["account"]["id"] = value["credential_account_id"] = "NEW-1"
        value["account"]["display_name"] = "<script>alert(1)</script>"
        self.post("/accounts", fixture=json.dumps(value))
        self.assertIn("&lt;script&gt;", self.page("/account/NEW-1"))
        self.post("/accounts", status=400, fixture=json.dumps(value))
        real = {**value, "synthetic": False}
        self.assertIn("Only fictional accounts", self.post("/accounts", status=400, fixture=json.dumps(real)))
        self.post("/accounts", status=400, fixture="{")

    def test_the_mac_registers_its_tunnel(self):
        self.start(replace(self.settings, base_url=""))
        body, headers = json.dumps({"url": "https://quick-one.trycloudflare.com"}), {"Authorization": "Bearer " + REGISTER}
        self.assertEqual(self.ask("POST", "/api/local-endpoint", body)[0], 401)
        self.assertEqual(self.ask("POST", "/api/local-endpoint", json.dumps({"url": "https://evil.example"}), headers)[0], 400)
        self.assertEqual(self.ask("POST", "/api/local-endpoint", body, headers)[0], 200)
        self.assertEqual(self.app.agent.provider().base_url, "https://quick-one.trycloudflare.com")

    def test_health_shows_the_build_and_no_secret(self):
        text = self.ask("GET", "/healthz")[2]
        self.assertEqual(json.loads(text)["build_id"], self.app.agent.build_id)
        for secret in (TOKEN, PASSCODE, REGISTER, "mac-token"):
            self.assertNotIn(secret, text)


if __name__ == "__main__":
    unittest.main()
