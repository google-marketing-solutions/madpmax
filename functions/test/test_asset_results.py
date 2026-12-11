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
"""Tests for how ads_api maps Google Ads results back to Sheet rows.

The requests and responses are built with a real Google Ads API client for the
version the Cloud Function uses. No request is sent.
"""

import unittest

import ads_api
import data_references
from google.ads.googleads import client
from google.auth import credentials
import main

_CUSTOMER_ID = "1234567890"


def _make_ads_client() -> client.GoogleAdsClient:
  """Returns an offline Google Ads API client for the function's version."""
  return client.GoogleAdsClient(
      credentials=credentials.AnonymousCredentials(),
      version=main._API_VERSIONAPI_VERSION,  # pylint: disable=protected-access
      use_proto_plus=True,
  )


class ProcessAssetResultsTest(unittest.TestCase):
  """Two Assets rows: each is an asset operation plus a link operation."""

  def setUp(self):
    super().setUp()
    self.ads_client = _make_ads_client()
    self.ad_service = ads_api.AdService(self.ads_client)
    self.operations = []
    self.row_mapping = {}
    for row in (0, 1):
      asset_name = f"customers/{_CUSTOMER_ID}/assets/-{row + 1}"
      asset_operation = self.ads_client.get_type("MutateOperation")
      asset_operation.asset_operation.create.resource_name = asset_name
      link_operation = self.ads_client.get_type("MutateOperation")
      link_operation.asset_group_asset_operation.create.asset = asset_name
      self.operations += [asset_operation, link_operation]
      self.row_mapping[asset_name] = row

  def _success(self, index: int):
    """Returns the result of a successful operation."""
    result = self.ads_client.get_type("MutateOperationResponse")
    if index % 2 == 0:
      result.asset_result.resource_name = (
          f"customers/{_CUSTOMER_ID}/assets/{index + 100}"
      )
    else:
      result.asset_group_asset_result.resource_name = (
          f"customers/{_CUSTOMER_ID}/assetGroupAssets/1~{index + 100}~HEADLINE"
      )
    return result

  def _failure(self, index: int, *, empty_result_set: bool):
    """Returns the result of a failed operation.

    Args:
      index: Position of the operation in the request.
      empty_result_set: Whether the result field is set to an empty message,
        or the whole result is empty.
    """
    result = self.ads_client.get_type("MutateOperationResponse")
    if empty_result_set:
      if index % 2 == 0:
        type(result).pb(result).asset_result.SetInParent()
      else:
        type(result).pb(result).asset_group_asset_result.SetInParent()
    return result

  def _response(self, failed_indexes: set[int], *, empty_result_set: bool):
    """Returns a partial failure response where the given operations failed."""
    response = self.ads_client.get_type("MutateGoogleAdsResponse")
    for index in range(len(self.operations)):
      response.mutate_operation_responses.append(
          self._failure(index, empty_result_set=empty_result_set)
          if index in failed_indexes
          else self._success(index)
      )
    if failed_indexes:
      failure = self.ads_client.get_type("GoogleAdsFailure")
      for index in sorted(failed_indexes):
        error = self.ads_client.get_type("GoogleAdsError")
        error.message = f"Operation {index} failed."
        error.location.field_path_elements.append(
            self.ads_client.get_type("ErrorLocation").FieldPathElement(
                field_name="mutate_operations", index=index
            )
        )
        error.location.field_path_elements.append(
            self.ads_client.get_type("ErrorLocation").FieldPathElement(
                field_name="asset_operation"
            )
        )
        failure.errors.append(error)
      partial_failure_error = response.partial_failure_error
      partial_failure_error.code = 3
      partial_failure_error.details.add(value=type(failure).serialize(failure))
    return response

  def _process(self, response):
    return self.ad_service.process_asset_results(
        response,
        self.operations,
        self.row_mapping,
        data_references.SheetNames.assets,
    )

  def test_all_rows_uploaded(self):
    results = self._process(self._response(set(), empty_result_set=False))

    self.assertEqual(
        {row: result["status"] for row, result in results.items()},
        {
            0: data_references.RowStatus.uploaded,
            1: data_references.RowStatus.uploaded,
        },
    )
    self.assertEqual(
        results[0]["asset_group_asset"],
        f"customers/{_CUSTOMER_ID}/assetGroupAssets/1~101~HEADLINE",
    )

  def test_first_row_fails_and_second_row_is_uploaded(self):
    for empty_result_set in (True, False):
      with self.subTest(empty_result_set=empty_result_set):
        results = self._process(
            self._response({0, 1}, empty_result_set=empty_result_set)
        )

        self.assertEqual(results[0]["status"], data_references.RowStatus.error)
        self.assertIn("Operation 1 failed.", results[0]["message"])
        self.assertEqual(results[0]["asset_group_asset"], "")
        self.assertEqual(
            results[1]["status"], data_references.RowStatus.uploaded
        )
        self.assertEqual(
            results[1]["asset_group_asset"],
            f"customers/{_CUSTOMER_ID}/assetGroupAssets/1~103~HEADLINE",
        )

  def test_only_the_first_row_link_fails(self):
    results = self._process(self._response({1}, empty_result_set=False))

    self.assertEqual(results[0]["status"], data_references.RowStatus.error)
    self.assertIn("Operation 1 failed.", results[0]["message"])
    self.assertEqual(results[1]["status"], data_references.RowStatus.uploaded)

  def test_second_row_fails_and_first_row_is_uploaded(self):
    results = self._process(self._response({2, 3}, empty_result_set=False))

    self.assertEqual(results[0]["status"], data_references.RowStatus.uploaded)
    self.assertEqual(results[1]["status"], data_references.RowStatus.error)
    self.assertIn("Operation 3 failed.", results[1]["message"])


if __name__ == "__main__":
  unittest.main()
