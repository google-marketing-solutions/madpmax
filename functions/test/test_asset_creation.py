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
"""Tests for Asset Creation."""

import unittest
from unittest import mock
from asset_creation import _ASSET_GROUP_NOT_FOUND_ERROR
from asset_creation import _BRAND_GUIDELINES_ERROR
from asset_creation import AssetService
import data_references
from google.ads.googleads import client
from google.auth import credentials
import main

_ASSET_GROUP_DETAILS = (
    "Test account",
    "1234567890",
    "Test campaign",
    "111",
    "Test asset group",
    "222",
)


def _make_asset_row(asset_type: str) -> list[str]:
  """Returns an Assets row (columns A to I) of the given type.

  Args:
    asset_type: Value of the asset type column.
  """
  return [
      "",
      "",
      "Test account",
      "Test campaign",
      "Test asset group",
      asset_type,
      "Test text",
      "",
      "https://www.example.com/logo.png",
  ]


class TestAssetOperationResourceName:

  def __init__(self, resource_name):
    self.resource_name = resource_name


class TestAssetOperationCreate:

  def __init__(self, create):
    self.create = create


class TestAssetOperation:

  def __init__(self, asset_operation):
    self.asset_operation = asset_operation


class TestAssetService(unittest.TestCase):

  def setUp(self):
    self.google_ads_service = mock.Mock()
    self.google_ads_service.is_brand_guidelines_enabled.return_value = False
    self._google_ads_client = mock.Mock()
    self.sheet_service = mock.MagicMock()
    self.drive_service = mock.MagicMock()
    self.asset_service = AssetService(
        self._google_ads_client,
        self.google_ads_service,
        self.sheet_service,
        self.drive_service,
    )
    self._google_ads_client.enums.AssetFieldTypeEnum = {"LOGO": "LOGO"}
    self._google_ads_client.enums.CallToActionTypeEnum = {"BOOK": "BOOK"}

    self._google_ads_client.enums.AssetTypeEnum.IMAGE = "IMAGE"

  def test_compile_asset_group_alias_return_alias_when_get_data(self):
    input_sheet_row = ["", "true", "customer1", "test_camapign", "AssetGroup1"]
    result = self.asset_service.compile_asset_group_alias(input_sheet_row)

    self.assertEqual(result, "customer1;test_camapign;AssetGroup1")

  def test_compile_asset_group_alias_return_none_when_no_data(self):
    input_sheet_row = ["", "true", "customer1", "test_camapign"]
    result = self.asset_service.compile_asset_group_alias(input_sheet_row)

    self.assertIsNone(result)

  def test_add_asset_to_asset_group_returns_object(self):
    result = self.asset_service.add_asset_to_asset_group(
        "Test Name", "Asset_group_id_123", "LOGO", "customer10"
    )
    self.assertIsNotNone(result)

  def test_create_imge_asset_returns_correct_object(self):
    result = self.asset_service.create_image_asset(
        "https://example.co.uk", "Test Image Asset", "customer10"
    )

    # Checking elements of the same result object
    self.assertEqual(result.asset_operation.create.type, "IMAGE")
    self.assertEqual(
        result.asset_operation.create.image_asset.full_size.url,
        "https://example.co.uk",
    )
    self.assertEqual(result.asset_operation.create.name, "Test Image Asset")

  def test_create_image_asset_returns_correct_object(self):
    self.drive_service.download_asset_content.return_value = "Test Content"
    result = self.asset_service.create_image_asset(
        "https://example.co.uk", "Test Image Asset", "customer10"
    )

    self.drive_service.download_asset_content.assert_called_once_with(
        "https://example.co.uk"
    )
    self.assertEqual(
        result.asset_operation.create.image_asset.data, "Test Content"
    )

  def test_create_asset_accepts_cloud_storage_links(self):
    links = {
        "gs://creatives/logos/logo 1.png": (
            "https://storage.googleapis.com/creatives/logos/logo%201.png"
        ),
        "https://storage.cloud.google.com/creatives/logo.png": (
            "https://storage.googleapis.com/creatives/logo.png"
        ),
    }
    for link, web_link in links.items():
      with self.subTest(link=link):
        self.drive_service.download_asset_content.reset_mock()

        result = self.asset_service.create_asset(
            data_references.AssetTypes.square_logo, link, "customer10"
        )

        self.drive_service.download_asset_content.assert_called_once_with(link)
        self.assertEqual(
            result.asset_operation.create.image_asset.full_size.url, web_link
        )

  def test_create_asset_rejects_a_cloud_storage_link_without_a_file(self):
    with self.assertRaisesRegex(ValueError, "needs a bucket and a file name"):
      self.asset_service.create_asset(
          data_references.AssetTypes.square_logo, "gs://creatives", "customer10"
      )

  def test_create_text_asset_returns_correct_object(self):
    result = self.asset_service.create_text_asset(
        "Random text to test", "customer10"
    )

    self.assertEqual(
        result.asset_operation.create.text_asset.text, "Random text to test"
    )

  def test_create_video_asset_returns_correct_youtube_video_id(self):
    self.google_ads_service._retrieve_yt_id.return_value = "Test Content"
    result = self.asset_service.create_video_asset(
        "https://example.co.uk", "customer10"
    )

    self.assertEqual(
        result.asset_operation.create.youtube_video_asset.youtube_video_id,
        "Test Content",
    )

  def test_create_video_asset_returns_correct_youtube_video_title(self):
    result = self.asset_service.create_video_asset(
        "https://example.co.uk", "customer10"
    )

    self.assertIn(
        "Marketing Video #",
        result.asset_operation.create.youtube_video_asset.youtube_video_title,
    )

  @mock.patch("asset_creation.AssetService.create_video_asset")
  @mock.patch("validators.url")
  def test_create_video_asset_for_video_type(
      self, mock_validators_url, mock_create_video_asset
  ):
    mock_create_video_asset.return_value = "Video object let's say"
    mock_validators_url.return_value = True
    result = self.asset_service.create_asset(
        data_references.AssetTypes.youtube_video, "Test Asset", "customer10"
    )

    self.assertEqual(result, "Video object let's say")

  @mock.patch("asset_creation.AssetService.create_call_to_action_asset")
  @mock.patch("validators.url")
  def test_create_call_to_action_asset_for_video_type(
      self, mock_validators_url, mock_create_call_to_action_asset
  ):
    mock_create_call_to_action_asset.return_value = "Calling to act now!"
    mock_validators_url.return_value = True
    result = self.asset_service.create_asset(
        data_references.AssetTypes.call_to_action, "Test Asset", "customer10"
    )

    self.assertEqual(result, "Calling to act now!")

  @mock.patch("validators.url")
  def test_rise_error_when_url_is_not_valid_for_video(
      self, mock_validators_url
  ):
    mock_validators_url.return_value = False
    with self.assertRaisesRegex(
        ValueError, "Asset URL Test Asset is not a valid URL"
    ):
      self.asset_service.create_asset(
          data_references.AssetTypes.youtube_video, "Test Asset", "customer10"
      )

  def test_rise_error_when_no_asset_value_for_create_asset(self):
    with self.assertRaisesRegex(
        ValueError,
        "Asset URL None is not a valid URL",
    ):
      self.asset_service.create_asset(
          data_references.AssetTypes.youtube_video, None, "customer10"
      )

  @mock.patch("asset_creation.AssetService.create_asset")
  @mock.patch("asset_creation.AssetService.upload_assets_to_sheet")
  @mock.patch("asset_creation.AssetService.add_asset_to_asset_group")
  @mock.patch("asset_creation.AssetService.compile_asset_group_alias")
  def test_create_asset(
      self,
      mock_compile_asset_group_alias,
      mock_add_asset_to_asset_group,
      mock_upload_assets_to_sheet,
      mock_create_asset,
  ):
    mock_compile_asset_group_alias.return_value = (
        "TestAccount;ThisisaCampaign;TestAGN"
    )
    test_asset_group_data = [
        "Test Account",
        "Test ID",
        "This is a Campaign",
        "Campaign ID",
        "AGN",
        "AGI",
    ]
    self.sheet_service.get_sheet_row.return_value = test_asset_group_data
    test_asset_group_asset_operation = {"service": "AssetGroupService"}
    mock_add_asset_to_asset_group.return_value = (
        test_asset_group_asset_operation
    )
    test_asset_operation = TestAssetOperation(
        TestAssetOperationCreate(
            TestAssetOperationResourceName("Test Resource Name")
        )
    )
    self.asset_service.create_asset.return_value = test_asset_operation

    asset_data = [[
        "",
        "",
        "Test Account",
        "This is a Campaign",
        "Test AGN",
        "LOGO",
        "Test Logo",
        "http://ex.com",
    ]]
    test_operations = {}
    test_operations["Test ID"] = []
    test_operations["Test ID"].append(test_asset_operation)
    test_operations["Test ID"].append(test_asset_group_asset_operation)

    self.asset_service.process_asset_data_and_create(
        asset_data, test_asset_group_data
    )

    mock_upload_assets_to_sheet.assert_called_once_with(
        test_operations, {}, {"Test Resource Name": 0}
    )

  def test_upload_asset_to_sheet_return_exception_on_error_message(self):
    self.google_ads_service.bulk_mutate.return_value = (
        None,
        "Attention! Error!",
    )
    operations = {}
    operations["Customer ID 1"] = ["Test", ""]

    with self.assertRaisesRegex(
        ValueError, f"Couldn't update Assets \n Attention! Error!"
    ):
      self.asset_service.upload_assets_to_sheet(operations, {}, {})


_LOGO_LINK = "customers/123/assetGroupAssets/1~2~LOGO"
_HEADLINE_LINK = "customers/123/assetGroupAssets/1~3~HEADLINE"


class ImagePreviewTest(unittest.TestCase):
  """Thumbnails of uploaded image rows. No request is sent."""

  def setUp(self):
    super().setUp()
    self.google_ads_service = mock.Mock()
    self.sheet_service = mock.MagicMock()
    self.asset_service = AssetService(
        mock.Mock(), self.google_ads_service, self.sheet_service, mock.Mock()
    )
    self.enterContext(
        mock.patch.object(
            self.asset_service,
            "_upload_customer_assets",
            autospec=True,
            return_value={
                0: {
                    "status": data_references.RowStatus.uploaded,
                    "message": "",
                    "asset_group_asset": _LOGO_LINK,
                },
                1: {
                    "status": data_references.RowStatus.uploaded,
                    "message": "",
                    "asset_group_asset": _HEADLINE_LINK,
                },
                2: {
                    "status": data_references.RowStatus.error,
                    "message": "Image too small",
                    "asset_group_asset": "",
                },
            },
        )
    )

  def _upload(self):
    self.asset_service.upload_assets_to_sheet(
        {"123": ["asset", "link"]}, {}, {}
    )
    call = self.sheet_service.bulk_update_sheet_status.call_args
    self.assertEqual(
        call.kwargs["thumbnail_col_id"], data_references.Assets.asset_thumbnail
    )
    return call.args[4]

  def test_uploaded_image_rows_get_google_ads_image_address(self):
    self.google_ads_service.retrieve_image_urls.return_value = {
        _LOGO_LINK: "https://example.com/logo"
    }

    results = self._upload()

    self.google_ads_service.retrieve_image_urls.assert_called_once_with(
        "123", [_LOGO_LINK]
    )
    self.assertEqual(results[0]["image_url"], "https://example.com/logo")
    self.assertNotIn("image_url", results[1])
    self.assertNotIn("image_url", results[2])

  def test_failed_lookup_keeps_the_row_statuses(self):
    self.google_ads_service.retrieve_image_urls.side_effect = RuntimeError(
        "Lookup failed"
    )

    with self.assertLogs(level="WARNING"):
      results = self._upload()

    self.assertEqual(
        {row: result["status"] for row, result in results.items()},
        {
            0: data_references.RowStatus.uploaded,
            1: data_references.RowStatus.uploaded,
            2: data_references.RowStatus.error,
        },
    )
    self.assertNotIn("image_url", results[0])

  def test_no_lookup_without_uploaded_image_rows(self):
    self.asset_service._upload_customer_assets.return_value = {  # pylint: disable=protected-access
        1: {
            "status": data_references.RowStatus.uploaded,
            "message": "",
            "asset_group_asset": _HEADLINE_LINK,
        },
    }

    self._upload()

    self.google_ads_service.retrieve_image_urls.assert_not_called()


class BrandGuidelinesAssetsTest(unittest.TestCase):
  """Assets tab rows on campaigns with brand guidelines. No request is sent."""

  def setUp(self):
    super().setUp()
    self.ads_client = client.GoogleAdsClient(
        credentials=credentials.AnonymousCredentials(),
        version=main._API_VERSIONAPI_VERSION,  # pylint: disable=protected-access
        use_proto_plus=True,
    )
    self.google_ads_service = mock.Mock()
    self.google_ads_service.is_brand_guidelines_enabled.return_value = True
    self.google_ads_service.bulk_mutate.return_value = (None, None)
    self.sheet_service = mock.MagicMock()
    self.sheet_service.get_sheet_row.return_value = _ASSET_GROUP_DETAILS
    self.asset_service = AssetService(
        self.ads_client,
        self.google_ads_service,
        self.sheet_service,
        mock.Mock(),
    )

  def _upload(self, rows):
    self.asset_service.process_asset_data_and_create(
        rows, [list(_ASSET_GROUP_DETAILS)]
    )
    return self.sheet_service.bulk_update_sheet_status.call_args.args[4]

  def test_brand_assets_on_a_brand_guidelines_campaign_get_a_row_error(self):
    rows = [
        _make_asset_row(data_references.AssetTypes.business_name),
        _make_asset_row(data_references.AssetTypes.square_logo),
        _make_asset_row(data_references.AssetTypes.landscape_logo),
    ]

    results = self._upload(rows)

    self.assertEqual(
        {row: result["message"] for row, result in results.items()},
        {
            0: _BRAND_GUIDELINES_ERROR,
            1: _BRAND_GUIDELINES_ERROR,
            2: _BRAND_GUIDELINES_ERROR,
        },
    )
    self.google_ads_service.is_brand_guidelines_enabled.assert_called_once_with(
        "1234567890", "111"
    )
    self.google_ads_service.bulk_mutate.assert_not_called()

  def test_brand_assets_on_a_normal_campaign_are_uploaded(self):
    self.google_ads_service.is_brand_guidelines_enabled.return_value = False

    results = self._upload(
        [_make_asset_row(data_references.AssetTypes.business_name)]
    )

    self.assertEqual(results, {})
    operations = self.google_ads_service.bulk_mutate.call_args.args[0]
    self.assertEqual(len(operations), 2)

  def test_other_asset_types_do_not_read_the_setting(self):
    self._upload([_make_asset_row(data_references.AssetTypes.headline)])

    self.google_ads_service.is_brand_guidelines_enabled.assert_not_called()
    self.google_ads_service.bulk_mutate.assert_called_once()

  def test_failed_lookup_gets_a_row_error(self):
    self.google_ads_service.is_brand_guidelines_enabled.side_effect = (
        ValueError("Campaign 111 wasn't found in Google Ads.")
    )

    results = self._upload(
        [_make_asset_row(data_references.AssetTypes.square_logo)]
    )

    self.assertEqual(
        results[0]["message"],
        "Couldn't read the campaign's brand guidelines setting: Campaign 111"
        " wasn't found in Google Ads.",
    )
    self.google_ads_service.bulk_mutate.assert_not_called()

  def test_missing_asset_group_gets_a_row_error_and_next_rows_go_on(self):
    self.sheet_service.get_sheet_row.side_effect = [None, _ASSET_GROUP_DETAILS]

    results = self._upload(
        [
            _make_asset_row(data_references.AssetTypes.headline),
            _make_asset_row(data_references.AssetTypes.headline),
        ]
    )

    self.assertEqual(
        {row: result["message"] for row, result in results.items()},
        {0: _ASSET_GROUP_NOT_FOUND_ERROR},
    )
    operations = self.google_ads_service.bulk_mutate.call_args.args[0]
    self.assertEqual(len(operations), 2)

  def test_skips_empty_rows_quietly(self):
    results = self._upload([[], ["", ""], ["", "", "", "", "", "HEADLINE"]])

    self.assertEqual(results, {})
    self.sheet_service.get_sheet_row.assert_not_called()
    self.google_ads_service.bulk_mutate.assert_not_called()

  def test_skips_deleted_rows(self):
    deleted_headline = _make_asset_row(data_references.AssetTypes.headline)
    deleted_headline[data_references.Assets.status] = (
        data_references.RowStatus.deleted
    )
    deleted_logo = _make_asset_row(data_references.AssetTypes.square_logo)
    deleted_logo[data_references.Assets.status] = (
        data_references.RowStatus.deleted
    )

    results = self._upload([deleted_headline, deleted_logo])

    self.assertEqual(results, {})
    self.sheet_service.get_sheet_row.assert_not_called()
    self.google_ads_service.bulk_mutate.assert_not_called()


if __name__ == "__main__":
  unittest.main()
