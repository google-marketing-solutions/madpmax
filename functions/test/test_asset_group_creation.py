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
from asset_group_creation import _BRAND_GUIDELINES_NOTE
from asset_group_creation import AssetGroupService
import data_references
from google.ads.googleads import client
from google.ads.googleads import errors
from google.auth import credentials
import main
import pytest

_CAMPAIGN_DETAILS = ("Test account", "1234567890", "Test campaign", "111")
_Column = data_references.newAssetGroupsColumnMap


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
  def test_generate_assets_for_asset_group_calls_create_asset_group(
      self,
      mock_create_asset_group,
  ):
    self.asset_group_service.generate_assets_for_asset_group(
        _make_asset_group_row(),
        "asset/id/1",
        "asset/group/name/1",
        ["Test AN", "12345", "Test Campaign 1", "Campaign id"],
    )
    mock_create_asset_group.assert_called_once_with(
        "asset/group/name/1",
        data_references.ApiStatus.paused,
        "https://www.example.com",
        "https://m.example.com",
        "path1",
        "path2",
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


def _make_asset_group_row(**values: str) -> list[str]:
  """Returns a valid NewAssetGroups row (columns A to AT).

  The row has only the required assets, unless more are given.

  Args:
    **values: More cell values by column name, like HEADLINE4="Headline 4".
  """
  cells = {
      _Column.CUSTOMER_NAME: "Test account",
      _Column.CAMPAIGN_NAME: "Test campaign",
      _Column.ASSET_GROUP_NAME: "Test asset group",
      _Column.ASSET_GROUP_STATUS: data_references.ApiStatus.paused,
      _Column.FINAL_URL: "https://www.example.com",
      _Column.MOBILE_URL: "https://m.example.com",
      _Column.PATH1: "path1",
      _Column.PATH2: "path2",
      _Column.HEADLINE1: "Headline 1",
      _Column.HEADLINE2: "Headline 2",
      _Column.HEADLINE3: "Headline 3",
      _Column.DESCRIPTION1: "Description 1",
      _Column.DESCRIPTION2: "Description 2",
      _Column.LONG_HEADLINE: "Long headline",
      _Column.BUSINESS_NAME: "Business name",
      _Column.MARKETING_IMAGE: "https://www.example.com/marketing.png",
      _Column.SQUARE_MARKETING_IMAGE: "https://www.example.com/square.png",
      _Column.LOGO: "https://www.example.com/logo.png",
  }
  cells.update({_Column[name]: value for name, value in values.items()})
  row = [""] * (_Column.CALL_TO_ACTION + 1)
  for column, value in cells.items():
    row[column] = value
  return row


def _make_full_asset_group_row() -> list[str]:
  """Returns a NewAssetGroups row with every asset column filled in."""
  return _make_asset_group_row(
      **{f"HEADLINE{n}": f"Headline {n}" for n in range(4, 16)},
      **{f"DESCRIPTION{n}": f"Description {n}" for n in range(3, 6)},
      **{f"LONG_HEADLINE{n}": f"Long headline {n}" for n in range(2, 6)},
      MORE_MARKETING_IMAGES=(
          "https://www.example.com/marketing2.png\n"
          "https://www.example.com/marketing3.png"
      ),
      MORE_SQUARE_MARKETING_IMAGES="https://www.example.com/square2.png",
      PORTRAIT_MARKETING_IMAGES=(
          "https://www.example.com/portrait1.png\n"
          "https://www.example.com/portrait2.png"
      ),
      MORE_LOGOS="https://www.example.com/logo2.png",
      LANDSCAPE_LOGOS="https://www.example.com/landscape.png",
      YOUTUBE_VIDEOS=(
          "https://www.youtube.com/watch?v=video1\nhttps://youtu.be/video2"
      ),
      CALL_TO_ACTION="Learn more",
  )


def _links(name: str, count: int) -> str:
  """Returns `count` different image links, one per line."""
  return "\n".join(
      f"https://www.example.com/{name}_{n}.png" for n in range(count)
  )


# Link field types for _make_full_asset_group_row, in the order of the links.
_FULL_ROW_FIELD_TYPES = (
    ["HEADLINE"] * 15
    + ["DESCRIPTION"] * 5
    + ["LONG_HEADLINE"] * 5
    + ["BUSINESS_NAME"]
    + ["MARKETING_IMAGE"] * 3
    + ["SQUARE_MARKETING_IMAGE"] * 2
    + ["PORTRAIT_MARKETING_IMAGE"] * 2
    + ["LOGO"] * 2
    + ["LANDSCAPE_LOGO"]
    + ["YOUTUBE_VIDEO"] * 2
    + ["CALL_TO_ACTION_SELECTION"]
)


def _operation_type(operation) -> str:
  """Returns which operation a MutateOperation holds, like "asset_operation"."""
  return type(operation).pb(operation).WhichOneof("operation")


def _link_field_types(operations) -> list[str]:
  """Returns the field type of each asset group link, like "HEADLINE"."""
  return [
      operation.asset_group_asset_operation.create.field_type.name
      for operation in operations
      if _operation_type(operation) == "asset_group_asset_operation"
  ]


class AssetGroupOperationsTest(unittest.TestCase):
  """Builds real operations with an offline client. No request is sent."""

  def setUp(self):
    super().setUp()
    ads_client = _make_ads_client()
    self.google_ads_service = mock.Mock(
        **{"_retrieve_yt_id.side_effect": lambda url: url.rsplit("/", 1)[-1]}
    )
    self.google_ads_service.is_brand_guidelines_enabled.return_value = False
    self.sheet_service = mock.MagicMock()
    self.drive_service = mock.Mock()
    self.drive_service.download_asset_content.return_value = b"image bytes"
    asset_service = AssetService(
        ads_client,
        self.google_ads_service,
        self.sheet_service,
        self.drive_service,
    )
    self.asset_group_service = AssetGroupService(
        self.google_ads_service, self.sheet_service, asset_service, ads_client
    )

  def _generate_operations(self, row):
    return self.asset_group_service.generate_assets_for_asset_group(
        row, -1000, "Test asset group", _CAMPAIGN_DETAILS
    )

  def _upload(self, rows):
    """Uploads the rows and returns (row index, message) for each row."""
    self.sheet_service.get_sheet_row.return_value = _CAMPAIGN_DETAILS
    self.asset_group_service.process_asset_group_data_and_create(
        rows, [list(_CAMPAIGN_DETAILS)]
    )
    return [
        (update.args[0], update.kwargs["error_message"])
        for update in (
            self.sheet_service.variable_update_sheet_status.call_args_list
        )
    ]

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
        [
            "Headline 1",
            "Headline 2",
            "Headline 3",
            "Description 1",
            "Description 2",
            "Long headline",
            "Business name",
        ],
    )

  def test_creates_the_text_assets_in_the_same_request(self):
    self._generate_operations(_make_asset_group_row())

    # Nothing is sent to Google Ads before the one request with all
    # operations, so a failed asset group leaves no assets behind.
    self.assertEqual(self.google_ads_service.mock_calls, [])

  def test_mobile_url_is_optional(self):
    row = _make_asset_group_row(MOBILE_URL="")

    asset_group = self._generate_operations(row)[0].asset_group_operation.create

    self.assertEqual(list(asset_group.final_urls), ["https://www.example.com"])
    self.assertEqual(list(asset_group.final_mobile_urls), [])

  def test_display_path_2_needs_display_path_1(self):
    row = _make_asset_group_row(PATH1="")

    with self.assertRaisesRegex(ValueError, "Display path 2 needs a display"):
      self._generate_operations(row)

  def test_row_with_a_missing_value_gets_an_error_and_next_rows_go_on(self):
    bad_row = _make_asset_group_row(HEADLINE2="")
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

  def test_creates_every_asset_of_a_full_row_in_one_request(self):
    operations = self._generate_operations(_make_full_asset_group_row())

    self.assertEqual(
        [_operation_type(operation) for operation in operations],
        ["asset_group_operation"]
        + ["asset_operation"] * len(_FULL_ROW_FIELD_TYPES)
        + ["asset_group_asset_operation"] * len(_FULL_ROW_FIELD_TYPES),
    )
    self.assertEqual(_link_field_types(operations), _FULL_ROW_FIELD_TYPES)

  def test_reads_the_new_columns(self):
    operations = self._generate_operations(_make_full_asset_group_row())

    assets = [
        operation.asset_operation.create
        for operation in operations
        if _operation_type(operation) == "asset_operation"
    ]
    self.assertEqual(
        [asset.text_asset.text for asset in assets[:25]],
        [f"Headline {n}" for n in range(1, 16)]
        + [f"Description {n}" for n in range(1, 6)]
        + ["Long headline"]
        + [f"Long headline {n}" for n in range(2, 6)],
    )
    self.assertEqual(
        [asset.youtube_video_asset.youtube_video_id for asset in assets[-3:-1]],
        ["watch?v=video1", "video2"],
    )
    self.assertEqual(
        assets[-1].call_to_action_asset.call_to_action.name, "LEARN_MORE"
    )

  def test_skips_blank_lines_and_repeated_links(self):
    row = _make_asset_group_row(
        MORE_MARKETING_IMAGES=(
            "\n  https://www.example.com/marketing2.png  \n\n"
            "https://www.example.com/marketing2.png\n"
            "https://www.example.com/marketing.png"
        ),
        HEADLINE4="Headline 1",
    )

    field_types = _link_field_types(self._generate_operations(row))

    self.assertEqual(field_types.count("MARKETING_IMAGE"), 2)
    self.assertEqual(field_types.count("HEADLINE"), 3)

  def test_too_long_headline_gets_an_error_and_next_rows_go_on(self):
    bad_row = _make_asset_group_row(HEADLINE4="x" * 31)
    self.google_ads_service.bulk_mutate.return_value = (None, "Ads API error")

    updates = self._upload([bad_row, _make_asset_group_row()])

    self.google_ads_service.bulk_mutate.assert_called_once()
    self.assertEqual(
        updates,
        [
            (0, f"Headline 4 '{'x' * 31}' has more than 30 characters"),
            (1, "Ads API error"),
        ],
    )

  def test_too_long_long_headline_names_its_column(self):
    row = _make_asset_group_row(LONG_HEADLINE2="x" * 91)

    with self.assertRaisesRegex(
        ValueError, "^Long headline 2 'x+' has more than 90 characters$"
    ):
      self._generate_operations(row)

  def test_call_to_action_accepts_upper_case_names(self):
    row = _make_asset_group_row(CALL_TO_ACTION="SHOP_NOW")

    operations = self._generate_operations(row)

    assets = [
        operation.asset_operation.create
        for operation in operations
        if _operation_type(operation) == "asset_operation"
    ]
    self.assertEqual(
        assets[-1].call_to_action_asset.call_to_action.name, "SHOP_NOW"
    )

  def test_too_many_images_gets_one_error_before_any_download(self):
    row = _make_asset_group_row(
        MORE_MARKETING_IMAGES=_links("marketing", 20),
    )

    with self.assertRaisesRegex(
        ValueError,
        "^At most 20 images in total \\(marketing, square and portrait\\) are"
        " allowed in one asset group; this row has 22$",
    ):
      self._generate_operations(row)
    self.drive_service.download_asset_content.assert_not_called()

  def test_twenty_images_in_total_are_allowed(self):
    row = _make_asset_group_row(
        MORE_MARKETING_IMAGES=_links("marketing", 10),
        MORE_SQUARE_MARKETING_IMAGES=_links("square", 6),
        PORTRAIT_MARKETING_IMAGES=_links("portrait", 2),
    )

    field_types = _link_field_types(self._generate_operations(row))

    self.assertEqual(
        sum(field_type.endswith("_IMAGE") for field_type in field_types), 20
    )

  def test_too_many_logos_gets_an_error(self):
    row = _make_asset_group_row(
        MORE_LOGOS=_links("logo", 4),
        LANDSCAPE_LOGOS=_links("landscape_logo", 1),
    )

    with self.assertRaisesRegex(
        ValueError, "^At most 5 logos in total .* this row has 6$"
    ):
      self._generate_operations(row)

  def test_too_many_videos_gets_an_error(self):
    row = _make_asset_group_row(
        YOUTUBE_VIDEOS="\n".join(
            f"https://www.youtube.com/watch?v=video{n}" for n in range(16)
        ),
    )

    with self.assertRaisesRegex(
        ValueError, "^At most 15 YouTube videos .* this row has 16$"
    ):
      self._generate_operations(row)

  def test_unknown_call_to_action_gets_an_error_and_next_rows_go_on(self):
    self.google_ads_service.bulk_mutate.return_value = (None, "Ads API error")

    updates = self._upload(
        [
            _make_asset_group_row(CALL_TO_ACTION="Click here"),
            _make_asset_group_row(CALL_TO_ACTION="Unspecified"),
            _make_asset_group_row(),
        ]
    )

    self.google_ads_service.bulk_mutate.assert_called_once()
    self.assertEqual([update[0] for update in updates], [0, 1, 2])
    self.assertRegex(updates[0][1], "^Call to action 'Click here' isn't one")
    self.assertRegex(updates[1][1], "^Call to action 'Unspecified' isn't one")


class BrandGuidelinesTest(unittest.TestCase):
  """Asset groups on campaigns with brand guidelines. No request is sent."""

  def setUp(self):
    super().setUp()
    self.ads_client = _make_ads_client()
    self.google_ads_service = mock.Mock(
        **{"_retrieve_yt_id.side_effect": lambda url: url.rsplit("/", 1)[-1]}
    )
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
    operations = self.asset_group_service.generate_assets_for_asset_group(
        _make_asset_group_row(),
        -1000,
        "Test asset group",
        _CAMPAIGN_DETAILS,
        brand_guidelines_enabled=True,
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
    row = _make_asset_group_row(BUSINESS_NAME="", LOGO="")

    updates = self._upload([row])

    self.assertEqual(updates, [(0, data_references.RowStatus.uploaded, "")])

  def test_leaves_out_all_logos_of_a_full_row(self):
    operations = self.asset_group_service.generate_assets_for_asset_group(
        _make_full_asset_group_row(),
        -1000,
        "Test asset group",
        _CAMPAIGN_DETAILS,
        brand_guidelines_enabled=True,
    )

    self.assertEqual(
        _link_field_types(operations),
        [
            field_type
            for field_type in _FULL_ROW_FIELD_TYPES
            if field_type not in ("BUSINESS_NAME", "LOGO", "LANDSCAPE_LOGO")
        ],
    )

  def test_logo_limit_leaves_out_the_campaign_logos(self):
    row = _make_asset_group_row(
        MORE_LOGOS=_links("logo", 4),
        LANDSCAPE_LOGOS=_links("landscape_logo", 2),
    )

    operations = self.asset_group_service.generate_assets_for_asset_group(
        row,
        -1000,
        "Test asset group",
        _CAMPAIGN_DETAILS,
        brand_guidelines_enabled=True,
    )

    self.assertNotIn("LOGO", _link_field_types(operations))

  def test_uploads_with_a_note_when_only_landscape_logos_are_filled_in(self):
    row = _make_asset_group_row(
        BUSINESS_NAME="",
        LOGO="",
        LANDSCAPE_LOGOS="https://www.example.com/landscape.png",
    )

    updates = self._upload([row])

    self.assertEqual(
        updates,
        [(0, data_references.RowStatus.uploaded, _BRAND_GUIDELINES_NOTE)],
    )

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
