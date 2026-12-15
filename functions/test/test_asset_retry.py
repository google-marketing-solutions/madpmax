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
"""Tests for sending Assets rows again after a temporary row failure.

The requests and responses are built with a real Google Ads API client for the
version the Cloud Function uses. No request is sent.
"""

import unittest
from unittest import mock

import ads_api
import asset_creation
import data_references
from google.ads.googleads import client
from google.ads.googleads.v26.errors.types import database_error
from google.ads.googleads.v26.errors.types import string_length_error
from google.auth import credentials
import main

_CUSTOMER_ID = "1234567890"
_TEMPORARY = "temporary"
_LASTING = "lasting"


def _make_ads_client() -> client.GoogleAdsClient:
  """Returns an offline Google Ads API client for the function's version."""
  return client.GoogleAdsClient(
      credentials=credentials.AnonymousCredentials(),
      version=main._API_VERSIONAPI_VERSION,  # pylint: disable=protected-access
      use_proto_plus=True,
  )


@mock.patch.object(asset_creation.time, "sleep", autospec=True)
class SendAgainTest(unittest.TestCase):

  def setUp(self):
    super().setUp()
    self.ads_client = _make_ads_client()
    self.ad_service = ads_api.AdService(self.ads_client)
    self.bulk_mutate = self.enterContext(
        mock.patch.object(self.ad_service, "bulk_mutate", autospec=True)
    )
    self.asset_service = asset_creation.AssetService(
        self.ads_client, self.ad_service, mock.Mock(), mock.Mock()
    )
    self.operations = []
    self.row_mapping = {}
    for row in range(3):
      asset_name = f"customers/{_CUSTOMER_ID}/assets/-{row + 1}"
      asset_operation = self.ads_client.get_type("MutateOperation")
      asset_operation.asset_operation.create.resource_name = asset_name
      link_operation = self.ads_client.get_type("MutateOperation")
      link_operation.asset_group_asset_operation.create.asset = asset_name
      self.operations += [asset_operation, link_operation]
      self.row_mapping[asset_name] = row

  def _error(self, index, outcome):
    """Returns a row error for the operation at index."""
    error = self.ads_client.get_type("GoogleAdsError")
    error.message = f"{outcome} error at {index}"
    if outcome == _TEMPORARY:
      error.error_code.database_error = (
          database_error.DatabaseErrorEnum.DatabaseError.CONCURRENT_MODIFICATION
      )
    else:
      error.error_code.string_length_error = (
          string_length_error.StringLengthErrorEnum.StringLengthError.TOO_LONG
      )
    location_type = self.ads_client.get_type("ErrorLocation")
    error.location.field_path_elements.append(
        location_type.FieldPathElement(
            field_name="mutate_operations", index=index
        )
    )
    error.location.field_path_elements.append(
        location_type.FieldPathElement(field_name="asset_operation")
    )
    return error

  def _response(self, operations, outcomes):
    """Returns the response to operations with the given outcomes per index.

    Args:
      operations: The operations that were sent.
      outcomes: Mapping of operation indexes to their errors, as a string or a
        tuple of _TEMPORARY and _LASTING. Missing indexes succeed.
    """
    response = self.ads_client.get_type("MutateGoogleAdsResponse")
    failure = self.ads_client.get_type("GoogleAdsFailure")
    for index, operation in enumerate(operations):
      result = self.ads_client.get_type("MutateOperationResponse")
      errors = outcomes.get(index, ())
      if isinstance(errors, str):
        errors = (errors,)
      if errors:
        failure.errors.extend(self._error(index, error) for error in errors)
      elif operation.asset_group_asset_operation.create.asset:
        result.asset_group_asset_result.resource_name = (
            f"customers/{_CUSTOMER_ID}/assetGroupAssets/1~{index}~HEADLINE"
        )
      else:
        result.asset_result.resource_name = (
            f"customers/{_CUSTOMER_ID}/assets/{500 + index}"
        )
      response.mutate_operation_responses.append(result)
    if failure.errors:
      response.partial_failure_error.code = 3
      response.partial_failure_error.details.add(
          value=type(failure).serialize(failure)
      )
    return response

  def _upload(self):
    return self.asset_service._upload_customer_assets(  # pylint: disable=protected-access
        _CUSTOMER_ID, self.operations, self.row_mapping
    )

  def _sent_operations(self, call_number):
    return list(self.bulk_mutate.call_args_list[call_number].args[0])

  def test_sends_only_the_row_with_a_temporary_failure_again(self, sleep):
    first = self._response(self.operations, {4: _TEMPORARY, 5: _TEMPORARY})
    second_operations = self.operations[4:6]
    second = self._response(second_operations, {})
    self.bulk_mutate.side_effect = [(first, None), (second, None)]

    results = self._upload()

    self.assertEqual(self._sent_operations(1), second_operations)
    self.assertEqual(
        {row: result["status"] for row, result in results.items()},
        {row: data_references.RowStatus.uploaded for row in range(3)},
    )
    sleep.assert_called_once()

  def test_does_not_send_a_row_with_a_lasting_failure_again(self, sleep):
    self.bulk_mutate.return_value = (
        self._response(self.operations, {2: _LASTING, 3: _LASTING}),
        None,
    )

    results = self._upload()

    self.bulk_mutate.assert_called_once()
    self.assertEqual(results[1]["status"], data_references.RowStatus.error)
    self.assertIn("lasting error", results[1]["message"])
    self.assertEqual(results[0]["status"], data_references.RowStatus.uploaded)
    sleep.assert_not_called()

  def test_does_not_send_a_row_whose_asset_failed_for_good(self, sleep):
    del sleep  # Unused.
    self.bulk_mutate.return_value = (
        self._response(self.operations, {0: _LASTING, 1: _TEMPORARY}),
        None,
    )

    results = self._upload()

    self.bulk_mutate.assert_called_once()
    self.assertEqual(results[0]["status"], data_references.RowStatus.error)

  def test_an_operation_with_any_lasting_error_is_not_temporary(self, sleep):
    del sleep  # Unused.
    response = self._response(
        self.operations,
        {0: (_TEMPORARY, _LASTING), 1: _TEMPORARY, 2: _LASTING},
    )

    self.assertEqual(
        self.ad_service.failed_operations(response),
        {0: False, 1: True, 2: False},
    )

  def test_sends_only_the_link_when_the_asset_was_created(self, sleep):
    del sleep  # Unused.
    first = self._response(self.operations, {1: _TEMPORARY})
    self.bulk_mutate.side_effect = lambda operations, *_: (
        (first, None)
        if self.bulk_mutate.call_count == 1
        else (self._response(operations, {}), None)
    )

    results = self._upload()

    (link,) = self._sent_operations(1)
    self.assertEqual(
        link.asset_group_asset_operation.create.asset,
        f"customers/{_CUSTOMER_ID}/assets/500",
    )
    self.assertEqual(results[0]["status"], data_references.RowStatus.uploaded)
    self.assertEqual(
        results[0]["asset_group_asset"],
        f"customers/{_CUSTOMER_ID}/assetGroupAssets/1~0~HEADLINE",
    )
    # The operation of the first attempt is not changed.
    self.assertEqual(
        self.operations[1].asset_group_asset_operation.create.asset,
        f"customers/{_CUSTOMER_ID}/assets/-1",
    )

  def test_gives_up_after_three_attempts(self, sleep):
    self.bulk_mutate.side_effect = lambda operations, *_: (
        self._response(
            operations,
            {
                index: _TEMPORARY
                for index, operation in enumerate(operations)
                if operation in self.operations[:2]
            },
        ),
        None,
    )

    results = self._upload()

    self.assertEqual(self.bulk_mutate.call_count, 3)
    self.assertEqual(sleep.call_count, 2)
    self.assertEqual(results[0]["status"], data_references.RowStatus.error)
    self.assertEqual(results[2]["status"], data_references.RowStatus.uploaded)

  def test_keeps_the_row_errors_when_a_later_attempt_is_rejected(self, sleep):
    del sleep  # Unused.
    first = self._response(self.operations, {0: _TEMPORARY, 1: _TEMPORARY})
    self.bulk_mutate.side_effect = [(first, None), (None, "Rejected")]

    results = self._upload()

    self.assertEqual(results[0]["status"], data_references.RowStatus.error)
    self.assertEqual(results[1]["status"], data_references.RowStatus.uploaded)

  def test_raises_when_the_first_attempt_is_rejected(self, sleep):
    del sleep  # Unused.
    self.bulk_mutate.return_value = (None, "Rejected")

    with self.assertRaisesRegex(ValueError, "Couldn't update Assets"):
      self._upload()


if __name__ == "__main__":
  unittest.main()
