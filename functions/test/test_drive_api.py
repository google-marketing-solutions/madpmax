# Copyright 2024 Google LLC

# Licensed under the Apache License, Version 2.0 (the "License")
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at

# https: // www.apache.org / licenses / LICENSE - 2.0

# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.
"""Tests for Sheet Service."""

import unittest
from unittest import mock
import drive_api


class TestSheetService(unittest.TestCase):

  def setUp(self):
    super().setUp()
    self.credentials = mock.Mock()
    self._google_ads_client = mock.Mock()
    self.google_ads_service = mock.MagicMock()
    self.drive_service = drive_api.DriveService(self.credentials)

  @mock.patch("drive_api.DriveService._download_drive_asset")
  def test_call_drive_download_for_drive_url(self, mock_download_drive_asset):
    url = "https://drive.google.com/file/d/1Mhj67eq5PKL613GMwx-cd4fd_gu3Lg0nYG"
    self.drive_service.download_asset_content(url)
    mock_download_drive_asset.assert_called_once_with(
        "1Mhj67eq5PKL613GMwx-cd4fd_gu3Lg0nYG"
    )

  @mock.patch("drive_api.httpx.get")
  def test_call_make_request_for_non_drive(self, mock_httpx_get):
    mock_response = mock.Mock()

    # Set the status code and other attributes as needed
    mock_response.status_code = 200
    mock_response.text = '{"key": "value"}'
    mock_response.content = b"Some binary content"
    mock_response.headers = {"Content-Type": "application/json"}
    url = "https://tpc.googlesyndication.com/simgad/11111111111111111111111"
    mock_httpx_get.return_value = mock_response
    self.drive_service.download_asset_content(url)
    mock_httpx_get.assert_called_once_with(url)

  def test_extract_file_id(self):
    url = "https://drive.google.com/file/d/1Mhj67eq5PKL613GMwx-cd4fd_gu3Lg0nYG"
    file_id = self.drive_service.extract_file_id(url)
    self.assertEqual("1Mhj67eq5PKL613GMwx-cd4fd_gu3Lg0nYG", file_id)


class CloudStorageLinkTest(unittest.TestCase):

  def test_parses_each_link_format(self):
    links = {
        "gs://creatives/logos/logo.png": ("creatives", "logos/logo.png"),
        " gs://creatives/logo.png ": ("creatives", "logo.png"),
        "https://storage.googleapis.com/creatives/logos/logo%201.png": (
            "creatives",
            "logos/logo 1.png",
        ),
        "https://storage.cloud.google.com/creatives/logo.png?authuser=0": (
            "creatives",
            "logo.png",
        ),
    }
    for link, location in links.items():
      with self.subTest(link=link):
        self.assertEqual(drive_api.parse_cloud_storage_url(link), location)

  def test_other_links_are_not_cloud_storage_links(self):
    for link in (
        "https://drive.google.com/file/d/1Mhj67eq5PKL613GMwx/view",
        "https://tpc.googlesyndication.com/simgad/111",
        "https://www.example.com/storage.googleapis.com/logo.png",
    ):
      with self.subTest(link=link):
        self.assertIsNone(drive_api.parse_cloud_storage_url(link))

  def test_rejects_a_link_without_a_file_name(self):
    for link in ("gs://creatives", "gs://creatives/", "gs://"):
      with self.subTest(link=link):
        with self.assertRaisesRegex(ValueError, "needs a bucket and a file"):
          drive_api.parse_cloud_storage_url(link)

  def test_web_url(self):
    self.assertEqual(
        drive_api.web_url("gs://creatives/logos/logo 1.png"),
        "https://storage.googleapis.com/creatives/logos/logo%201.png",
    )
    self.assertEqual(
        drive_api.web_url("https://www.example.com/logo.png"),
        "https://www.example.com/logo.png",
    )


@mock.patch.object(drive_api.auth_requests, "AuthorizedSession", autospec=True)
@mock.patch.object(drive_api.google.auth, "default", autospec=True)
class CloudStorageDownloadTest(unittest.TestCase):

  def setUp(self):
    super().setUp()
    self.drive_service = drive_api.DriveService(mock.Mock())

  def _set_response(self, session_class, status_code, content=b""):
    response = mock.Mock(status_code=status_code, content=content)
    session_class.return_value.get.return_value = response

  def test_downloads_with_the_service_account(self, default, session_class):
    default.return_value = (mock.sentinel.credentials, "project")
    self._set_response(session_class, 200, b"image bytes")

    content = self.drive_service.download_asset_content(
        "gs://creatives/logos/logo 1.png"
    )
    self.drive_service.download_asset_content("gs://creatives/logo.png")

    self.assertEqual(content, b"image bytes")
    default.assert_called_once_with(
        scopes=["https://www.googleapis.com/auth/devstorage.read_only"]
    )
    session_class.assert_called_once_with(mock.sentinel.credentials)
    first_call = session_class.return_value.get.call_args_list[0]
    self.assertEqual(
        first_call.args[0],
        "https://storage.googleapis.com/storage/v1/b/creatives/o/"
        "logos%2Flogo%201.png",
    )
    self.assertEqual(first_call.kwargs["params"], {"alt": "media"})

  def test_errors_explain_what_to_do(self, default, session_class):
    default.return_value = (mock.sentinel.credentials, "project")
    errors = {
        403: "No access to gs://creatives/logo.png. Give the Mad PMax service",
        401: "No access to gs://creatives/logo.png",
        404: "gs://creatives/logo.png wasn't found",
        500: r"Couldn't download gs://creatives/logo.png .*HTTP 500",
    }
    for status_code, message in errors.items():
      with self.subTest(status_code=status_code):
        self._set_response(session_class, status_code)

        with self.assertRaisesRegex(ValueError, message):
          self.drive_service.download_asset_content("gs://creatives/logo.png")

  def test_drive_links_do_not_use_the_service_account(
      self, default, session_class
  ):
    with mock.patch.object(
        self.drive_service, "_download_drive_asset", autospec=True
    ):
      self.drive_service.download_asset_content(
          "https://drive.google.com/file/d/1Mhj67eq5PKL613GMwx/view"
      )

    default.assert_not_called()
    session_class.assert_not_called()
