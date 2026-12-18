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
"""Provides functionality to create assets in Google Ads."""

from collections.abc import Mapping, MutableMapping, Sequence
import time
from typing import Any, TypeAlias
import uuid
from absl import logging
import ads_api
import data_references
import drive_api
from google.ads.googleads import client
from google.ads.googleads import errors
from sheet_api import SheetsService
import validators

# On a campaign with brand guidelines, these belong to the campaign.
_CAMPAIGN_BRAND_ASSET_TYPES: frozenset[str] = frozenset(
    {
        data_references.AssetTypes.business_name,
        data_references.AssetTypes.square_logo,
        data_references.AssetTypes.landscape_logo,
    }
)
_BRAND_GUIDELINES_ERROR: str = (
    "This campaign uses brand guidelines, so its business name and logos are"
    " set on the campaign in Google Ads, not on asset groups."
)
_ASSET_GROUP_NOT_FOUND_ERROR: str = (
    "This asset group isn't in the AssetGroupList. Check the account, campaign"
    " and asset group names, or run Refresh."
)
# Columns A to I of an Assets row hold the asset settings.
_INPUT_COLUMNS: int = data_references.Assets.asset_url + 1
# Rows already uploaded or deleted in Google Ads are not sent again on Upload.
_SKIPPED_STATUSES: frozenset[str] = frozenset(
    {
        data_references.RowStatus.uploaded,
        data_references.RowStatus.deleted,
    }
)


class AssetService:
  """Class for Asset Creation.

  Contains all methods to create assets in Google Ads pMax campaings.
  """

  _CallToActionOperation: TypeAlias = Mapping[
      str, str | bool | Mapping[str, int]
  ]

  def __init__(
      self,
      google_ads_client: client.GoogleAdsClient,
      google_ads_service: ads_api.AdService,
      sheet_service: SheetsService,
      drive_service: drive_api.DriveService,
  ) -> None:
    """Constructs the AssetService instance.

    Args:
      google_ads_client: Google Ads API client, dependency injection.
      google_ads_service: Ads Service Class dependency injection.
      sheet_service: Google Sheets API method class.
    """
    self._google_ads_client = google_ads_client
    self._google_ads_service = google_ads_service
    self.sheet_service = sheet_service
    self.drive_service = drive_service

    self.asset_temp_id = -10000
    self._brand_guidelines_by_campaign: dict[tuple[str, str], bool] = {}

  def process_asset_data_and_create(
      self,
      asset_data: Sequence[str | int],
      asset_group_data: Sequence[str | int],
  ) -> None:
    """Process data from the sheet to create assets.

    Args:
      asset_data: Array of Asset data from the sheeet.
      asset_group_data: Array of Asset Group data from the sheet.

    Returns:
      Void. Creates asset via API.
    """
    # operations map contains separated by customer id operations
    # for Asset creation and linking of Assets to Asset Groups.
    # API allows bulk mutation only on the same customer id.
    operations = {}
    message_mapping = {}
    status_to_row_mapping = {}
    for feedback_index, asset in enumerate(asset_data):
      # The Sheets API leaves out the empty cells at the end of a row.
      asset = list(asset) + [""] * (_INPUT_COLUMNS - len(asset))
      has_name = any(
          str(asset[column]).strip()
          for column in (
              data_references.Assets.customer_name,
              data_references.Assets.campaign_name,
              data_references.Assets.asset_group_name,
          )
      )
      if (
          asset[data_references.Assets.status] not in _SKIPPED_STATUSES
          and has_name
      ):
        asset_type = asset[data_references.Assets.type]
        asset_group_details = self.sheet_service.get_sheet_row(
            self.compile_asset_group_alias(asset),
            asset_group_data,
            data_references.SheetNames.asset_groups,
        )
        if not asset_group_details:
          status_to_row_mapping[feedback_index] = {
              "status": data_references.RowStatus.error,
              "message": _ASSET_GROUP_NOT_FOUND_ERROR,
              "asset_group_asset": "",
          }
          continue
        customer_id = asset_group_details[
            data_references.AssetGroupList.customer_id
        ]
        asset_operation = None

        brand_error = self._brand_guidelines_error(
            asset_type, asset_group_details
        )
        if brand_error:
          status_to_row_mapping[feedback_index] = {
              "status": data_references.RowStatus.error,
              "message": brand_error,
              "asset_group_asset": "",
          }
          continue

        try:
          asset_operation = self.create_asset(
              asset_type,
              self.get_asset_value_by_type(asset, asset_type),
              customer_id,
          )
        except ValueError as ex:
          status_to_row_mapping[feedback_index] = {}
          status_to_row_mapping[feedback_index][
              "status"
          ] = data_references.RowStatus.error
          status_to_row_mapping[feedback_index]["message"] = str(ex)
          status_to_row_mapping[feedback_index]["asset_group_asset"] = ""

        if asset_operation:
          if (
              customer_id not in operations.keys()
              or not operations[customer_id]
          ):
            operations[customer_id] = []
          operations[customer_id].append(asset_operation)
          resource_name = asset_operation.asset_operation.create.resource_name

          operations[customer_id].append(
              self.add_asset_to_asset_group(
                  resource_name,
                  asset_group_details[
                      data_references.AssetGroupList.asset_group_id
                  ],
                  asset_type,
                  customer_id,
              )
          )

          # map the index of the row to the resource that is process for allocating errors from the API call later
          message_mapping[resource_name] = feedback_index

    self.upload_assets_to_sheet(
        operations, status_to_row_mapping, message_mapping
    )

  def _brand_guidelines_error(
      self, asset_type: str, asset_group_details: Sequence[str | int]
  ) -> str:
    """Returns a row error if the asset can't be linked to the asset group.

    On a campaign with brand guidelines, Google Ads only accepts the business
    name and logos on the campaign. The setting is read once per campaign.

    Args:
      asset_type: Type of the asset in the row.
      asset_group_details: The asset group's AssetGroupList row.

    Returns:
      The error message for the row, or "" if the asset can be linked.
    """
    if asset_type not in _CAMPAIGN_BRAND_ASSET_TYPES:
      return ""
    key = (
        str(asset_group_details[data_references.AssetGroupList.customer_id]),
        str(asset_group_details[data_references.AssetGroupList.camapign_id]),
    )
    if key not in self._brand_guidelines_by_campaign:
      try:
        self._brand_guidelines_by_campaign[key] = (
            self._google_ads_service.is_brand_guidelines_enabled(*key)
        )
      except ValueError as e:
        return f"Couldn't read the campaign's brand guidelines setting: {e}"
      except errors.GoogleAdsException as e:
        details = "; ".join(error.message for error in e.failure.errors)
        return (
            "Couldn't read the campaign's brand guidelines setting: " + details
        )
    return (
        _BRAND_GUIDELINES_ERROR
        if self._brand_guidelines_by_campaign[key]
        else ""
    )

  def upload_assets_to_sheet(
      self,
      operations: Mapping[str, Mapping[str, str]],
      status_to_row_mapping: MutableMapping[str, MutableMapping[str, str]],
      message_mapping: Mapping[str, str],
  ) -> None:
    """Uploading asset results to the sheet.

    Args:
      operations: List of operations from asset creation.
      status_to_row_mapping: Mapping of the operation statuses and related row
        for uploading to the sheet.
      message_mapping: Mapping of the resourse name and related row for
        uploading to the sheet.
    """
    for customer_id in operations:
      customer_results = self._upload_customer_assets(
          customer_id, operations[customer_id], message_mapping
      )
      self._add_image_urls(customer_id, customer_results)
      status_to_row_mapping.update(customer_results)

    self.sheet_service.bulk_update_sheet_status(
        data_references.SheetNames.assets,
        data_references.Assets.status,
        data_references.Assets.error_message,
        data_references.Assets.asset_group_asset,
        status_to_row_mapping,
        thumbnail_col_id=data_references.Assets.asset_thumbnail,
    )

  def _add_image_urls(
      self, customer_id: str, results: Mapping[int, MutableMapping[str, str]]
  ) -> None:
    """Adds where Google Ads keeps each uploaded image to its row result.

    The Sheet can't show images from Drive or Cloud Storage links, so the row's
    thumbnail shows Google Ads' own copy instead. The row's link stays as it
    is. If the lookup fails, the rows keep their status without a thumbnail.

    Args:
      customer_id: Google Ads customer id.
      results: Mapping of the rows to their status, message and asset group
        asset. Uploaded image rows get an "image_url".
    """
    links = {
        row: result["asset_group_asset"]
        for row, result in results.items()
        if result.get("status") == data_references.RowStatus.uploaded
        and result.get("asset_group_asset", "").rsplit("~", 1)[-1]
        in ads_api.IMAGE_FIELD_TYPES
    }
    if not links:
      return
    try:
      image_urls = self._google_ads_service.retrieve_image_urls(
          customer_id, list(links.values())
      )
    # The rows are already saved in Google Ads, so their status must still be
    # written to the Sheet whatever goes wrong here.
    except Exception as e:  # pylint: disable=broad-exception-caught
      logging.warning(
          "Couldn't read the uploaded images from Google Ads, so their rows get"
          " no thumbnail: %s",
          e,
      )
      return
    for row, link in links.items():
      if link in image_urls:
        results[row]["image_url"] = image_urls[link]

  def _upload_customer_assets(
      self,
      customer_id: str,
      operations: Sequence[Any],
      message_mapping: Mapping[str, int],
  ) -> dict[int, dict[str, str]]:
    """Uploads one account's assets and sends temporary row failures again.

    The rows go to Google Ads with partial failure on, so good rows are saved
    at once. Rows whose errors are all temporary (for example another change
    being saved at the same time) are sent again on their own, up to
    ads_api.MAX_ATTEMPTS times in total. Rows that were saved are never sent
    again.

    Args:
      customer_id: Google Ads customer id.
      operations: Asset and link operations, one pair per row.
      message_mapping: Mapping of the asset resource names to their rows.

    Returns:
      Mapping of the rows to their status, message and asset group asset.

    Raises:
      ValueError: Google Ads rejected the first request as a whole.
    """
    results = {}
    row_mapping = dict(message_mapping)
    # One group per row: [asset, link], or [link] once the asset is created.
    groups = [
        list(operations[index : index + 2])
        for index in range(0, len(operations), 2)
    ]
    for attempt in range(1, ads_api.MAX_ATTEMPTS + 1):
      operations = [operation for group in groups for operation in group]
      response, error_message = self._google_ads_service.bulk_mutate(
          operations, customer_id, True
      )
      if error_message:
        if attempt == 1:
          raise ValueError(f"Couldn't update Assets \n {error_message}")
        # The rows keep the errors of the previous attempt.
        break
      if not response:
        break
      results.update(
          self._google_ads_service.process_asset_results(
              response,
              operations,
              row_mapping,
              data_references.SheetNames.assets,
          )
      )
      if attempt == ads_api.MAX_ATTEMPTS:
        break
      groups = self._groups_to_send_again(groups, response, row_mapping)
      if not groups:
        break
      delay = ads_api.retry_delay(attempt)
      logging.warning(
          "%d Assets rows failed for a temporary reason. Sending them again"
          " in %.1f s (attempt %d of %d).",
          len(groups),
          delay,
          attempt + 1,
          ads_api.MAX_ATTEMPTS,
      )
      time.sleep(delay)
    return results

  def _groups_to_send_again(
      self,
      groups: Sequence[Sequence[Any]],
      response: ads_api.ApiResponse,
      row_mapping: MutableMapping[str, int],
  ) -> list[list[Any]]:
    """Returns the rows that failed only for temporary reasons.

    If a row's asset failed, the asset and link are sent again (the link
    depends on the asset). If only the link failed, the link is sent again with
    the asset that Google Ads created, and that asset is added to row_mapping.

    Args:
      groups: Operations of the last attempt, one group per row: [asset, link]
        or [link].
      response: Response of the last attempt.
      row_mapping: Mapping of the asset resource names to their rows.

    Returns:
      The groups to send again.
    """
    failed = self._google_ads_service.failed_operations(response)
    to_send = []
    index = 0
    for group in groups:
      link_index = index + len(group) - 1
      if len(group) == 2 and index in failed:
        if failed[index]:
          to_send.append(list(group))
      elif failed.get(link_index):
        link_operation = group[-1]
        if len(group) == 2:
          link_operation = self._link_to_created_asset(
              group, response.mutate_operation_responses[index], row_mapping
          )
        if link_operation:
          to_send.append([link_operation])
      index += len(group)
    return to_send

  def _link_to_created_asset(
      self,
      group: Sequence[Any],
      asset_response: Any,
      row_mapping: MutableMapping[str, int],
  ) -> Any | None:
    """Returns a copy of a row's link that points to the created asset.

    Args:
      group: The row's [asset, link] operations.
      asset_response: Google Ads result of the asset operation.
      row_mapping: Mapping of the asset resource names to their rows. The
        created asset is added to it.

    Returns:
      The link operation, or None if Google Ads didn't return the asset.
    """
    created_asset = asset_response.asset_result.resource_name
    if not created_asset:
      return None
    asset_operation, link_operation = group
    row_mapping[created_asset] = row_mapping[
        asset_operation.asset_operation.create.resource_name
    ]
    link_operation = type(link_operation).deserialize(
        type(link_operation).serialize(link_operation)
    )
    link_operation.asset_group_asset_operation.create.asset = created_asset
    return link_operation

  def create_asset(
      self, asset_type: str, asset_value: str, customer_id: str
  ) -> ads_api.AssetOperation | _CallToActionOperation:
    """Set up mutate object for creating asset.

    Args:
      asset_type: Type of Asset.
      asset_value: Input value used to create asset (string).
      customer_id: Google Ads Customer id.

    Returns:
      asset operation array
    """
    mutate_operation = None

    match asset_type:
      case data_references.AssetTypes.youtube_video:
        if not validators.url(asset_value) or not asset_value:
          raise ValueError(f"Asset URL {asset_value} is not a valid URL")
        mutate_operation = self.create_video_asset(asset_value, customer_id)
      case asset_type if asset_type in [
          data_references.AssetTypes.marketing_image,
          data_references.AssetTypes.square_image,
          data_references.AssetTypes.portrait_marketing_image,
          data_references.AssetTypes.square_logo,
          data_references.AssetTypes.landscape_logo,
      ]:
        # Cloud Storage links (gs://...) are checked in their https form.
        if not asset_value or not validators.url(
            drive_api.web_url(asset_value)
        ):
          raise ValueError(f"Asset URL {asset_value} is not a valid URL")
        mutate_operation = self.create_image_asset(
            asset_value,
            f"#{uuid.uuid4()}",
            customer_id,
        )
      case asset_type if asset_type in [
          data_references.AssetTypes.headline,
          data_references.AssetTypes.description,
          data_references.AssetTypes.long_headline,
          data_references.AssetTypes.business_name,
      ]:
        if not asset_value:
          raise ValueError(
              f"Asset text is required to create a {asset_type} Asset"
          )
        mutate_operation = self.create_text_asset(asset_value, customer_id)
      case data_references.AssetTypes.call_to_action:
        if not asset_value:
          raise ValueError(
              f"Call to action is required to create a {asset_type} Asset"
          )
        mutate_operation = self.create_call_to_action_asset(
            asset_value, customer_id
        )

    return mutate_operation

  def create_text_asset(
      self, text: str, customer_id: str
  ) -> ads_api.AssetOperation:
    """Generates the image asset and returns the resource name.

    Args:
      text: full url of the image file.
      customer_id: customer id.

    Returns:
      Asset operation or None.
    """
    asset_service = self._google_ads_client.get_service("AssetService")
    resource_name = asset_service.asset_path(customer_id, self.asset_temp_id)

    self.asset_temp_id -= 1

    # Create and link the Marketing Image Asset.
    asset_operation = self._google_ads_client.get_type("MutateOperation")
    asset = asset_operation.asset_operation.create
    asset.resource_name = resource_name
    asset.text_asset.text = text

    return asset_operation

  def create_image_asset(
      self, image_url: str, name: str, customer_id: str
  ) -> ads_api.AssetOperation:
    """Generates the image asset and returns the resource name.

    Args:
      image_url: full url of the image file.
      name: the name of the image asset.
      customer_id: customer id.

    Returns:
      Asset operation or None.
    """
    # Download image from URL and determine the ratio.
    image_content = self.drive_service.download_asset_content(image_url)

    asset_service = self._google_ads_client.get_service("AssetService")
    resource_name = asset_service.asset_path(customer_id, self.asset_temp_id)

    self.asset_temp_id -= 1

    # Create and link the Marketing Image Asset.
    asset_operation = self._google_ads_client.get_type("MutateOperation")
    asset = asset_operation.asset_operation.create
    asset.name = name
    asset.type = self._google_ads_client.enums.AssetTypeEnum.IMAGE
    asset.resource_name = resource_name
    asset.image_asset.full_size.url = drive_api.web_url(image_url)
    asset.image_asset.data = image_content
    return asset_operation

  def create_video_asset(
      self, video_url: str, customer_id: str
  ) -> ads_api.AssetOperation:
    """Generates the image asset and returns the resource name.

    Args:
      video_url: full url of the image file.
      customer_id: customer id.

    Returns:
      Asset operation or None.
    """
    youtube_id = self._google_ads_service._retrieve_yt_id(video_url)

    asset_service = self._google_ads_client.get_service("AssetService")
    resource_name = asset_service.asset_path(customer_id, self.asset_temp_id)

    self.asset_temp_id -= 1

    # Create and link the Marketing Image Asset.
    asset_operation = self._google_ads_client.get_type("MutateOperation")
    asset = asset_operation.asset_operation.create
    asset.resource_name = resource_name
    asset.youtube_video_asset.youtube_video_title = (
        f"Marketing Video #{uuid.uuid4()}"
    )
    asset.youtube_video_asset.youtube_video_id = youtube_id

    return asset_operation

  def create_call_to_action_asset(
      self, action_selection: str, customer_id: int
  ) -> _CallToActionOperation | None:
    """Generates the image asset and returns the resource name.

    Args:
      action_selection: selection from call to action ENUM
      customer_id: customer id.

    Returns:
      Asset operation or None.
    """
    asset_service = self._google_ads_client.get_service("AssetService")
    resource_name = asset_service.asset_path(customer_id, self.asset_temp_id)
    call_to_action_type = action_selection.upper().replace(" ", "_")

    self.asset_temp_id -= 1

    asset_operation = self._google_ads_client.get_type("MutateOperation")
    asset = asset_operation.asset_operation.create
    asset.resource_name = resource_name
    asset.call_to_action_asset.call_to_action = (
        self._google_ads_client.enums.CallToActionTypeEnum[call_to_action_type]
    )

    return asset_operation

  def add_asset_to_asset_group(
      self,
      resource_name: str,
      asset_group_id: str,
      asset_type: str,
      customer_id: int,
  ) -> ads_api.AssetToAssetGroupOperation:
    """Adds the asset resource to an asset group.

    Args:
      resource_name: resource name of the asset group.
      asset_group_id: Google Ads asset group id.
      asset_type: Asset type.
      customer_id: customer id.

    Returns:
      Asset group operation object.
    """
    asset_group_service = self._google_ads_client.get_service(
        "AssetGroupService"
    )

    asset_group_asset_operation = self._google_ads_client.get_type(
        "MutateOperation"
    )
    asset_group_asset = (
        asset_group_asset_operation.asset_group_asset_operation.create
    )

    asset_group_asset.field_type = (
        self._google_ads_client.enums.AssetFieldTypeEnum[asset_type]
    )
    asset_group_asset.asset_group = asset_group_service.asset_group_path(
        customer_id,
        asset_group_id,
    )
    asset_group_asset.asset = resource_name

    return asset_group_asset_operation

  def get_asset_value_by_type(
      self, asset_data: Sequence[Any], asset_type: str
  ) -> str:
    """Checks asset data and returns assetvalue based on the asset type.

    Args:
      asset_data: Array of asset data.
      asset_type: Type of the asset.

    Returns:
      Value of the asset.
    """
    match asset_type:
      case data_references.AssetTypes.headline:
        asset_value = (
            asset_data[data_references.Assets.asset_text]
            if data_references.Assets.asset_text < len(asset_data)
            else ""
        )
      case data_references.AssetTypes.description:
        asset_value = (
            asset_data[data_references.Assets.asset_text]
            if data_references.Assets.asset_text < len(asset_data)
            else ""
        )
      case data_references.AssetTypes.long_headline:
        asset_value = (
            asset_data[data_references.Assets.asset_text]
            if data_references.Assets.asset_text < len(asset_data)
            else ""
        )
      case data_references.AssetTypes.business_name:
        asset_value = (
            asset_data[data_references.Assets.asset_text]
            if data_references.Assets.asset_text < len(asset_data)
            else ""
        )
      case data_references.AssetTypes.call_to_action:
        asset_value = (
            asset_data[data_references.Assets.asset_call_to_action]
            if data_references.Assets.asset_call_to_action < len(asset_data)
            else ""
        )
      case _:
        asset_value = (
            asset_data[data_references.Assets.asset_url]
            if data_references.Assets.asset_url < len(asset_data)
            else ""
        )

    return asset_value

  def compile_asset_group_alias(
      self, sheet_row: Sequence[str | int]
  ) -> str | None:
    """Helper method to compile asset group alias from row content.

    Args:
      sheet_row: List of strings representing one row input from the
        spreadsheet.

    Returns:
      String value of the asset group alias or None.
    """
    result = None

    if (
        len(sheet_row) >= data_references.Assets.asset_group_name + 1
        and sheet_row[data_references.Assets.customer_name].strip()
        and sheet_row[data_references.Assets.campaign_name].strip()
        and sheet_row[data_references.Assets.asset_group_name].strip()
    ):
      result = (
          sheet_row[data_references.Assets.customer_name]
          + ";"
          + sheet_row[data_references.Assets.campaign_name]
          + ";"
          + sheet_row[data_references.Assets.asset_group_name]
      )

    return result
