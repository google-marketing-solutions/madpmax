# Copyright 2023 Google LLC
#
# Licensed under the Apache License, Version 2.0 (the 'License');
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     https://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an 'AS IS' BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.
"""Gets the OAuth2 credential from file."""

from google.auth import exceptions
from google.auth.transport import requests
from google.oauth2 import credentials
import yaml

_SCOPES = [
    "https://www.googleapis.com/auth/drive",
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/adwords",
]
_TOKEN_URI = "https://oauth2.googleapis.com/token"


def get_credentials_from_file(
    access_token: str, refresh_token: str, client_id: str, client_secret: str
) -> credentials.Credentials:
  """Gets the OAuth2 credentials, refreshing the access token when needed.

  Without an access token, a new one is fetched with the refresh token right
  away. An access token that is set but has expired is refreshed by the Google
  API client on its first call. Nothing is written to disk.

  Args:
    access_token: OAuth access token. An empty string means none is set.
    refresh_token: OAuth refresh token.
    client_id: OAuth client ID.
    client_secret: OAuth client secret.

  Returns:
    An OAuth Credentials object for the authenticated user.

  Raises:
    exceptions.OAuthError: If there is no access token and no refresh token,
      or if Google rejects the refresh token.
  """
  creds = credentials.Credentials(
      token=access_token or None,
      refresh_token=refresh_token,
      token_uri=_TOKEN_URI,
      client_id=client_id,
      client_secret=client_secret,
      scopes=_SCOPES,
  )
  if creds.valid:
    return creds
  if not creds.refresh_token:
    raise exceptions.OAuthError(
        "Can't get OAuth credentials: config.yaml has no access token and no"
        " refresh token."
    )
  try:
    creds.refresh(requests.Request())
  except exceptions.RefreshError as e:
    raise exceptions.OAuthError(
        "Can't refresh the OAuth access token. Check client_id, client_secret"
        " and refresh_token in config.yaml. The refresh token may have expired"
        " or been revoked."
    ) from e
  return creds


if __name__ == "__main__":
  with open("config.yaml", "r") as ymlfile:
    cfg = yaml.safe_load(ymlfile)
  get_credentials_from_file(
      cfg["access_token"],
      cfg["refresh_token"],
      cfg["client_id"],
      cfg["client_secret"],
  )
