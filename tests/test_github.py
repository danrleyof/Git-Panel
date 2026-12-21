"""Testes do cliente GitHub com a rede mockada."""

from __future__ import annotations

import io
import os
import unittest
import urllib.error
from unittest import mock

from git_panel.core import github


class ApiCallTests(unittest.TestCase):
    def test_merge_pull_payload(self) -> None:
        with mock.patch.object(github, "api_request", return_value={"merged": True}) as api:
            github.merge_pull("octocat/Hello-World", "tok", 7, "squash")
        api.assert_called_once_with(
            "PUT",
            "/repos/octocat/Hello-World/pulls/7/merge",
            "tok",
            {"merge_method": "squash"},
        )

    def test_merge_pull_rejects_invalid_method(self) -> None:
        with self.assertRaises(ValueError):
            github.merge_pull("o/r", "tok", 1, "fast-forward")

    def test_pull_and_contributors_paths(self) -> None:
        with mock.patch.object(github, "api_request", return_value=[]) as api:
            github.list_pulls("o/r", "tok")
            github.pull_detail("o/r", "tok", 9)
            github.pull_files("o/r", "tok", 9)
            github.contributors("o/r", "tok")
        paths = [call.args[1] for call in api.call_args_list]
        self.assertEqual(
            paths,
            [
                "/repos/o/r/pulls?state=open&per_page=50",
                "/repos/o/r/pulls/9",
                "/repos/o/r/pulls/9/files?per_page=100",
                "/repos/o/r/contributors?per_page=30",
            ],
        )

    def test_http_error_becomes_github_error_with_status(self) -> None:
        body = io.BytesIO(b'{"message": "Pull Request is not mergeable"}')
        err = urllib.error.HTTPError("https://api.github.com/x", 405, "Method Not Allowed", {}, body)
        with mock.patch("urllib.request.urlopen", side_effect=err):
            with self.assertRaises(github.GitHubError) as ctx:
                github.api_request("PUT", "/repos/o/r/pulls/1/merge", "tok", {"merge_method": "merge"})
        err.close()
        self.assertEqual(ctx.exception.status, 405)
        self.assertIn("not mergeable", str(ctx.exception))

    def test_api_request_without_token(self) -> None:
        with self.assertRaises(github.GitHubError):
            github.api_request("GET", "/user", None)


class TokenTests(unittest.TestCase):
    def test_env_token_wins(self) -> None:
        with mock.patch.dict(os.environ, {"GITHUB_TOKEN": "env-token"}):
            self.assertEqual(github.resolve_token(), "env-token")

    def test_saved_token_file_permissions(self) -> None:
        import shutil
        import tempfile
        from pathlib import Path

        tmp = Path(tempfile.mkdtemp(prefix="gp-tok-"))
        old_xdg = os.environ.get("XDG_CONFIG_HOME")
        os.environ["XDG_CONFIG_HOME"] = str(tmp)
        try:
            github.save_token("pat_abc")
            self.assertEqual(github.load_saved_token(), "pat_abc")
            if os.name != "nt":
                mode = (tmp / "git-panel" / "token").stat().st_mode & 0o777
                self.assertEqual(mode, 0o600)
        finally:
            if old_xdg is None:
                os.environ.pop("XDG_CONFIG_HOME", None)
            else:
                os.environ["XDG_CONFIG_HOME"] = old_xdg
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
