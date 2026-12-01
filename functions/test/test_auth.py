# Copyright 2026 Google LLC
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.
"""Tests for the OAuth2 credentials helper."""

import pathlib
import unittest
from unittest import mock

import auth
from google.auth import exceptions
from google.auth.transport import requests
from google.oauth2 import credentials


def _set_new_token(
    creds: credentials.Credentials, request: requests.Request
) -> None:
  """Stands in for Credentials.refresh without calling Google."""
  del request  # Unused.
  creds.token = "new-access-token"


class GetCredentialsFromFileTest(unittest.TestCase):

  def setUp(self):
    super().setUp()
    patcher = mock.patch.object(
        credentials.Credentials, "refresh", autospec=True
    )
    self.mock_refresh = patcher.start()
    self.addCleanup(patcher.stop)

  def test_keeps_access_token_without_refreshing(self):
    creds = auth.get_credentials_from_file(
        "access-token", "refresh-token", "client-id", "client-secret"
    )

    self.assertEqual(creds.token, "access-token")
    self.assertEqual(creds.refresh_token, "refresh-token")
    self.assertEqual(creds.client_id, "client-id")
    self.assertEqual(creds.client_secret, "client-secret")
    self.assertEqual(creds.token_uri, "https://oauth2.googleapis.com/token")
    self.assertCountEqual(
        creds.scopes,
        (
            "https://www.googleapis.com/auth/drive",
            "https://www.googleapis.com/auth/spreadsheets",
            "https://www.googleapis.com/auth/adwords",
        ),
    )
    self.mock_refresh.assert_not_called()

  def test_refreshes_when_access_token_is_empty(self):
    self.mock_refresh.side_effect = _set_new_token

    creds = auth.get_credentials_from_file(
        "", "refresh-token", "client-id", "client-secret"
    )

    self.assertEqual(creds.token, "new-access-token")
    self.mock_refresh.assert_called_once_with(creds, mock.ANY)
    _, request = self.mock_refresh.call_args.args
    self.assertIsInstance(request, requests.Request)

  def test_refresh_does_not_change_config_file(self):
    config_file = pathlib.Path("config.yaml")
    config_before = config_file.read_text(encoding="utf-8")
    self.mock_refresh.side_effect = _set_new_token

    auth.get_credentials_from_file(
        "", "refresh-token", "client-id", "client-secret"
    )

    self.assertEqual(config_file.read_text(encoding="utf-8"), config_before)

  def test_raises_without_access_token_or_refresh_token(self):
    with self.assertRaisesRegex(
        exceptions.OAuthError, "no access token and no refresh token"
    ):
      auth.get_credentials_from_file("", "", "client-id", "client-secret")

    self.mock_refresh.assert_not_called()

  def test_raises_clear_error_when_refresh_is_rejected(self):
    self.mock_refresh.side_effect = exceptions.RefreshError("invalid_grant")

    with self.assertRaisesRegex(
        exceptions.OAuthError, "Can't refresh the OAuth access token"
    ) as context:
      auth.get_credentials_from_file(
          "", "refresh-token", "client-id", "client-secret"
      )

    self.assertIsInstance(context.exception.__cause__, exceptions.RefreshError)


if __name__ == "__main__":
  unittest.main()
