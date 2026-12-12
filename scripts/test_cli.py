"""CLI 兼容性回归。仅用临时配置和模拟 HTTP 请求。"""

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
from src.cli import cli
from src.client import clear_cache
from src.errors import AuthError, ServerError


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

    def invoke(self, *args):
        result = self.runner.invoke(cli, ["--json", *args], catch_exceptions=False)
        self.assertEqual(result.exit_code, 0, result.output)
        return json.loads(result.stdout)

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
