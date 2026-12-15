# Copyright 2023 Google LLC
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     https://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.
"""Provides functionality to interact with Google Drive platform."""

from collections.abc import Mapping
import io
import urllib.parse
from absl import logging
import google.auth
from google.auth.transport import requests as auth_requests
from googleapiclient import discovery
from googleapiclient import errors
from googleapiclient import http
import httpx


# The format of Drive URL
_DRIVE_URL = "drive.google.com"
# Hosts of Cloud Storage links, as in https://<host>/<bucket>/<object>.
_CLOUD_STORAGE_HOSTS = ("storage.googleapis.com", "storage.cloud.google.com")
_CLOUD_STORAGE_SCOPE = "https://www.googleapis.com/auth/devstorage.read_only"
_CLOUD_STORAGE_TIMEOUT_SECONDS = 60
# The service account the Cloud Function runs as (terraform/iam.tf).
_SERVICE_ACCOUNT_NAME = "mad-pmax-runner"


def parse_cloud_storage_url(url: str) -> tuple[str, str] | None:
  """Returns the bucket and file name of a Cloud Storage link.

  Accepts gs://bucket/path, https://storage.googleapis.com/bucket/path and
  https://storage.cloud.google.com/bucket/path.

  Args:
    url: Link from the Sheet.

  Returns:
    (bucket, file name), or None if the link isn't a Cloud Storage link.

  Raises:
    ValueError: The link is a Cloud Storage link without a file name.
  """
  url = url.strip()
  if url.startswith("gs://"):
    path = url[len("gs://") :]
  else:
    parts = urllib.parse.urlsplit(url)
    if parts.scheme != "https" or parts.netloc not in _CLOUD_STORAGE_HOSTS:
      return None
    path = urllib.parse.unquote(parts.path.lstrip("/"))
  bucket, _, file_name = path.partition("/")
  if not bucket or not file_name:
    raise ValueError(
        f"The Cloud Storage link {url} needs a bucket and a file name, like"
        " gs://bucket/image.png."
    )
  return bucket, file_name


def web_url(url: str) -> str:
  """Returns an https link for a Cloud Storage link, or the link unchanged."""
  location = parse_cloud_storage_url(url)
  if not location:
    return url
  bucket, file_name = location
  return (
      f"https://storage.googleapis.com/{bucket}/{urllib.parse.quote(file_name)}"
  )


class DriveService:
  """Provides Drive APIs to download images from Drive."""

  def __init__(self, credential: Mapping[str, str]) -> None:
    """Creates a instance of drive service to handle requests.

    Args:
      credential: Drive APIs credentials.
    """
    self._drive_service = discovery.build("drive", "v3", credentials=credential)
    self._storage_session = None

  def download_asset_content(self, url: str) -> bytes:
    """Downloads an asset based on url, from Drive, Cloud Storage or the web.

    Args:
      url: Url to fetch the asset from.

    Returns:
      Asset data array.

    Raises:
      ValueError: A Cloud Storage file couldn't be downloaded.
    """
    cloud_storage_location = parse_cloud_storage_url(url)
    if cloud_storage_location:
      return self._download_cloud_storage_asset(*cloud_storage_location)
    if _DRIVE_URL in url:
      file_id = self.extract_file_id(url)
      return self._download_drive_asset(file_id)
    else:
      response = httpx.get(url)
    return io.BytesIO(response.content).read()

  def extract_file_id(self, image_url: str) -> str:
    url_parameters = image_url.split("/")
    return url_parameters[url_parameters.index("d") + 1]

  def _download_cloud_storage_asset(self, bucket: str, file_name: str) -> bytes:
    """Downloads a Cloud Storage file as the Cloud Function's service account.

    Args:
      bucket: Cloud Storage bucket name.
      file_name: Name of the file in the bucket.

    Returns:
      The file content.

    Raises:
      ValueError: The service account can't read the file, or it doesn't
        exist.
    """
    if self._storage_session is None:
      credentials, _ = google.auth.default(scopes=[_CLOUD_STORAGE_SCOPE])
      self._storage_session = auth_requests.AuthorizedSession(credentials)
    link = f"gs://{bucket}/{file_name}"
    response = self._storage_session.get(
        "https://storage.googleapis.com/storage/v1/b/"
        f"{urllib.parse.quote(bucket, safe='')}/o/"
        f"{urllib.parse.quote(file_name, safe='')}",
        params={"alt": "media"},
        timeout=_CLOUD_STORAGE_TIMEOUT_SECONDS,
    )
    if response.status_code in (401, 403):
      raise ValueError(
          f"No access to {link}. Give the Mad PMax service account"
          f" ({_SERVICE_ACCOUNT_NAME}) the Storage Object Viewer role on the"
          " bucket."
      )
    if response.status_code == 404:
      raise ValueError(f"{link} wasn't found. Check the bucket and file name.")
    if response.status_code != 200:
      raise ValueError(
          f"Couldn't download {link} from Cloud Storage (HTTP"
          f" {response.status_code})."
      )
    return response.content

  def _download_drive_asset(self, file_id: str) -> bytes:
    try:
      request = self._drive_service.files().get_media(fileId=file_id)
      file = io.BytesIO()
      downloader = http.MediaIoBaseDownload(file, request)
      done = False
      while done is False:
        status, done = downloader.next_chunk()
        logging.info(f"Download {int(status.progress() * 100)}.")

    except errors.HttpError as error:
      logging.error(f"An error occurred: {error}")
      file = None

    return file.getvalue()

  def get_file_by_name(self, file_name: str) -> str:
    """Retrieves the file by name and returns id.

    Args:
      file_name: Name of the spreadsheet file to retrieve.

    Returns:
      File id of the spreadsheet.
    """
    file_id = None
    try:
      page_token = None
      while True:
        response = (
            self._drive_service.files()
            .list(
                q=f"name = '{file_name}'",
                spaces="drive",
                fields="nextPageToken, files(id)",
                pageToken=page_token,
            )
            .execute()
        )
        for file in response.get("files", []):
          file_id = file.get("id")
          break
        page_token = response.get("nextPageToken", None)
        if page_token is None:
          break
    except http.HttpError as error:
      logging.error("An error occurred: %s ", error)
    return file_id
