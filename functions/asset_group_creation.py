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
import ads_api
from asset_creation import AssetService
import data_references
from google.ads.googleads import client
from sheet_api import SheetsService
import utils
import validators

_Column = data_references.newAssetGroupsColumnMap
_AssetType = data_references.AssetTypes

# The asset columns of a NewAssetGroups row, with the asset type of each.
_ASSET_COLUMNS: tuple[tuple[_Column, str], ...] = (
    (_Column.HEADLINE1, _AssetType.headline),
    (_Column.HEADLINE2, _AssetType.headline),
    (_Column.HEADLINE3, _AssetType.headline),
    (_Column.DESCRIPTION1, _AssetType.description),
    (_Column.DESCRIPTION2, _AssetType.description),
    (_Column.LONG_HEADLINE, _AssetType.long_headline),
    (_Column.BUSINESS_NAME, _AssetType.business_name),
    (_Column.MARKETING_IMAGE, _AssetType.marketing_image),
    (_Column.SQUARE_MARKETING_IMAGE, _AssetType.square_image),
    (_Column.LOGO, _AssetType.square_logo),
)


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
      if (
          asset_group_row[data_references.newAssetGroupsColumnMap.STATUS.value]
          != data_references.RowStatus.uploaded
          and len(asset_group_row)
          > data_references.newAssetGroupsColumnMap.LOGO.value
      ):
        campaign_alias = self.compile_campaign_alias(asset_group_row)
        campaign_details = self.sheet_service.get_sheet_row(
            campaign_alias, campaign_data, data_references.SheetNames.campaigns
        )
        asset_group_name = asset_group_row[
            data_references.newAssetGroupsColumnMap.ASSET_GROUP_NAME.value
        ]
        if not campaign_details:
          utils.process_api_response_and_errors(
              None,
              "No Campaign details for this Asset Group",
              index,
              self.sheet_id,
              data_references.SheetNames.new_asset_groups,
              self.sheet_service,
          )
          continue

        asset_group_id = self.asset_group_temp_id
        # Increment temp id for next Asset Group
        self.asset_group_temp_id -= 1

        try:
          operations = self.generate_mandatory_assets_for_asset_group(
              asset_group_row,
              asset_group_id,
              asset_group_name,
              campaign_details,
          )
        except ValueError as e:
          # Nothing was sent to Google Ads yet. The row gets the error, and the
          # next rows are still uploaded.
          utils.process_api_response_and_errors(
              None,
              str(e),
              index,
              self.sheet_id,
              data_references.SheetNames.new_asset_groups,
              self.sheet_service,
          )
          continue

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
        )

  def generate_mandatory_assets_for_asset_group(
      self,
      asset_group_row: Sequence[str | int],
      asset_group_id: str,
      asset_group_name: str,
      campaign_details: Sequence[str | int],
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
    2. The new assets: headlines, descriptions, long headline, business name,
       images and logo.
    3. The links between the new assets and the asset group.

    The asset and link operations must not alternate. Google Ads checks the
    minimum number of headlines and descriptions on each run of links in a
    row, so alternating operations fail with "not enough headline assets".

    Args:
      asset_group_row: List of asset group values.
      asset_group_id: Temporary ID of the new asset group.
      asset_group_name: Name of the asset group.
      campaign_details: List of campaign data.

    Returns:
      The operations, in the order above.

    Raises:
      ValueError: If a value in the row is missing or not valid.
    """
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

    asset_operations = []
    link_operations = []
    for column, asset_type in _ASSET_COLUMNS:
      asset_operation = self.asset_service.create_asset(
          asset_type, asset_group_row[column], customer_id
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
