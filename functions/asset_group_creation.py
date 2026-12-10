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
"""Provides functionality to create asset groups."""

from collections.abc import Sequence
import re
import types
import ads_api
from asset_creation import AssetService
import data_references
from google.ads.googleads import client
from google.ads.googleads import errors
from sheet_api import SheetsService
import utils
import validators

_Column = data_references.newAssetGroupsColumnMap
_AssetType = data_references.AssetTypes

# The asset columns of a NewAssetGroups row, in Sheet order, with the asset
# type of each.
_ASSET_COLUMNS: tuple[tuple[_Column, str], ...] = (
    *((_Column[f"HEADLINE{n}"], _AssetType.headline) for n in range(1, 16)),
    *(
        (_Column[f"DESCRIPTION{n}"], _AssetType.description)
        for n in range(1, 6)
    ),
    (_Column.LONG_HEADLINE, _AssetType.long_headline),
    *(
        (_Column[f"LONG_HEADLINE{n}"], _AssetType.long_headline)
        for n in range(2, 6)
    ),
    (_Column.BUSINESS_NAME, _AssetType.business_name),
    (_Column.MARKETING_IMAGE, _AssetType.marketing_image),
    (_Column.MORE_MARKETING_IMAGES, _AssetType.marketing_image),
    (_Column.SQUARE_MARKETING_IMAGE, _AssetType.square_image),
    (_Column.MORE_SQUARE_MARKETING_IMAGES, _AssetType.square_image),
    (_Column.PORTRAIT_MARKETING_IMAGES, _AssetType.portrait_marketing_image),
    (_Column.LOGO, _AssetType.square_logo),
    (_Column.MORE_LOGOS, _AssetType.square_logo),
    (_Column.LANDSCAPE_LOGOS, _AssetType.landscape_logo),
    (_Column.YOUTUBE_VIDEOS, _AssetType.youtube_video),
)
# The asset columns that must be filled in. The others are optional.
_REQUIRED_COLUMNS: frozenset[_Column] = frozenset(
    {
        _Column.HEADLINE1,
        _Column.HEADLINE2,
        _Column.HEADLINE3,
        _Column.DESCRIPTION1,
        _Column.DESCRIPTION2,
        _Column.LONG_HEADLINE,
        _Column.BUSINESS_NAME,
        _Column.MARKETING_IMAGE,
        _Column.SQUARE_MARKETING_IMAGE,
        _Column.LOGO,
    }
)
# The asset columns that can hold several links, one per line.
_LINK_LIST_COLUMNS: frozenset[_Column] = frozenset(
    {
        _Column.MORE_MARKETING_IMAGES,
        _Column.MORE_SQUARE_MARKETING_IMAGES,
        _Column.PORTRAIT_MARKETING_IMAGES,
        _Column.MORE_LOGOS,
        _Column.LANDSCAPE_LOGOS,
        _Column.YOUTUBE_VIDEOS,
    }
)
# Most characters a text asset can have in Performance Max. Google Ads counts
# some characters, like Chinese or Japanese ones, as two, so it checks again.
_MAX_TEXT_LENGTH: types.MappingProxyType[str, int] = types.MappingProxyType(
    {
        _AssetType.headline: 30,
        _AssetType.description: 90,
        _AssetType.long_headline: 90,
    }
)
# Most assets of these kinds one asset group can have, as (asset types that
# share the limit, limit, what to call them in a row error). From the Google
# Ads API: image types share one limit, and so do the two logo types.
_MAX_ASSET_COUNTS: tuple[tuple[frozenset[str], int, str], ...] = (
    (
        frozenset(
            {
                _AssetType.marketing_image,
                _AssetType.square_image,
                _AssetType.portrait_marketing_image,
            }
        ),
        20,
        "images in total (marketing, square and portrait)",
    ),
    (
        frozenset({_AssetType.square_logo, _AssetType.landscape_logo}),
        5,
        "logos in total (logo, more logos and landscape logos)",
    ),
    (frozenset({_AssetType.youtube_video}), 15, "YouTube videos"),
)
# Columns A to AT of a NewAssetGroups row hold the asset group settings.
_INPUT_COLUMNS: int = _Column.CALL_TO_ACTION + 1
# On a campaign with brand guidelines, these belong to the campaign.
_CAMPAIGN_BRAND_ASSET_TYPES: frozenset[str] = frozenset(
    {
        _AssetType.business_name,
        _AssetType.square_logo,
        _AssetType.landscape_logo,
    }
)
_CAMPAIGN_BRAND_COLUMNS: tuple[_Column, ...] = tuple(
    column
    for column, asset_type in _ASSET_COLUMNS
    if asset_type in _CAMPAIGN_BRAND_ASSET_TYPES
)
_BRAND_GUIDELINES_NOTE: str = (
    "Business name and logos come from the campaign's brand guidelines; the"
    " values in this row weren't used."
)


def _pad_row(row: Sequence[str | int]) -> list[str | int]:
  """Adds the blank cells that the Sheets API leaves out at the end of a row."""
  return list(row) + [""] * (_INPUT_COLUMNS - len(row))


def _column_label(column: _Column) -> str:
  """Returns the name of a column for row errors, like "Headline 4"."""
  return re.sub(r"(\d+)$", r" \1", column.name.replace("_", " ").capitalize())


def _assets_in_columns(
    row: Sequence[str | int], leave_out_brand_assets: bool
) -> list[tuple[str, str]]:
  """Returns the assets in the asset columns of a NewAssetGroups row.

  Blank optional cells are skipped. A cell with one link per line gives one
  asset per link. A value that's repeated for the same asset type is used once.
  A blank required cell is kept, so that creating its asset gives a clear error.

  Args:
    row: The NewAssetGroups row, padded to all input columns.
    leave_out_brand_assets: Whether to leave out the business name and logos,
      because they belong to the campaign's brand guidelines.

  Returns:
    (asset type, value) pairs, in the order of the columns.

  Raises:
    ValueError: If a text asset has too many characters, or the row has too
      many images, logos or videos.
  """
  assets = []
  for column, asset_type in _ASSET_COLUMNS:
    if leave_out_brand_assets and asset_type in _CAMPAIGN_BRAND_ASSET_TYPES:
      continue
    cell = str(row[column]).strip()
    if column in _LINK_LIST_COLUMNS:
      values = [line.strip() for line in cell.splitlines() if line.strip()]
    elif cell or column in _REQUIRED_COLUMNS:
      values = [cell]
    else:
      values = []
    for value in values:
      max_length = _MAX_TEXT_LENGTH.get(asset_type)
      if max_length and len(value) > max_length:
        raise ValueError(
            f"{_column_label(column)} '{value}' has more than {max_length}"
            " characters"
        )
      if (asset_type, value) not in assets:
        assets.append((asset_type, value))
  _check_asset_counts(assets)
  return assets


def _check_asset_counts(assets: Sequence[tuple[str, str]]) -> None:
  """Checks that the assets fit the Google Ads limits for one asset group.

  This runs before any image is downloaded, so a row with too many images
  fails fast with one clear error.

  Args:
    assets: (asset type, value) pairs of one row.

  Raises:
    ValueError: If there are too many images, logos or videos.
  """
  for asset_types, max_count, label in _MAX_ASSET_COUNTS:
    count = sum(asset_type in asset_types for asset_type, _ in assets)
    if count > max_count:
      raise ValueError(
          f"At most {max_count} {label} are allowed in one asset group; this"
          f" row has {count}"
      )


def _error_text(error: ValueError | errors.GoogleAdsException) -> str:
  """Returns a short, readable message for an error."""
  if isinstance(error, errors.GoogleAdsException):
    return "; ".join(detail.message for detail in error.failure.errors)
  return str(error)


class AssetGroupService:
  """Class for Campaign Creation.

  Contains all methods to create pMax Campaings in Google Ads.
  """

  def __init__(
      self,
      google_ads_service: ads_api.AdService,
      sheet_service: SheetsService,
      asset_service: AssetService,
      google_ads_client: client.GoogleAdsClient,
  ) -> None:
    """Constructs the CampaignService instance.

    Args:
      google_ads_service: Instance of the google_ads_service for dependancy
        injection.
      sheet_service: Instance of sheet_service for dependancy injection.
      asset_service: Instance of asset_creation for dependancy injection.
      google_ads_client: Instance of Google Ads API client.
    """
    self._google_ads_client = google_ads_client
    self.google_ads_service = google_ads_service
    self.sheet_service = sheet_service
    self.asset_service = asset_service
    self._cache_ad_group_ad = {}
    self.prev_image_asset_list = None
    self.prev_customer_id = None
    self.asset_group_temp_id = -1000
    self.sheet_id = self.sheet_service.get_sheet_id("NewAssetGroups")
    self._brand_guidelines_by_campaign: dict[tuple[str, str], bool] = {}

  def process_asset_group_data_and_create(
      self,
      asset_group_data: Sequence[Sequence[str | int]],
      campaign_data: Sequence[Sequence[str | int]],
  ) -> None:
    """Creates campaigns via google API based.

    Args:
      asset_group_data: Actual data for creating new asset groups in array form.
      campaign_data: Campaign data from spreadsheet in array form.
    """
    for index, asset_group_row in enumerate(asset_group_data):
      asset_group_row = _pad_row(asset_group_row)
      has_name = any(
          str(asset_group_row[column]).strip()
          for column in (
              _Column.CUSTOMER_NAME,
              _Column.CAMPAIGN_NAME,
              _Column.ASSET_GROUP_NAME,
          )
      )
      if (
          asset_group_row[_Column.STATUS] != data_references.RowStatus.uploaded
          and has_name
      ):
        campaign_alias = self.compile_campaign_alias(asset_group_row)
        campaign_details = self.sheet_service.get_sheet_row(
            campaign_alias, campaign_data, data_references.SheetNames.campaigns
        )
        asset_group_name = asset_group_row[
            data_references.newAssetGroupsColumnMap.ASSET_GROUP_NAME.value
        ]
        if not campaign_details:
          self._write_row_error(
              index, "No Campaign details for this Asset Group"
          )
          continue

        try:
          brand_guidelines_enabled = self._is_brand_guidelines_enabled(
              campaign_details
          )
        except (ValueError, errors.GoogleAdsException) as e:
          self._write_row_error(
              index,
              "Couldn't read the campaign's brand guidelines setting: "
              + _error_text(e),
          )
          continue

        asset_group_id = self.asset_group_temp_id
        # Increment temp id for next Asset Group
        self.asset_group_temp_id -= 1

        try:
          operations = self.generate_assets_for_asset_group(
              asset_group_row,
              asset_group_id,
              asset_group_name,
              campaign_details,
              brand_guidelines_enabled,
          )
        except ValueError as e:
          # Nothing was sent to Google Ads yet. The row gets the error, and the
          # next rows are still uploaded.
          self._write_row_error(index, str(e))
          continue

        brand_values_unused = brand_guidelines_enabled and any(
            str(asset_group_row[column]).strip()
            for column in _CAMPAIGN_BRAND_COLUMNS
        )

        response, error_message = self.google_ads_service.bulk_mutate(
            operations,
            campaign_details[data_references.CampaignList.customer_id],
        )
        utils.process_api_response_and_errors(
            response,
            error_message,
            index,
            self.sheet_id,
            data_references.SheetNames.new_asset_groups,
            self.sheet_service,
            campaign_details,
            asset_group_name,
            success_message=(
                _BRAND_GUIDELINES_NOTE if brand_values_unused else ""
            ),
        )

  def _write_row_error(self, index: int, message: str) -> None:
    """Marks a NewAssetGroups row as ERROR with the given message."""
    utils.process_api_response_and_errors(
        None,
        message,
        index,
        self.sheet_id,
        data_references.SheetNames.new_asset_groups,
        self.sheet_service,
    )

  def _is_brand_guidelines_enabled(
      self, campaign_details: Sequence[str | int]
  ) -> bool:
    """Returns the campaign's brand guidelines setting, read once per run.

    Args:
      campaign_details: The campaign's CampaignList row.

    Returns:
      True if the campaign has brand guidelines switched on.
    """
    key = (
        str(campaign_details[data_references.CampaignList.customer_id]),
        str(campaign_details[data_references.CampaignList.campaign_id]),
    )
    if key not in self._brand_guidelines_by_campaign:
      self._brand_guidelines_by_campaign[key] = (
          self.google_ads_service.is_brand_guidelines_enabled(*key)
      )
    return self._brand_guidelines_by_campaign[key]

  def _call_to_action_type(self, value: str) -> str:
    """Returns the call to action type for a cell value, like "LEARN_MORE".

    Args:
      value: The Call to action cell, like "Learn more" or "LEARN_MORE".

    Returns:
      The CallToActionType name that Google Ads expects.

    Raises:
      ValueError: If the value isn't a call to action that Google Ads knows.
    """
    call_to_action_type = value.strip().upper().replace(" ", "_")
    known_types = self._google_ads_client.enums.CallToActionTypeEnum.__members__
    if call_to_action_type not in known_types or call_to_action_type in (
        "UNSPECIFIED",
        "UNKNOWN",
    ):
      raise ValueError(
          f"Call to action '{value}' isn't one that Google Ads knows, like"
          " 'Learn more' or 'Shop now'. Leave it blank to let Google Ads"
          " choose."
      )
    return call_to_action_type

  def _assets_in_row(
      self, row: Sequence[str | int], leave_out_brand_assets: bool
  ) -> list[tuple[str, str]]:
    """Returns all assets of a NewAssetGroups row, including the call to action.

    Args:
      row: The NewAssetGroups row, padded to all input columns.
      leave_out_brand_assets: Whether to leave out the business name and
        logos, because they belong to the campaign's brand guidelines.

    Returns:
      (asset type, value) pairs, in the order of the columns.

    Raises:
      ValueError: If a value in the row isn't valid.
    """
    assets = _assets_in_columns(row, leave_out_brand_assets)
    call_to_action = str(row[_Column.CALL_TO_ACTION]).strip()
    if call_to_action:
      assets.append(
          (
              _AssetType.call_to_action,
              self._call_to_action_type(call_to_action),
          )
      )
    return assets

  def generate_assets_for_asset_group(
      self,
      asset_group_row: Sequence[str | int],
      asset_group_id: str,
      asset_group_name: str,
      campaign_details: Sequence[str | int],
      brand_guidelines_enabled: bool = False,
  ) -> Sequence[
      ads_api.AssetGroupOperation
      | ads_api.AssetOperation
      | ads_api.AssetToAssetGroupOperation
  ]:
    """Builds the operations that create an asset group and all its assets.

    The operations are sent to Google Ads in one request, so either the asset
    group and all its assets are created, or nothing is. They come in this
    order:

    1. The asset group. It's first because the new asset group's ID is read
       from the first result after the upload.
    2. The new assets: headlines, descriptions, long headlines, business name,
       images, logos, videos and call to action. On a campaign with brand
       guidelines, the business name and logos belong to the campaign, so
       they're left out.
    3. The links between the new assets and the asset group.

    The asset and link operations must not alternate. Google Ads checks the
    minimum number of headlines and descriptions on each run of links in a
    row, so alternating operations fail with "not enough headline assets".

    Args:
      asset_group_row: List of asset group values.
      asset_group_id: Temporary ID of the new asset group.
      asset_group_name: Name of the asset group.
      campaign_details: List of campaign data.
      brand_guidelines_enabled: Whether the campaign has brand guidelines
        switched on. If True, the business name and logo columns are ignored.

    Returns:
      The operations, in the order above.

    Raises:
      ValueError: If a value in the row is missing or not valid.
    """
    asset_group_row = _pad_row(asset_group_row)
    campaign_id = campaign_details[data_references.CampaignList.campaign_id]
    customer_id = campaign_details[data_references.CampaignList.customer_id]

    asset_group_operation = self.create_asset_group(
        asset_group_name,
        asset_group_row[_Column.ASSET_GROUP_STATUS],
        asset_group_row[_Column.FINAL_URL],
        asset_group_row[_Column.MOBILE_URL],
        asset_group_row[_Column.PATH1],
        asset_group_row[_Column.PATH2],
        asset_group_id,
        campaign_id,
        customer_id,
    )

    assets = self._assets_in_row(asset_group_row, brand_guidelines_enabled)

    asset_operations = []
    link_operations = []
    for asset_type, value in assets:
      asset_operation = self.asset_service.create_asset(
          asset_type, value, customer_id
      )
      asset_operations.append(asset_operation)
      link_operations.append(
          self.asset_service.add_asset_to_asset_group(
              asset_operation.asset_operation.create.resource_name,
              asset_group_id,
              asset_type,
              customer_id,
          )
      )

    return [asset_group_operation, *asset_operations, *link_operations]

  def create_asset_group(
      self,
      asset_group_name: str,
      asset_group_status: str,
      asset_group_final_url: str,
      asset_group_mobile_url: str,
      asset_group_path1: str,
      asset_group_path2: str,
      asset_group_id: str,
      campaign_id: str,
      customer_id: str,
  ) -> ads_api.AssetGroupOperation:
    """Creates a list of MutateOperations that create a new asset_group.

    A temporary ID will be assigned to this asset group so that it can
    be referenced by other objects being created in the same Mutate request.

    Args:
      asset_group_name: String value with Asset Group Name.
      asset_group_status: ENABLED or PAUSED.
      asset_group_final_url: String value with landing page url.
      asset_group_mobile_url: Optional. String value with mobile landing page.
        Blank means the asset group has no separate mobile URL.
      asset_group_path1: Optional. String value with url path.
      asset_group_path2: Optional. String value with url path. Needs
        asset_group_path1.
      asset_group_id: a google ads asset group id.
      campaign_id: a pmax campaign ID.
      customer_id: a client customer ID.

    Returns:
      MutateOperation that create a new asset group.

    Raises:
      ValueError: If a value is missing or not valid.
    """
    mutate_operation = None

    asset_group_service = self._google_ads_client.get_service(
        "AssetGroupService"
    )
    campaign_service = self._google_ads_client.get_service("CampaignService")

    if not asset_group_name:
      raise ValueError("Asset Group Name is required to create an Asset Group")
    if not asset_group_status:
      raise ValueError("Status is required to create an Asset Group")
    if asset_group_status not in (
        data_references.ApiStatus.enabled,
        data_references.ApiStatus.paused,
    ):
      raise ValueError(
          f"Status '{asset_group_status}' should be either ENABLED or PAUSED"
      )
    if not asset_group_final_url:
      raise ValueError("Final URL is required to create an Asset Group")
    if not validators.url(asset_group_final_url):
      raise ValueError(
          f"Final URL '{asset_group_final_url}' is not a valid URL"
      )
    if asset_group_mobile_url and not validators.url(asset_group_mobile_url):
      raise ValueError(
          f"Mobile URL '{asset_group_mobile_url}' is not a valid URL"
      )
    if asset_group_path1 and len(asset_group_path1) > 15:
      raise ValueError(
        f"Display path 1 '{asset_group_path1}' has more than 15 characters"
      )
    if asset_group_path2 and len(asset_group_path2) > 15:
      raise ValueError(
        f"Display path 2 '{asset_group_path2}' has more than 15 characters"
      )
    if asset_group_path2 and not asset_group_path1:
      raise ValueError("Display path 2 needs a display path 1")

    mutate_operation = self._google_ads_client.get_type("MutateOperation")
    asset_group = mutate_operation.asset_group_operation.create
    asset_group.name = asset_group_name
    asset_group.status = self._google_ads_client.enums.AssetGroupStatusEnum[
        asset_group_status
    ]
    asset_group.final_urls.append(asset_group_final_url)
    if asset_group_mobile_url:
      asset_group.final_mobile_urls.append(asset_group_mobile_url)
    asset_group.path1 = asset_group_path1
    asset_group.path2 = asset_group_path2
    asset_group.resource_name = asset_group_service.asset_group_path(
        customer_id,
        asset_group_id,
    )
    asset_group.campaign = campaign_service.campaign_path(
        customer_id, campaign_id
    )

    return mutate_operation

  def compile_campaign_alias(
      self, sheet_row: Sequence[str | int]
  ) -> str | None:
    """Helper method to compile campaign alias from row content.

    Args:
      sheet_row: List of strings representing one row input from the
        spreadsheet.

    Returns:
      String value of the campaign alias or None.
    """
    result = None

    if (
        sheet_row[data_references.Assets.customer_name].strip()
        and sheet_row[data_references.Assets.campaign_name].strip()
    ):
      result = (
          sheet_row[data_references.Assets.customer_name]
          + ";"
          + sheet_row[data_references.Assets.campaign_name]
      )

    return result
