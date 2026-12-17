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
"""Provides functionality to create campaigns."""

from collections.abc import Mapping, Sequence
import datetime
import math
import uuid
from absl import logging
import ads_api
from asset_creation import AssetService
import data_references
from google.ads.googleads import client
from google.ads.googleads import errors
from sheet_api import SheetsService
import utils


_CUSTOMER_ID: str = "customer_id"
_OPERATIONS: str = "operations"
_ERROR_LOG: str = "error_log"
_NEW_CUSTOMER_TARGET: str = "new_customer_target_option"
_DATE_FORMAT: str = "%Y-%m-%d"
# Columns A to O of a NewCampaigns row hold the campaign settings.
_INPUT_COLUMNS: int = data_references.NewCampaigns.logo + 1
# Index of the campaign operation in the operations sent for one row.
_CAMPAIGN_OPERATION_INDEX: int = 1

_NewCustomer = data_references.NewCustomerAcquisition
# NewCustomerAcquisition Sheet value -> target option of the campaign's link to
# the account's new customer acquisition goal in Google Ads API v26
# (CustomerLifecycleOptimizationMode). None means the campaign gets no link,
# which is how Google Ads treats new and existing customers the same.
_NEW_CUSTOMER_TARGET_OPTIONS: Mapping[str, str | None] = {
    _NewCustomer.target_all_equally: None,
    _NewCustomer.bid_higher_for_new_customer: "TARGET_ALL",
    _NewCustomer.target_new_customer: "TARGET_SPECIFIC",
}
_NO_GOAL_NOTE: str = (
    "Campaign created without the new-customer goal: this account has no"
    " customer acquisition goal in Google Ads. Set one up in Google Ads, then"
    " turn it on in the campaign settings."
)
_BRAND_ASSETS_INCOMPLETE: str = (
    "Fill in both Business Name and Logo to turn on brand guidelines, or leave"
    " both blank."
)


def _pad_row(row: Sequence[str]) -> list[str]:
  """Adds the blank cells that the Sheets API leaves out at the end of a row."""
  return list(row) + [""] * (_INPUT_COLUMNS - len(row))


def _is_positive_number(value: str) -> bool:
  """Returns True if value is a finite number above zero, like "5" or "2.5"."""
  try:
    number = float(value)
  except ValueError:
    return False
  return math.isfinite(number) and number > 0


def _to_micros(value: str) -> int:
  """Converts an amount like "2.5" to Google Ads micros (2500000)."""
  return int(round(float(value) * 1_000_000))


def _parse_optional_date(value: str, column_name: str) -> datetime.date | None:
  """Parses an optional date in YYYY-MM-DD format.

  Args:
    value: Date text from the sheet. Blank means no date.
    column_name: Column name to show in the error message.

  Returns:
    The date, or None if value is blank.

  Raises:
    ValueError: If value isn't blank and isn't in YYYY-MM-DD format.
  """
  if not value.strip():
    return None
  try:
    return datetime.datetime.strptime(value.strip(), _DATE_FORMAT).date()
  except ValueError as e:
    raise ValueError(
        f"{column_name} should be in YYYY-MM-DD format (got '{value}')."
    ) from e


def _parse_new_customer_target_option(
    value: str, bidding_strategy: str
) -> str | None:
  """Returns the Google Ads target option for a NewCustomerAcquisition value.

  Args:
    value: NewCustomerAcquisition cell. Case and spaces don't matter, and blank
      means TARGET_ALL_EQUALLY.
    bidding_strategy: Bidding Strategy cell of the same row.

  Returns:
    TARGET_ALL or TARGET_SPECIFIC, or None if the campaign gets no
    new-customer goal.

  Raises:
    ValueError: If value isn't one of the allowed values, or if bidding higher
      for new customers is asked for without the MaximizeConversionValue
      bidding strategy.
  """
  mode = (
      value.strip().upper().replace(" ", "_") or _NewCustomer.target_all_equally
  )
  if mode not in _NEW_CUSTOMER_TARGET_OPTIONS:
    raise ValueError(
        f"NewCustomerAcquisition '{value}' isn't valid. Use"
        f" {_NewCustomer.target_all_equally},"
        f" {_NewCustomer.bid_higher_for_new_customer} or"
        f" {_NewCustomer.target_new_customer}, or leave it blank."
    )
  if (
      mode == _NewCustomer.bid_higher_for_new_customer
      and bidding_strategy != "MaximizeConversionValue"
  ):
    # Bidding higher means adding value for new customers, so Google Ads needs
    # a value-based bidding strategy.
    raise ValueError(
        f"{_NewCustomer.bid_higher_for_new_customer} needs the"
        " MaximizeConversionValue bidding strategy."
    )
  return _NEW_CUSTOMER_TARGET_OPTIONS[mode]


class CampaignService:
  """Class for Campaign Creation.

  Contains all methods to create pMax Campaings in Google Ads.

  Attributes:
    google_ads_service: instance of google_ads_service.
    sheet_service: Instance of Google Ads API client.
    _google_ads_client: instance of sheet_service for dependancy injection.
    budget_temporary_id: Temp ID used to identify and assign Budgets operations
      to campaign operations, prior to API upload.
    performance_max_campaign_temporary_id: Temp ID used to identify and assign
      link API operations to a campaign operation, prior to API upload.
  """

  def __init__(
      self,
      google_ads_service: ads_api.AdService,
      sheet_service: SheetsService,
      google_ads_client: client.GoogleAdsClient,
      asset_service: AssetService | None = None,
  ) -> None:
    """Constructs the CampaignService instance.

    Args:
      google_ads_service: instance of google_ads_service.
      sheet_service: instance of sheet_service for dependancy injection.
      google_ads_client: Instance of Google Ads API client.
      asset_service: Builds the business name and logo assets of campaigns with
        brand guidelines. Needed only for rows that fill in both.
    """
    self.google_ads_service = google_ads_service
    self.sheet_service = sheet_service
    self._google_ads_client = google_ads_client
    self._asset_service = asset_service
    self.budget_temporary_id = -2000
    self.performance_max_campaign_temporary_id = -100
    # New customer acquisition goal of each account, looked up once per run.
    self._new_customer_goals: dict[str, str | None] = {}

  def process_campaign_input_sheet(
      self, new_campaign_data: list[list[str]]
  ) -> None:
    """Loops through input Lists, and decides on next action.

    Skips rows that are already uploaded and rows without an account name and
    a campaign name, like empty rows. Every other row goes through the
    Campaign Creation flow, even when its last, optional columns are blank.
    Results of campaign creation are processed and output is logged and
    written to the spreadsheet.

    Args:
      new_campaign_data: Actual data for creating new campaigns in array form.

    Returns:
      None.
    """

    for row_num, row in enumerate(new_campaign_data):
      result = None
      cells = _pad_row(row)
      uploaded = (
          cells[data_references.NewCampaigns.campaign_upload_status]
          == data_references.RowStatus.uploaded
      )
      has_name = bool(
          cells[data_references.NewCampaigns.customer_name].strip()
          or cells[data_references.NewCampaigns.campaign_name].strip()
      )
      if not uploaded and has_name:
        result = self.process_campaign_data_and_create_campaigns(row)
        if result:
          self._upload_campaign(result, row_num)

  def _upload_campaign(
      self, result: Mapping[str, str | None], row_num: int
  ) -> None:
    """Sends one row's campaign to Google Ads and writes the row status.

    Rows without a new-customer goal go through the shared upload flow. For the
    others, the goal is linked right after the campaign is created. If that
    fails, the row is still UPLOADED, with a note: ERROR rows are sent again on
    the next Upload, which would create the campaign a second time.

    Args:
      result: Output of process_campaign_data_and_create_campaigns.
      row_num: Index of the row among the data rows.
    """
    target_option = result.get(_NEW_CUSTOMER_TARGET)
    if result[_ERROR_LOG] or not target_option:
      utils.process_operations_and_errors(
          result[_CUSTOMER_ID],
          result[_OPERATIONS],
          result[_ERROR_LOG],
          row_num,
          self.sheet_service,
          self.google_ads_service,
          data_references.SheetNames.new_campaigns,
      )
      return

    customer_id = result[_CUSTOMER_ID]
    response, error_message = self.google_ads_service.bulk_mutate(
        result[_OPERATIONS], customer_id
    )
    note = ""
    if response:
      campaign_resource_name = response.mutate_operation_responses[
          _CAMPAIGN_OPERATION_INDEX
      ].campaign_result.resource_name
      note = self._set_new_customer_goal(
          customer_id, campaign_resource_name, target_option
      )
    utils.process_api_response_and_errors(
        response,
        error_message,
        row_num,
        self.sheet_service.get_sheet_id(
            data_references.SheetNames.new_campaigns
        ),
        data_references.SheetNames.new_campaigns,
        self.sheet_service,
        success_message=note,
    )

  def _set_new_customer_goal(
      self, customer_id: str, campaign_resource_name: str, target_option: str
  ) -> str:
    """Links a new campaign to the account's new customer acquisition goal.

    Args:
      customer_id: Google ads customer id.
      campaign_resource_name: Resource name of the campaign just created.
      target_option: TARGET_ALL or TARGET_SPECIFIC.

    Returns:
      A note for the row if the goal couldn't be set, or "" if it was set.
    """
    try:
      if customer_id not in self._new_customer_goals:
        self._new_customer_goals[customer_id] = (
            self.google_ads_service.retrieve_new_customer_goal(customer_id)
        )
      goal_resource_name = self._new_customer_goals[customer_id]
      if not goal_resource_name:
        return _NO_GOAL_NOTE
      self.google_ads_service.link_new_customer_goal(
          customer_id, campaign_resource_name, goal_resource_name, target_option
      )
    except errors.GoogleAdsException as ex:
      details = " ".join(error.message for error in ex.failure.errors)
      logging.error(
          'Request with ID "%s" to set the new-customer goal failed: %s',
          ex.request_id,
          details,
      )
      return (
          "Campaign created without the new-customer goal. Google Ads said:"
          f" {details} Turn it on in the campaign settings in Google Ads."
      )
    except Exception:
      # Deliberately broad: the campaign already exists, so the row must still
      # be marked UPLOADED, whatever went wrong with the goal.
      logging.exception("Setting the new-customer goal failed.")
      return (
          "Campaign created without the new-customer goal because of an"
          " unexpected error. Turn it on in the campaign settings in Google Ads."
      )
    return ""

  def process_campaign_data_and_create_campaigns(
      self, campaign_data: list[str]
  ) -> Mapping[str, tuple[ads_api.BudgetOperation, ads_api.CampaignOperation]]:
    """Creates campaigns via google API based.

    Args:
      campaign_data: List of strings, needed for creating new campaigns.

    Returns:
      Values for Customer Id, Google Ads API Mutate operations or an Error
      Message to write to the sheet. For example:

        {'customer_id': '123456',
         'operations': (ads_api.BudgetOperation, ads_api.CampaignOperation),
         'error_log': 'Target ROAS and CPA should be a number.'}
    """
    campaign_data = _pad_row(campaign_data)
    customer_name = campaign_data[data_references.NewCampaigns.customer_name]
    customer_id = None
    if customer_name.strip():
      customer_id = utils.retrieve_customer_id(
          customer_name, self.sheet_service
      )
    if not customer_id:
      return {
          _CUSTOMER_ID: None,
          _OPERATIONS: None,
          _ERROR_LOG: (
              f"Account '{customer_name}' isn't in the CustomerList."
              if customer_name.strip()
              else "Account Name can't be empty."
          ),
      }

    logging.info("Creating Budget API Operation")
    budget_error = None
    budget_operation = None
    try:
      budget_operation = self.create_campaign_budget_operation(
          customer_id,
          campaign_data[data_references.NewCampaigns.campaign_budget],
          campaign_data[data_references.NewCampaigns.budget_delivery_method],
      )
    except ValueError as e:
      budget_error = str(e)

    logging.info("Creating pMax Campaign API Operation")
    business_name = campaign_data[
        data_references.NewCampaigns.business_name
    ].strip()
    logo = campaign_data[data_references.NewCampaigns.logo].strip()
    # Filling in both turns brand guidelines on. Google Ads needs both as
    # campaign assets then, and the setting can't be turned off later.
    brand_guidelines_enabled = bool(business_name and logo)
    brand_error = (
        _BRAND_ASSETS_INCOMPLETE if bool(business_name) != bool(logo) else None
    )
    campaign_error = None
    campaign_operation = None
    try:
      campaign_operation = self.create_pmax_campaign_operation(
          customer_id,
          campaign_data[data_references.NewCampaigns.campaign_name],
          campaign_data[data_references.NewCampaigns.campaign_status],
          campaign_data[data_references.NewCampaigns.campaign_target_roas],
          campaign_data[data_references.NewCampaigns.campaign_target_cpa],
          campaign_data[data_references.NewCampaigns.bidding_strategy],
          campaign_data[data_references.NewCampaigns.campaign_start_date],
          campaign_data[data_references.NewCampaigns.campaign_end_date],
          campaign_data[data_references.NewCampaigns.eu_political_ads],
          brand_guidelines_enabled,
      )
    except ValueError as e:
      campaign_error = str(e)

    brand_operations = []
    if brand_guidelines_enabled and not campaign_error:
      try:
        brand_operations = self._brand_asset_operations(
            customer_id, business_name, logo
        )
      except ValueError as e:
        brand_error = f"Logo: {e}"

    new_customer_error = None
    new_customer_target_option = None
    try:
      new_customer_target_option = _parse_new_customer_target_option(
          campaign_data[data_references.NewCampaigns.new_customer_acquisition],
          campaign_data[data_references.NewCampaigns.bidding_strategy],
      )
    except ValueError as e:
      new_customer_error = str(e)

    error_message = "\n".join(
        x
        for x in [budget_error, campaign_error, brand_error, new_customer_error]
        if x
    )

    result = {
        _CUSTOMER_ID: customer_id,
        _OPERATIONS: (budget_operation, campaign_operation, *brand_operations),
        _ERROR_LOG: error_message,
        _NEW_CUSTOMER_TARGET: new_customer_target_option,
    }

    if error_message:
      result[_OPERATIONS] = None

    return result

  def _brand_asset_operations(
      self, customer_id: str, business_name: str, logo: str
  ) -> list[ads_api.AssetOperation]:
    """Builds the brand guidelines assets of the campaign being created.

    The business name and logo assets are created and linked to the campaign in
    the same request as the campaign itself, using its temporary ID. They come
    after the budget and campaign: first the two assets, then the two links.

    Args:
      customer_id: Google ads customer id.
      business_name: Business Name cell.
      logo: Logo cell: a Drive, Cloud Storage or web link to a square image.

    Returns:
      The asset operations followed by the campaign asset operations.

    Raises:
      ValueError: If the logo link isn't valid or the image can't be read.
    """
    if self._asset_service is None:
      raise ValueError("Brand guidelines can't be set up in this run.")
    campaign_resource_name = self._google_ads_client.get_service(
        "CampaignService"
    ).campaign_path(customer_id, self.performance_max_campaign_temporary_id)
    field_types = self._google_ads_client.enums.AssetFieldTypeEnum
    asset_operations = []
    link_operations = []
    for asset_type, value, field_type in (
        (
            data_references.AssetTypes.business_name,
            business_name,
            field_types.BUSINESS_NAME,
        ),
        (data_references.AssetTypes.square_logo, logo, field_types.LOGO),
    ):
      asset_operation = self._asset_service.create_asset(
          asset_type, value, customer_id
      )
      asset_operations.append(asset_operation)
      link_operation = self._google_ads_client.get_type("MutateOperation")
      campaign_asset = link_operation.campaign_asset_operation.create
      campaign_asset.asset = (
          asset_operation.asset_operation.create.resource_name
      )
      campaign_asset.campaign = campaign_resource_name
      campaign_asset.field_type = field_type
      link_operations.append(link_operation)
    return [*asset_operations, *link_operations]

  def create_campaign_budget_operation(
      self, customer_id: str, budget: str, budget_delivery_method: str
  ) -> ads_api.BudgetOperation:
    """Set up mutate object for creating campaign and budget for the campaign.

    Args:
      customer_id: Google ads customer id.
      budget: Budget for the campaign, for example "70" or "70.5".
      budget_delivery_method: The delivery method that determines the rate at
        which the campaign budget is spent. STANDARD or ACCELERATED

    Returns:
      Google Ads API MutateOperation for a campaign budget.

    Raises:
      ValueError: In case budget or budget_delivery_method are not in required
          format.
    """
    if not _is_positive_number(budget):
      raise ValueError("Campaign Budget should be a positive number.")

    if budget_delivery_method not in ("STANDARD", "ACCELERATED"):
      raise ValueError(
          "Budget delivery method should be either STANDARD or ACCELERATED."
      )

    mutate_operation = self._google_ads_client.get_type("MutateOperation")
    campaign_budget_operation = mutate_operation.campaign_budget_operation
    campaign_budget = campaign_budget_operation.create
    campaign_budget.name = f"Performance Max campaign budget #{uuid.uuid4()}"
    campaign_budget.amount_micros = _to_micros(budget)
    campaign_budget.delivery_method = budget_delivery_method
    campaign_budget.explicitly_shared = False

    self.budget_temporary_id -= 1
    campaign_budget.resource_name = self._google_ads_client.get_service(
        "CampaignBudgetService"
    ).campaign_budget_path(customer_id, self.budget_temporary_id)

    return mutate_operation

  def create_pmax_campaign_operation(
      self,
      customer_id: str,
      campaign_name: str,
      campaign_status: str,
      target_roas: str,
      target_cpa: str,
      bidding_strategy: str,
      start_date: str,
      end_date: str,
      eu_political_ads: str,
      brand_guidelines_enabled: bool = False,
  ) -> ads_api.CampaignOperation:
    """Creates a MutateOperation that creates a new Performance Max campaign.

    A temporary ID will be assigned to this campaign so that it can
    be referenced by other objects being created in the same Mutate request.

    Args:
      customer_id: Google ads customer id.
      campaign_name: Name for the campaign.
      campaign_status: ENABLED or PAUSED
      target_roas: Optional. The chosen revenue (based on conversion data) per
        unit of spend, for example "3.5". Value must be between 0.01 and
        1000.0, inclusive. Blank means no target.
      target_cpa: Optional. Average CPA target, for example "2.5". This target
        should be greater than or equal to minimum billable unit based on the
        currency for the account. Blank means no target.
      bidding_strategy: MaximizeConversions or MaximizeConversionValue bidding
        strategy.
      start_date: Optional. Start date for the campaign in format 'YYYY-MM-DD'.
        Blank means the campaign can start right away.
      end_date: Optional. End date for the campaign in format 'YYYY-MM-DD'.
        Blank means the campaign has no end date.
      eu_political_ads: String value containing self declaration on whether the
        campaign contains EU Political Ads.
      brand_guidelines_enabled: Set if the campaign is enabled for brand guidelines.

    Returns:
      Google Ads API MutateOperation for a Performance Max campaign.

    Raises:
      ValueError: If a value is missing or not in the required format, or if
        End Date is before Start Date.
    """
    if not campaign_name.strip():
      raise ValueError("Campaign Name can't be empty.")

    mutate_operation = self._google_ads_client.get_type("MutateOperation")
    campaign = mutate_operation.campaign_operation.create
    campaign.name = campaign_name

    if bidding_strategy == "MaximizeConversions":
      campaign.bidding_strategy_type = (
          self._google_ads_client.enums.BiddingStrategyTypeEnum.MAXIMIZE_CONVERSIONS
      )
      if not target_cpa.strip():
        # An empty MaximizeConversions message means no CPA target.
        campaign.maximize_conversions = self._google_ads_client.get_type(
            "MaximizeConversions"
        )
      elif _is_positive_number(target_cpa):
        campaign.maximize_conversions.target_cpa_micros = _to_micros(target_cpa)
      else:
        raise ValueError(
            "Target CPA should be a positive number, or blank for no target."
        )
    elif bidding_strategy == "MaximizeConversionValue":
      campaign.bidding_strategy_type = (
          self._google_ads_client.enums.BiddingStrategyTypeEnum.MAXIMIZE_CONVERSION_VALUE
      )
      if not target_roas.strip():
        # An empty MaximizeConversionValue message means no ROAS target.
        campaign.maximize_conversion_value = self._google_ads_client.get_type(
            "MaximizeConversionValue"
        )
      elif _is_positive_number(target_roas):
        campaign.maximize_conversion_value.target_roas = float(target_roas)
      else:
        raise ValueError(
            "Target ROAS should be a positive number, or blank for no target."
        )
    else:
      raise ValueError(
          "Bidding Strategy should be either MaximizeConversions or"
          " MaximizeConversionValue."
      )

    match campaign_status:
      case data_references.ApiStatus.paused:
        campaign.status = (
            self._google_ads_client.enums.CampaignStatusEnum.PAUSED
        )
      case data_references.ApiStatus.enabled:
        campaign.status = (
            self._google_ads_client.enums.CampaignStatusEnum.ENABLED
        )
      case _:
        raise ValueError("Campaign Status should be either ENABLED or PAUSED.")

    campaign.advertising_channel_type = (
        self._google_ads_client.enums.AdvertisingChannelTypeEnum.PERFORMANCE_MAX
    )

    # Final URL expansion stays at the Performance Max default (on). The old
    # url_expansion_opt_out field was removed in Ads API v22.

    self.performance_max_campaign_temporary_id -= 1
    campaign_service = self._google_ads_client.get_service("CampaignService")
    campaign.resource_name = campaign_service.campaign_path(
        customer_id, self.performance_max_campaign_temporary_id
    )

    campaign.campaign_budget = campaign_service.campaign_budget_path(
        customer_id, self.budget_temporary_id
    )

    # Ads API v23 replaced start_date/end_date with *_date_time fields in
    # "yyyy-MM-dd HH:mm:ss" format. Whole days run from 00:00:00 to 23:59:59.
    parsed_start_date = _parse_optional_date(start_date, "Start Date")
    parsed_end_date = _parse_optional_date(end_date, "End Date")
    if (
        parsed_start_date is not None
        and parsed_end_date is not None
        and parsed_end_date < parsed_start_date
    ):
      raise ValueError("End Date can't be before Start Date.")
    if parsed_start_date is not None:
      campaign.start_date_time = f"{parsed_start_date:{_DATE_FORMAT}} 00:00:00"
    if parsed_end_date is not None:
      campaign.end_date_time = f"{parsed_end_date:{_DATE_FORMAT}} 23:59:59"

    # Declare whether or not this campaign serves political ads targeting the
    # EU.
    match eu_political_ads:
      case data_references.EuPoliticalAds.no:
        campaign.contains_eu_political_advertising = (
            self._google_ads_client.enums.EuPoliticalAdvertisingStatusEnum.DOES_NOT_CONTAIN_EU_POLITICAL_ADVERTISING
        )
      case data_references.EuPoliticalAds.yes:
        campaign.contains_eu_political_advertising = (
            self._google_ads_client.enums.EuPoliticalAdvertisingStatusEnum.CONTAINS_EU_POLITICAL_ADVERTISING
        )
      case _:
        raise ValueError(
            "EU political ads should be either"
            f" {data_references.EuPoliticalAds.yes} or"
            f" {data_references.EuPoliticalAds.no}."
        )

    campaign.brand_guidelines_enabled = brand_guidelines_enabled

    return mutate_operation
