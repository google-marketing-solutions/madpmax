# Copyright 2024 Google LLC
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
"""Tests for Asset Creation."""

import unittest
from unittest import mock
from asset_creation import AssetService
from asset_group_creation import _BRAND_GUIDELINES_NOTE  # pylint: disable=g-importing-member
from asset_group_creation import AssetGroupService
import data_references
from google.ads.googleads import client
from google.ads.googleads import errors
from google.auth import credentials
import main
import pytest

_CAMPAIGN_DETAILS = ("Test account", "1234567890", "Test campaign", "111")


# Run this test from funtions folder with:
# python -m pytest tests/test_asset_group_creation.py
@pytest.mark.parametrize(
    "asset_group_name,asset_group_status,asset_group_final_url,asset_group_mobile_url,error",
    [
        (
            "",
            "SUCCESS",
            "http://example",
            "http://mobile_example",
            "Asset Group Name is required to create an Asset Group",
        ),
        (
            "AGN",
            "",
            "http://example",
            "http://mobile_example",
            "Status is required to create an Asset Group",
        ),
        (
            "AGN",
            data_references.ApiStatus.paused,
            "",
            "http://mobile_example",
            "Final URL is required to create an Asset Group",
        ),
        (
            "AGN",
            "SUCCESS",
            "http://example",
            "http://mobile_example",
            "Status 'SUCCESS' should be either ENABLED or PAUSED",
        ),
    ],
)
@mock.patch("validators.url")
def test_create_asset_group_return_error_on_invalid_input(
    mock_validators_url,
    asset_group_name,
    asset_group_status,
    asset_group_final_url,
    asset_group_mobile_url,
    error,
):
  mock_validators_url.return_value = True
  google_ads_service = mock.MagicMock()
  _google_ads_client = mock.Mock()
  sheet_service = mock.MagicMock()
  asset_service = mock.MagicMock()
  asset_group_service = AssetGroupService(
      google_ads_service, sheet_service, asset_service, _google_ads_client
  )

  with pytest.raises(ValueError, match=error):
    asset_group_service.create_asset_group(
        asset_group_name,
        asset_group_status,
        asset_group_final_url,
        asset_group_mobile_url,
        "test_path1",
        "test_path2",
        "asset_group_id",
        "campaign_id",
        "customer_id",
    )


# Run this part with: python -m unittest tests/test_asset_group_creation.py
class TestAssetGroupService(unittest.TestCase):

  def setUp(self):
    self.google_ads_service = mock.Mock()
    self._google_ads_client = mock.Mock()
    self.sheet_service = mock.MagicMock()
    self.asset_service = mock.Mock()
    self._google_ads_client.enums.AssetGroupStatusEnum = {
        data_references.ApiStatus.paused: data_references.ApiStatus.paused
    }
    self.asset_group_service = AssetGroupService(
        self.google_ads_service,
        self.sheet_service,
        self.asset_service,
        self._google_ads_client,
    )
    self.campaign_path = "Fantastic campaign path"
    self.asset_group_path = "What an asset group path!"
    self._google_ads_client.get_service(
        "CampaignService"
    ).campaign_path.return_value = self.campaign_path
    self._google_ads_client.get_service(
        "AssetGroupService"
    ).asset_group_path.return_value = self.asset_group_path

    self.test_asset_group_row = [
        "",
        "SUCCESS",
        "Test AN",
        "Test Campaign 1",
        "Test Asset Group 1",
        data_references.ApiStatus.paused,
        "https://www.example.com",
        "https://www.example.com",
        "Test Path 1",
        "Test Path 2",
        "Text 1",
        "Text 2",
        "Text 3",
        "Text 4",
        "Text 5",
        "Text 6",
        "Text 7",
        "https://example.com",
        "https://square.com",
        "https://logo.com",
    ]

  def test_compile_campaign_alias_return_alias_when_get_data(self):
    input_sheet_row = [
        "",
        "SUCCESS",
        "customer1",
        "test_camapign",
        "AssetGroup1",
        "ENABLED",
        "http://example",
    ]
    result = self.asset_group_service.compile_campaign_alias(input_sheet_row)

    self.assertEqual(result, "customer1;test_camapign")

  @mock.patch("validators.url")
  def test_create_asset_group_return_error_on_invalid_url(
      self, mock_validators_url
  ):
    asset_group_final_url = "Final.com"
    mock_validators_url.return_value = False

    with self.assertRaisesRegex(
        ValueError, f"Final URL '{asset_group_final_url}' is not a valid URL"
    ):
      self.asset_group_service.create_asset_group(
          "asset_group_name",
          data_references.ApiStatus.paused,
          asset_group_final_url,
          "asset_group_mobile_url",
          "test_path1",
          "test_path2",
          "asset_group_id",
          "campaign_id",
          "customer_id",
      )

  @mock.patch("validators.url")
  def test_create_asset_group_creates_correct_name(self, mock_validators_url):
    mock_validators_url.return_value = True

    result = self.asset_group_service.create_asset_group(
        "AGN",
        data_references.ApiStatus.paused,
        "final.com",
        "mobile_url.com",
        "test_path1",
        "test_path2",
        "123456Id",
        "Campaign1",
        "customer_number_1",
    )

    self.assertEqual(result.asset_group_operation.create.name, "AGN")

  @mock.patch("validators.url")
  def test_create_asset_group_creates_correct_status(self, mock_validators_url):
    mock_validators_url.return_value = True
    result = self.asset_group_service.create_asset_group(
        "AGN",
        data_references.ApiStatus.paused,
        "final.com",
        "mobile_url.com",
        "test_path1",
        "test_path2",
        "123456Id",
        "Campaign1",
        "customer_number_1",
    )
    self.assertEqual(
        result.asset_group_operation.create.status,
        data_references.ApiStatus.paused
    )

  @mock.patch("validators.url")
  def test_create_asset_group_creates_correct_group_path1(
      self, mock_validators_url
  ):
    mock_validators_url.return_value = True

    result = self.asset_group_service.create_asset_group(
        "AGN",
        data_references.ApiStatus.paused,
        "final.com",
        "mobile_url.com",
        "test_path1",
        "test_path2",
        "123456Id",
        "Campaign1",
        "customer_number_1",
    )
    self.assertEqual(
        result.asset_group_operation.create.path1, "test_path1"
    )

  @mock.patch("validators.url")
  def test_create_asset_group_creates_correct_group_path2(
      self, mock_validators_url
  ):
    mock_validators_url.return_value = True

    result = self.asset_group_service.create_asset_group(
        "AGN",
        data_references.ApiStatus.paused,
        "final.com",
        "mobile_url.com",
        "test_path1",
        "test_path2",
        "123456Id",
        "Campaign1",
        "customer_number_1",
    )
    self.assertEqual(
        result.asset_group_operation.create.path2, "test_path2"
    )

  @mock.patch("validators.url")
  def test_create_asset_group_return_error_on_too_long_path1(
      self, mock_validators_url
  ):
    asset_group_path_1 = "asset_group_test_path_1"
    mock_validators_url.return_value = True

    with self.assertRaisesRegex(
        ValueError,
        f"Display path 1 '{asset_group_path_1}' has more than 15 characters",
    ):
      self.asset_group_service.create_asset_group(
          "AGN",
          data_references.ApiStatus.paused,
          "final.com",
          "mobile_url.com",
          asset_group_path_1,
          "test_path2",
          "asset_group_id",
          "campaign_id",
          "customer_id",
      )

  @mock.patch("validators.url")
  def test_create_asset_group_return_error_on_too_long_path2(
      self, mock_validators_url
  ):
    asset_group_path_2 = "asset_group_test_path_2"
    mock_validators_url.return_value = True

    with self.assertRaisesRegex(
        ValueError,
        f"Display path 2 '{asset_group_path_2}' has more than 15 characters",
    ):
      self.asset_group_service.create_asset_group(
          "AGN",
          data_references.ApiStatus.paused,
          "final.com",
          "mobile_url.com",
          "test_path1",
          asset_group_path_2,
          "asset_group_id",
          "campaign_id",
          "customer_id",
      )

  @mock.patch("validators.url")
  def test_create_asset_group_creates_correct_resource_name(
      self, mock_validators_url
  ):
    mock_validators_url.return_value = True

    result = self.asset_group_service.create_asset_group(
        "AGN",
        data_references.ApiStatus.paused,
        "final.com",
        "mobile_url.com",
        "test_path1",
        "test_path2",
        "123456Id",
        "Campaign1",
        "customer_number_1",
    )
    self.assertEqual(
        result.asset_group_operation.create.resource_name, self.asset_group_path
    )

  @mock.patch("validators.url")
  def test_create_asset_group_creates_correct_campaign_for_asset_group(
      self, mock_validators_url
  ):
    mock_validators_url.return_value = True

    result = self.asset_group_service.create_asset_group(
        "AGN",
        data_references.ApiStatus.paused,
        "final.com",
        "mobile_url.com",
        "test_path1",
        "test_path2",
        "123456Id",
        "Campaign1",
        "customer_number_1",
    )
    self.assertEqual(
        result.asset_group_operation.create.campaign, self.campaign_path
    )

  @mock.patch("asset_group_creation.AssetGroupService.create_asset_group")
  def test_generate_mandatory_assets_for_asset_group_calls_create_asset_group(
      self,
      mock_create_asset_group,
  ):
    self.asset_group_service.generate_mandatory_assets_for_asset_group(
        self.test_asset_group_row,
        "asset/id/1",
        "asset/group/name/1",
        ["Test AN", "12345", "Test Campaign 1", "Campaign id"],
    )
    mock_create_asset_group.assert_called_once_with(
        "asset/group/name/1",
        data_references.ApiStatus.paused,
        "https://www.example.com",
        "https://www.example.com",
        "Test Path 1",
        "Test Path 2",
        "asset/id/1",
        "Campaign id",
        "12345",
    )


def _make_ads_client() -> client.GoogleAdsClient:
  """Returns an offline Google Ads API client for the function's version."""
  return client.GoogleAdsClient(
      credentials=credentials.AnonymousCredentials(),
      version=main._API_VERSIONAPI_VERSION,  # pylint: disable=protected-access
      use_proto_plus=True,
  )


def _make_asset_group_row() -> list[str]:
  """Returns a valid NewAssetGroups row (columns A to T)."""
  return [
      "",
      "",
      "Test account",
      "Test campaign",
      "Test asset group",
      data_references.ApiStatus.paused,
      "https://www.example.com",
      "https://m.example.com",
      "path1",
      "path2",
      "Headline 1",
      "Headline 2",
      "Headline 3",
      "Description 1",
      "Description 2",
      "Long headline",
      "Business name",
      "https://www.example.com/marketing.png",
      "https://www.example.com/square.png",
      "https://www.example.com/logo.png",
  ]


def _operation_type(operation) -> str:
  """Returns which operation a MutateOperation holds, like "asset_operation"."""
  return type(operation).pb(operation).WhichOneof("operation")


class AssetGroupOperationsTest(unittest.TestCase):
  """Builds real operations with an offline client. No request is sent."""

  def setUp(self):
    super().setUp()
    ads_client = _make_ads_client()
    self.google_ads_service = mock.Mock()
    self.google_ads_service.is_brand_guidelines_enabled.return_value = False
    self.sheet_service = mock.MagicMock()
    drive_service = mock.Mock()
    drive_service.download_asset_content.return_value = b"image bytes"
    asset_service = AssetService(
        ads_client, self.google_ads_service, self.sheet_service, drive_service
    )
    self.asset_group_service = AssetGroupService(
        self.google_ads_service, self.sheet_service, asset_service, ads_client
    )

  def _generate_operations(self, row):
    return self.asset_group_service.generate_mandatory_assets_for_asset_group(
        row, -1000, "Test asset group", _CAMPAIGN_DETAILS
    )

  def test_puts_the_asset_group_first_then_all_assets_then_all_links(self):
    operations = self._generate_operations(_make_asset_group_row())

    self.assertEqual(
        [_operation_type(operation) for operation in operations],
        ["asset_group_operation"]
        + ["asset_operation"] * 10
        + ["asset_group_asset_operation"] * 10,
    )

  def test_links_each_new_asset_to_the_new_asset_group(self):
    operations = self._generate_operations(_make_asset_group_row())

    asset_group = operations[0].asset_group_operation.create
    assets = [
        operation.asset_operation.create for operation in operations[1:11]
    ]
    links = [
        operation.asset_group_asset_operation.create
        for operation in operations[11:]
    ]
    self.assertEqual(
        [link.asset for link in links],
        [asset.resource_name for asset in assets],
    )
    self.assertEqual(
        {link.asset_group for link in links}, {asset_group.resource_name}
    )
    self.assertEqual(
        [link.field_type.name for link in links],
        ["HEADLINE"] * 3
        + ["DESCRIPTION"] * 2
        + [
            "LONG_HEADLINE",
            "BUSINESS_NAME",
            "MARKETING_IMAGE",
            "SQUARE_MARKETING_IMAGE",
            "LOGO",
        ],
    )
    self.assertEqual(
        [asset.text_asset.text for asset in assets[:7]],
        _make_asset_group_row()[10:17],
    )

  def test_creates_the_text_assets_in_the_same_request(self):
    self._generate_operations(_make_asset_group_row())

    # Nothing is sent to Google Ads before the one request with all
    # operations, so a failed asset group leaves no assets behind.
    self.assertEqual(self.google_ads_service.mock_calls, [])

  def test_mobile_url_is_optional(self):
    row = _make_asset_group_row()
    row[data_references.newAssetGroupsColumnMap.MOBILE_URL] = ""

    asset_group = self._generate_operations(row)[0].asset_group_operation.create

    self.assertEqual(list(asset_group.final_urls), ["https://www.example.com"])
    self.assertEqual(list(asset_group.final_mobile_urls), [])

  def test_display_path_2_needs_display_path_1(self):
    row = _make_asset_group_row()
    row[data_references.newAssetGroupsColumnMap.PATH1] = ""

    with self.assertRaisesRegex(ValueError, "Display path 2 needs a display"):
      self._generate_operations(row)

  def test_row_with_a_missing_value_gets_an_error_and_next_rows_go_on(self):
    bad_row = _make_asset_group_row()
    bad_row[data_references.newAssetGroupsColumnMap.HEADLINE2] = ""
    self.sheet_service.get_sheet_row.return_value = _CAMPAIGN_DETAILS
    self.google_ads_service.bulk_mutate.return_value = (None, "Ads API error")

    self.asset_group_service.process_asset_group_data_and_create(
        [bad_row, _make_asset_group_row()], [list(_CAMPAIGN_DETAILS)]
    )

    self.google_ads_service.bulk_mutate.assert_called_once()
    updates = self.sheet_service.variable_update_sheet_status.call_args_list
    self.assertEqual(
        [
            (update.args[0], update.kwargs["error_message"])
            for update in updates
        ],
        [
            (0, "Asset text is required to create a HEADLINE Asset"),
            (1, "Ads API error"),
        ],
    )

  def test_row_without_a_campaign_gets_an_error_and_next_rows_go_on(self):
    self.sheet_service.get_sheet_row.side_effect = [None, _CAMPAIGN_DETAILS]
    self.google_ads_service.bulk_mutate.return_value = (None, "Ads API error")

    self.asset_group_service.process_asset_group_data_and_create(
        [_make_asset_group_row(), _make_asset_group_row()],
        [list(_CAMPAIGN_DETAILS)],
    )

    self.google_ads_service.bulk_mutate.assert_called_once()
    updates = self.sheet_service.variable_update_sheet_status.call_args_list
    self.assertEqual(
        updates[0].kwargs["error_message"],
        "No Campaign details for this Asset Group",
    )


class BrandGuidelinesTest(unittest.TestCase):
  """Asset groups on campaigns with brand guidelines. No request is sent."""

  def setUp(self):
    super().setUp()
    self.ads_client = _make_ads_client()
    self.google_ads_service = mock.Mock()
    self.google_ads_service.is_brand_guidelines_enabled.return_value = True
    self.google_ads_service.bulk_mutate.return_value = (mock.MagicMock(), "")
    self.sheet_service = mock.MagicMock()
    self.sheet_service.get_sheet_row.return_value = _CAMPAIGN_DETAILS
    drive_service = mock.Mock()
    drive_service.download_asset_content.return_value = b"image bytes"
    asset_service = AssetService(
        self.ads_client,
        self.google_ads_service,
        self.sheet_service,
        drive_service,
    )
    self.asset_group_service = AssetGroupService(
        self.google_ads_service,
        self.sheet_service,
        asset_service,
        self.ads_client,
    )

  def _upload(self, rows):
    self.asset_group_service.process_asset_group_data_and_create(
        rows, [list(_CAMPAIGN_DETAILS)]
    )
    return [
        (update.args[0], update.args[3], update.kwargs["error_message"])
        for update in (
            self.sheet_service.variable_update_sheet_status.call_args_list
        )
    ]

  def test_leaves_out_business_name_and_logo(self):
    operations = (
        self.asset_group_service.generate_mandatory_assets_for_asset_group(
            _make_asset_group_row(),
            -1000,
            "Test asset group",
            _CAMPAIGN_DETAILS,
            brand_guidelines_enabled=True,
        )
    )

    links = [
        operation.asset_group_asset_operation.create.field_type.name
        for operation in operations
        if _operation_type(operation) == "asset_group_asset_operation"
    ]
    self.assertEqual(len(operations), 1 + 8 + 8)
    self.assertNotIn("BUSINESS_NAME", links)
    self.assertNotIn("LOGO", links)

  def test_uploads_with_a_note_when_business_name_or_logo_is_filled_in(self):
    updates = self._upload([_make_asset_group_row()])

    self.google_ads_service.is_brand_guidelines_enabled.assert_called_once_with(
        _CAMPAIGN_DETAILS[1], _CAMPAIGN_DETAILS[3]
    )
    self.assertEqual(
        updates,
        [(0, data_references.RowStatus.uploaded, _BRAND_GUIDELINES_NOTE)],
    )

  def test_uploads_without_a_note_when_both_are_blank(self):
    row = _make_asset_group_row()
    row[data_references.newAssetGroupsColumnMap.BUSINESS_NAME] = ""
    # A blank logo is the last cell, so the Sheets API leaves it out.
    del row[data_references.newAssetGroupsColumnMap.LOGO]

    updates = self._upload([row])

    self.assertEqual(updates, [(0, data_references.RowStatus.uploaded, "")])

  def test_reads_the_setting_once_per_campaign(self):
    self._upload([_make_asset_group_row(), _make_asset_group_row()])

    self.google_ads_service.is_brand_guidelines_enabled.assert_called_once()
    self.assertEqual(self.google_ads_service.bulk_mutate.call_count, 2)

  def test_failed_lookup_gets_a_row_error_and_next_rows_go_on(self):
    error = self.ads_client.get_type("GoogleAdsError")
    error.message = "Quota exceeded."
    failure = self.ads_client.get_type("GoogleAdsFailure")
    failure.errors.append(error)
    self.google_ads_service.is_brand_guidelines_enabled.side_effect = [
        errors.GoogleAdsException(None, None, failure, "request-1"),
        False,
    ]
    self.sheet_service.get_sheet_row.side_effect = [
        _CAMPAIGN_DETAILS,
        ("Test account", "1234567890", "Other campaign", "222"),
    ]

    updates = self._upload([_make_asset_group_row(), _make_asset_group_row()])

    self.assertEqual(
        updates,
        [
            (
                0,
                data_references.RowStatus.error,
                "Couldn't read the campaign's brand guidelines setting:"
                " Quota exceeded.",
            ),
            (1, data_references.RowStatus.uploaded, ""),
        ],
    )

  def test_skips_empty_rows_quietly(self):
    self._upload([[], ["", "SUCCESS"]])

    self.google_ads_service.is_brand_guidelines_enabled.assert_not_called()
    self.sheet_service.variable_update_sheet_status.assert_not_called()
