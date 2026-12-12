"""CLI 兼容性回归。仅用临时配置和模拟 HTTP 请求。"""

import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import requests
from click.testing import CliRunner

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src import config
from src.cli import cli, main
from src.client import clear_cache, set_cache_ttl
from src.errors import AuthError, ServerError
from src.skills.loader import SkillDef


class CliTest(unittest.TestCase):
    def setUp(self):
        self.runner = CliRunner()
        home = tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        directory = Path(home.name) / ".emoo"
        for mock in (patch.multiple(config, CONFIG_DIR=directory, CONFIG_FILE=directory / "config.json"),
                     patch.dict(os.environ, {"HOME": home.name, "USERPROFILE": home.name}),
                     patch("requests.get"), patch("requests.request")):
            mock.start()
            self.addCleanup(mock.stop)
        for key in ("EMOO_API_KEY", "EMOO_CLIENT_ID", "EMOO_CLIENT_SECRET", "EMOO_USER_ID", "EMOO_BASE_URL"):
            os.environ.pop(key, None)
        clear_cache()
        self.addCleanup(clear_cache)
        self.addCleanup(set_cache_ttl, 300)

    def invoke(self, *args):
        result = self.runner.invoke(cli, ["--json", *args], catch_exceptions=False)
        self.assertEqual(result.exit_code, 0, result.output)
        return json.loads(result.stdout)

    def run_json(self, *args, error=False):
        with patch.object(sys, "argv", ["emoo", "--json", *args]), \
                patch("sys.stdout", new_callable=io.StringIO) as out, \
                patch("sys.stderr", new_callable=io.StringIO) as err:
            if not error:
                main()
                return json.loads(out.getvalue())
            with self.assertRaises(SystemExit) as exit_info:
                main()
            self.assertNotEqual(exit_info.exception.code, 0)
            self.assertEqual(out.getvalue(), "")
            failure = json.loads(err.getvalue())
            self.assertEqual(failure["error"], "ValidationError")
            self.assertTrue(failure["hint"])
            return failure

    def test_search_with_fixed_identity(self):
        url = "https://one.example/open-api/v1"
        self.invoke("--base-url", url, "auth", "login", "--api-key", "emoo_test")
        self.assertEqual(self.invoke("auth", "status")["api_key"], "***")
        page = {"code": 200, "message": "ok", "data": {"total": 1, "results": [{"title": "图纸"}]}}
        requests.request.return_value.json.return_value = page
        self.assertEqual(self.invoke("--user-id", "other", "data", "search", "-k", "图纸"), page)
        call = requests.request.call_args
        self.assertEqual(call.args, ("POST", url + "/search"))
        self.assertEqual(call.kwargs["headers"], {"Authorization": "Bearer emoo_test"})
        self.assertEqual(call.kwargs["json"]["keyword"], "图纸")
        requests.get.assert_not_called()

    def test_oauth_switch_and_failed_login(self):
        for name in ("a", "b"):
            url = f"https://{name}.example/open-api/v1"
            requests.get.return_value.json.return_value = {
                "code": 200, "data": {"access_token": "token-" + name, "expires_in": 3600}}
            self.invoke("auth", "login", "--client-id", name, "--client-secret", "secret", "--base-url", url)
            self.assertEqual(requests.get.call_args.args, (url + "/auth/token",))
            self.assertEqual(config.get_token(), "token-" + name)
            status = self.invoke("auth", "status")
            self.assertEqual((status["client_secret"], status["access_token"]), ("***", "***"))
            self.assertNotIn("default_user_id", status)
            config.set_("default_user_id", "user-" + name)
        before = config.load()
        requests.get.return_value.json.return_value = {"code": 4083}
        with self.assertRaises(AuthError):
            self.invoke("auth", "login", "--client-id", "c", "--client-secret", "invalid")
        self.assertEqual(config.load(), before)

    def test_login_failure_preserves_config_and_hides_secret(self):
        self.invoke("auth", "login", "--api-key", "emoo_original")
        before = config.load()
        requests.get.return_value.status_code = 502
        for error in (requests.ConnectionError("client_secret=private-test"), ValueError(), None):
            with self.subTest(error=type(error).__name__):
                requests.get.side_effect = error if isinstance(error, requests.RequestException) else None
                requests.get.return_value.json.side_effect = error if isinstance(error, ValueError) else None
                requests.get.return_value.json.return_value = {"code": 200, "data": {}}
                with self.assertRaises(ServerError) as exc:
                    self.invoke("auth", "login", "--client-id", "new", "--client-secret", "private-test")
                self.assertNotIn("private-test", json.dumps(exc.exception.to_dict()))
                self.assertEqual(config.load(), before)

    def test_explicit_deployment_overrides_environment(self):
        os.environ["EMOO_BASE_URL"] = "https://default.example/open-api/v1"
        url = "https://custom.example/team/open-api/v1"
        self.invoke("--base-url", url, "auth", "login", "--client-id", "demo", "--client-secret", "secret",
                    "--api-key", "emoo_bound")
        self.assertEqual(config.get_base_url(), url)
        self.assertIsNone(config.get_token())
        self.assertEqual(config.get_client_credentials(), (None, None))

    def test_cached_reads_follow_identity(self):
        requests.get.return_value.json.return_value = {
            "code": 200, "data": {"access_token": "token", "expires_in": 3600}}
        self.invoke("auth", "login", "--client-id", "app", "--client-secret", "secret")
        for user in ("first", "second"):
            requests.request.return_value.json.return_value = {"code": 200, "data": {"results": [user]}}
            page = self.invoke("--user-id", user, "contact", "list", "--page-size", "1")
            self.assertEqual(page["data"]["results"], [user])
            self.assertEqual(requests.request.call_args.kwargs["headers"]["Emoo-User-Id"], user)

    def generate_map(self, title, *options, directory=None):
        requests.request.return_value.json.side_effect = [
            {"code": 200, "data": [{"title": title, "ws_app_key": "demo", "doc_count": 1}]},
            {"code": 200, "data": {"results": [{"app_group_id": "g", "app_group_name": "group"}]}},
            {"code": 200, "data": {"results": [{"title": "example", "content": {"value": title}}]}},
        ]
        args = ["skill", "pipeline", "knowledge-map", "--skip-base"]
        if directory:
            args.extend(["-o", str(directory)])
        return self.run_json(*options, *args)

    def test_knowledge_map_isolated_by_deployment_application_and_employee(self):
        requests.get.return_value.json.return_value = {
            "code": 200, "data": {"access_token": "token", "expires_in": 3600}}
        for app in ("same-prefix-A", "same-prefix-B"):
            self.invoke("auth", "login", "--client-id", app, "--client-secret", "secret")
            config.set_("default_user_id", "A")
            first = self.generate_map(app)
            self.assertEqual(first["apps"][0]["fields"][0]["samples"], [app])
            self.assertEqual(self.generate_map("unused", "--user-id", "A"), first)
            second = self.generate_map("B", "--user-id", "B")
            self.assertEqual(second["apps"][0]["fields"][0]["samples"], ["B"])
            other = self.generate_map("other", "--base-url", "https://other.example/open-api/v1")
            self.assertEqual(other["apps"][0]["title"], "other")
            self.assertEqual(self.generate_map("unused"), first)
            fresh = self.generate_map("fresh", "--no-cache", "--user-id", "B")
            self.assertEqual(fresh["apps"][0]["fields"][0]["samples"], ["fresh"])
            self.assertEqual(self.generate_map("unused"), first)
        self.assertEqual(len(list((config.CONFIG_DIR / "knowledge_map").iterdir())), 6)

    def test_shared_map_directory_checks_full_key_and_rejects_legacy_files(self):
        directory = config.CONFIG_DIR / "export"
        self.invoke("auth", "login", "--api-key", "emoo_common_prefix_A")
        first = self.generate_map("private", directory=directory)
        self.assertNotIn("emoo_common", json.dumps(first))
        self.invoke("auth", "login", "--api-key", "emoo_common_prefix_B")
        self.assertEqual(self.generate_map("public", directory=directory)["apps"][0]["title"], "public")
        path = directory / "emoo_knowledge_map.json"
        path.write_text(json.dumps({"schema_version": 2, "apps": [{"title": "legacy"}]}))
        self.assertEqual(self.generate_map("new", directory=directory)["apps"][0]["title"], "new")

    def test_map_readers_reject_other_user_and_never_scan_unrelated_directories(self):
        self.invoke("auth", "login", "--api-key", "emoo_employee_a")
        self.generate_map("private")
        path = next((config.CONFIG_DIR / "knowledge_map").glob("*/emoo_knowledge_map.json"))
        self.assertNotIn("emoo_employee", str(path))
        self.assertEqual(self.run_json("skill", "pipeline", "intent", "private")["intent"], "private")
        self.assertEqual(self.run_json("--no-cache", "skill", "pipeline", "intent", "private",
                                       "-k", str(path))["intent"], "private")
        requests.request.reset_mock()
        skill = SkillDef({"name": "demo", "emoo": {"search": {"app": "private"}}}, "", "")
        with patch("src.commands.skill.find_skill", return_value=skill):
            for args in (["skill", "pipeline", "intent", "private"],
                         ["skill", "pipeline", "analyze", "private"], ["skill", "run", "demo"]):
                with self.subTest(command=args):
                    self.invoke("auth", "login", "--api-key", "emoo_employee_a")
                    self.run_json("--no-cache", *args, error=True)
                    self.invoke("auth", "login", "--api-key", "emoo_employee_b")
                    self.run_json(*args, error=True)
                    self.run_json(*args, "-k", str(path), error=True)
        requests.request.assert_not_called()

    def test_empty_todo_update_is_a_structured_failure(self):
        for flags in ([], ["--dry-run"]):
            with self.subTest(flags=flags):
                self.run_json("todo", "update", "1", *flags, error=True)
        requests.request.assert_not_called()
        requests.get.assert_not_called()

    def test_role_batch_get_invalid_input_never_sends_request(self):
        path = Path(os.environ["HOME"]) / "ids.txt"
        self.run_json("role", "batch-get", "--file", str(path), error=True)
        for text in ("[broken", "1\nwrong", '[1, "bad"]', "[null]", "[1.5]", "[true]", "[]",
                     json.dumps(list(range(101)))):
            with self.subTest(text=text):
                path.write_text(text)
                self.run_json("role", "batch-get", "--file", str(path), error=True)
        self.run_json("role", "batch-get", "bad", error=True)
        requests.request.assert_not_called()
        requests.get.assert_not_called()

    def test_role_batch_get_keeps_order_and_deduplicates(self):
        self.invoke("auth", "login", "--api-key", "emoo_test")
        path = Path(os.environ["HOME"]) / "ids.txt"
        requests.request.return_value.json.return_value = {"code": 200, "data": []}
        for text in ('["2", 1, 2]', "2\n1\n2"):
            with self.subTest(text=text):
                path.write_text(text)
                self.invoke("role", "batch-get", "3", "--file", str(path))
                self.assertEqual(requests.request.call_args.kwargs["json"], {"ws_group_ids": [3, 2, 1]})

    def test_previews_do_not_write(self):
        for args in (
            ["base", "record-create", "--table-name", "订单", "-r", '[{"金额":10}]'],
            ["chat", "send", "-q", "测试"],
            ["message", "push", "-t", "agent", "-c", "测试", "--agent-key", "demo", "-u", "user"],
            ["todo", "create", "-c", "确认"],
            ["shortcut", "create", "-t", "文档", "-u", "https://example.org"],
            ["api", "POST", "/v1/message", "-d", '{"content":"测试"}'],
        ):
            with self.subTest(args=args):
                preview = self.invoke(*args, "--dry-run")
                self.assertEqual(preview["method"], "POST")
                self.assertTrue(preview["body"])
        requests.get.assert_not_called()
        requests.request.assert_not_called()

    def test_base_delete_preview_matches_request(self):
        args = ["base", "record-delete", "--table-key", "k", "--record-keys", '["record"]']
        preview = self.invoke(*args, "--dry-run")
        requests.request.assert_not_called()
        self.invoke("auth", "login", "--api-key", "emoo_test")
        requests.request.return_value.json.return_value = {"code": 200, "data": {}}
        self.invoke(*args)
        call = requests.request.call_args
        self.assertEqual(call.args, (preview["method"], config.get_base_url() + preview["path"]))
        self.assertEqual(call.kwargs["json"], preview["body"])

    def test_missing_login_has_hint(self):
        with self.assertRaises(AuthError) as error:
            self.invoke("data", "search", "-k", "查询")
        self.assertIn("emoo auth login", error.exception.hint)


if __name__ == "__main__":
    unittest.main()
