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
"""Tests for the row results and retries of Delete.

The requests and responses are built with a real Google Ads API client for the
version the Cloud Function uses. No request is sent.
"""

import unittest
from unittest import mock

import ads_api
import asset_deletion
import data_references
from google.ads.googleads import client
from google.ads.googleads.v26.errors.types import database_error
from google.ads.googleads.v26.errors.types import resource_access_denied_error
from google.auth import credentials
import main

_CUSTOMER_ID = "1234567890"
_TEMPORARY = "temporary"
_LASTING = "lasting"
# Sheet rows of the three operations; not next to each other on purpose.
_ROWS = [0, 3, 5]


def _make_ads_client() -> client.GoogleAdsClient:
  """Returns an offline Google Ads API client for the function's version."""
  return client.GoogleAdsClient(
      credentials=credentials.AnonymousCredentials(),
      version=main._API_VERSIONAPI_VERSION,  # pylint: disable=protected-access
      use_proto_plus=True,
  )


@mock.patch.object(asset_deletion.time, "sleep", autospec=True)
class DeleteRowsTest(unittest.TestCase):

  def setUp(self):
    super().setUp()
    self.ads_client = _make_ads_client()
    self.ad_service = ads_api.AdService(self.ads_client)
    self.bulk_mutate = self.enterContext(
        mock.patch.object(self.ad_service, "bulk_mutate", autospec=True)
    )
    self.sheet_service = mock.Mock()
    self.deletion_service = asset_deletion.AssetDeletionService(
        self.ads_client, self.ad_service, self.sheet_service
    )
    self.operations = [
        self.deletion_service.delete_asset(
            f"customers/{_CUSTOMER_ID}/assetGroupAssets/1~{index}~HEADLINE"
        )
        for index in range(3)
    ]

  def _error(self, index, outcome):
    """Returns a row error for the operation at index."""
    error = self.ads_client.get_type("GoogleAdsError")
    error.message = f"{outcome} error at {index}"
    if outcome == _TEMPORARY:
      error.error_code.database_error = (
          database_error.DatabaseErrorEnum.DatabaseError.CONCURRENT_MODIFICATION
      )
    else:
      error.error_code.resource_access_denied_error = (
          resource_access_denied_error.ResourceAccessDeniedErrorEnum.ResourceAccessDeniedError.WRITE_ACCESS_DENIED
      )
    location_type = self.ads_client.get_type("ErrorLocation")
    error.location.field_path_elements.append(
        location_type.FieldPathElement(
            field_name="mutate_operations", index=index
        )
    )
    return error

  def _response(self, operations, outcomes):
    """Returns the response to operations with the given outcome per index.

    Args:
      operations: The operations that were sent.
      outcomes: Mapping of operation indexes to _TEMPORARY or _LASTING. Missing
        indexes succeed.
    """
    response = self.ads_client.get_type("MutateGoogleAdsResponse")
    failure = self.ads_client.get_type("GoogleAdsFailure")
    for index, operation in enumerate(operations):
      result = self.ads_client.get_type("MutateOperationResponse")
      if index in outcomes:
        failure.errors.append(self._error(index, outcomes[index]))
      else:
        result.asset_group_asset_result.resource_name = (
            operation.asset_group_asset_operation.remove
        )
      response.mutate_operation_responses.append(result)
    if failure.errors:
      response.partial_failure_error.code = 3
      response.partial_failure_error.details.add(
          value=type(failure).serialize(failure)
      )
    return response

  def _delete(self, customer_id=_CUSTOMER_ID):
    return self.deletion_service.process_api_deletion_operations(
        {customer_id: self.operations}, {customer_id: _ROWS}
    )

  def _sent_operations(self, call_number):
    return list(self.bulk_mutate.call_args_list[call_number].args[0])

  def test_first_row_failure_keeps_the_other_rows_results(self, sleep):
    self.bulk_mutate.return_value = (
        self._response(self.operations, {0: _LASTING}),
        None,
    )

    rows_for_removal, errors = self._delete()

    self.assertEqual(rows_for_removal, [5, 3])
    self.assertEqual(list(errors), [0])
    self.assertEqual(errors[0]["status"], data_references.RowStatus.uploaded)
    self.assertIn("lasting error at 0", errors[0]["message"])
    self.assertEqual(
        errors[0]["asset_group_asset"],
        self.operations[0].asset_group_asset_operation.remove,
    )
    self.bulk_mutate.assert_called_once()
    sleep.assert_not_called()

  def test_sends_only_the_row_with_a_temporary_failure_again(self, sleep):
    first = self._response(self.operations, {0: _LASTING, 1: _TEMPORARY})
    second = self._response(self.operations[1:2], {})
    self.bulk_mutate.side_effect = [(first, None), (second, None)]

    rows_for_removal, errors = self._delete()

    self.assertEqual(self._sent_operations(1), self.operations[1:2])
    self.assertEqual(rows_for_removal, [5, 3])
    self.assertEqual(list(errors), [0])
    sleep.assert_called_once()

  def test_does_not_send_a_row_with_a_lasting_failure_again(self, sleep):
    self.bulk_mutate.return_value = (
        self._response(self.operations, {1: _LASTING, 2: _LASTING}),
        None,
    )

    rows_for_removal, errors = self._delete()

    self.bulk_mutate.assert_called_once()
    self.assertEqual(rows_for_removal, [0])
    self.assertIn("lasting error at 1", errors[3]["message"])
    self.assertIn("lasting error at 2", errors[5]["message"])
    sleep.assert_not_called()

  def test_gives_up_after_the_last_attempt(self, sleep):
    self.bulk_mutate.side_effect = lambda operations, *_: (
        self._response(
            operations,
            {
                index: _TEMPORARY
                for index, operation in enumerate(operations)
                if operation == self.operations[2]
            },
        ),
        None,
    )

    rows_for_removal, errors = self._delete()

    self.assertEqual(self.bulk_mutate.call_count, ads_api.MAX_ATTEMPTS)
    self.assertEqual(sleep.call_count, ads_api.MAX_ATTEMPTS - 1)
    self.assertEqual(rows_for_removal, [3, 0])
    self.assertIn("temporary error at 0", errors[5]["message"])

  def test_keeps_the_row_errors_when_a_later_attempt_is_rejected(self, sleep):
    del sleep  # Unused.
    first = self._response(self.operations, {1: _TEMPORARY})
    self.bulk_mutate.side_effect = [(first, None), (None, "Rejected")]

    rows_for_removal, errors = self._delete()

    self.assertEqual(rows_for_removal, [5, 0])
    self.assertIn("temporary error at 1", errors[3]["message"])

  def test_rejected_request_writes_the_error_to_each_row(self, sleep):
    del sleep  # Unused.
    self.bulk_mutate.return_value = (None, "Rejected")

    rows_for_removal, errors = self._delete()

    self.assertEqual(rows_for_removal, [])
    self.assertEqual(sorted(errors), _ROWS)
    for row, operation in zip(_ROWS, self.operations):
      self.assertIn("Rejected", errors[row]["message"])
      self.assertEqual(
          errors[row]["asset_group_asset"],
          operation.asset_group_asset_operation.remove,
      )

  def test_unknown_account_writes_an_error_to_each_row(self, sleep):
    del sleep  # Unused.
    rows_for_removal, errors = self._delete(customer_id=None)

    self.bulk_mutate.assert_not_called()
    self.assertEqual(rows_for_removal, [])
    self.assertIn("isn't in the CustomerList", errors[3]["message"])

  def test_asset_deletion_writes_errors_and_marks_deleted_rows(self, sleep):
    del sleep  # Unused.
    resource_names = [
        operation.asset_group_asset_operation.remove
        for operation in self.operations
    ]
    sheet_rows = [
        ["UPLOADED", "TRUE", "Customer"] + [""] * 8 + [operation_name]
        for operation_name in resource_names
    ]
    sheet_rows.insert(1, [])  # A blank row is skipped.
    self.bulk_mutate.return_value = (
        self._response(self.operations, {0: _LASTING}),
        None,
    )

    with mock.patch.object(
        asset_deletion.utils, "retrieve_customer_id", return_value=_CUSTOMER_ID
    ):
      self.deletion_service.asset_deletion(sheet_rows)

    call = self.sheet_service.bulk_update_sheet_status.call_args
    self.assertEqual(
        call.kwargs["checkbox_col_id"], data_references.Assets.delete_asset
    )
    updates = call.args[4]
    self.assertEqual(sorted(updates), [0, 2, 3])
    self.assertEqual(updates[0]["status"], data_references.RowStatus.uploaded)
    self.assertNotIn("checked", updates[0])
    for row, resource_name in ((2, resource_names[1]), (3, resource_names[2])):
      self.assertEqual(
          updates[row],
          {
              "status": data_references.RowStatus.deleted,
              "message": "",
              "asset_group_asset": resource_name,
              "checked": False,
          },
      )
    self.sheet_service.remove_sheet_rows.assert_not_called()


if __name__ == "__main__":
  unittest.main()
