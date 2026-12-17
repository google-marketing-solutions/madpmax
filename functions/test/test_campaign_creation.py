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
"""Tests for campaign_creation.

The operations are built with a real Google Ads API client for the version the
Cloud Function uses, so a field that doesn't exist in that version fails here
instead of in production. No request is sent.
"""

import unittest
from unittest import mock

import asset_creation
import campaign_creation
import data_references
from google.ads.googleads import client
from google.ads.googleads import errors
from google.ads.googleads.v26.errors.types import errors as error_types
from google.auth import credentials
import main

_ACCOUNT_NAME = "Test account"
_CUSTOMER_ID = "1234567890"
_NOT_POSITIVE_NUMBERS = ("0", "-5", "nan", "inf", "ten")


def _make_ads_client() -> client.GoogleAdsClient:
  """Returns an offline Google Ads API client for the function's version."""
  return client.GoogleAdsClient(
      credentials=credentials.AnonymousCredentials(),
      version=main._API_VERSIONAPI_VERSION,  # pylint: disable=protected-access
      use_proto_plus=True,
  )


def _make_row(
    *,
    upload_status: str = "",
    customer_name: str = _ACCOUNT_NAME,
    campaign_name: str = "Test campaign",
    target_cpa: str = "5",
    start_date: str = "2026-12-01",
    end_date: str = "2026-12-31",
    bidding_strategy: str = "MaximizeConversions",
    new_customer_acquisition: str | None = None,
    business_name: str | None = None,
    logo: str | None = None,
) -> list[str]:
  """Returns a valid NewCampaigns row (columns A to L) with the given values.

  Args:
    upload_status: Value of the upload status column.
    customer_name: Value of the account name column.
    campaign_name: Value of the campaign name column.
    target_cpa: Value of the Target CPA column.
    start_date: Value of the Start Date column.
    end_date: Value of the End Date column.
    bidding_strategy: Value of the Bidding Strategy column.
    new_customer_acquisition: Value of the NewCustomerAcquisition column (M).
      None leaves the row at column L, like the Sheets API does for blank
      cells at the end of a row.
    business_name: Value of the Business Name column (N). None leaves it out.
    logo: Value of the Logo column (O). None leaves it out.
  """
  row = [
      upload_status,
      customer_name,
      campaign_name,
      "10",
      "STANDARD",
      data_references.ApiStatus.paused,
      bidding_strategy,
      "",
      target_cpa,
      start_date,
      end_date,
      data_references.EuPoliticalAds.no,
  ]
  if (new_customer_acquisition, business_name, logo) != (None, None, None):
    row.append(new_customer_acquisition or "")
  if business_name is not None or logo is not None:
    row.extend([business_name or "", logo or ""])
  return row


class CampaignServiceTest(unittest.TestCase):

  def setUp(self):
    super().setUp()
    self.campaign_service = campaign_creation.CampaignService(
        mock.Mock(), mock.Mock(), _make_ads_client()
    )

  def _create_campaign(self, **overrides):
    """Builds a campaign operation with valid defaults and returns the campaign.

    Args:
      **overrides: Arguments to override in create_pmax_campaign_operation.
    """
    arguments = {
        "customer_id": _CUSTOMER_ID,
        "campaign_name": "Test campaign",
        "campaign_status": data_references.ApiStatus.paused,
        "target_roas": "",
        "target_cpa": "5",
        "bidding_strategy": "MaximizeConversions",
        "start_date": "2026-12-01",
        "end_date": "2026-12-31",
        "eu_political_ads": data_references.EuPoliticalAds.no,
    }
    arguments.update(overrides)
    operation = self.campaign_service.create_pmax_campaign_operation(
        **arguments
    )
    return operation.campaign_operation.create

  def test_sets_start_and_end_date_time_for_whole_days(self):
    campaign = self._create_campaign()

    self.assertEqual(campaign.start_date_time, "2026-12-01 00:00:00")
    self.assertEqual(campaign.end_date_time, "2026-12-31 23:59:59")

  def test_blank_dates_leave_start_and_end_unset(self):
    for blank in ("", "  "):
      with self.subTest(blank=blank):
        campaign = self._create_campaign(start_date=blank, end_date=blank)

        self.assertNotIn("start_date_time", campaign)
        self.assertNotIn("end_date_time", campaign)

  def test_sets_only_the_dates_that_are_filled_in(self):
    start_only = self._create_campaign(end_date="")
    end_only = self._create_campaign(start_date="")

    self.assertEqual(start_only.start_date_time, "2026-12-01 00:00:00")
    self.assertNotIn("end_date_time", start_only)
    self.assertNotIn("start_date_time", end_only)
    self.assertEqual(end_only.end_date_time, "2026-12-31 23:59:59")

  def test_allows_a_one_day_campaign(self):
    campaign = self._create_campaign(
        start_date="2026-12-24", end_date="2026-12-24"
    )

    self.assertEqual(campaign.start_date_time, "2026-12-24 00:00:00")
    self.assertEqual(campaign.end_date_time, "2026-12-24 23:59:59")

  def test_rejects_an_end_date_before_the_start_date(self):
    with self.assertRaisesRegex(ValueError, "End Date can't be before"):
      self._create_campaign(start_date="2026-12-31", end_date="2026-12-01")

  def test_rejects_dates_in_another_format(self):
    with self.assertRaisesRegex(ValueError, "Start Date should be in YYYY"):
      self._create_campaign(start_date="01/12/2026")
    with self.assertRaisesRegex(ValueError, "End Date should be in YYYY"):
      self._create_campaign(end_date="31-12-2026")

  def test_keeps_the_default_final_url_expansion(self):
    campaign = self._create_campaign()

    self.assertFalse(campaign.asset_automation_settings)

  def test_sets_target_cpa_for_maximize_conversions(self):
    campaign = self._create_campaign(target_cpa="5")

    self.assertEqual(campaign.maximize_conversions.target_cpa_micros, 5_000_000)

  def test_sets_target_roas_for_maximize_conversion_value(self):
    campaign = self._create_campaign(
        bidding_strategy="MaximizeConversionValue",
        target_roas="3",
        target_cpa="",
    )

    self.assertEqual(campaign.maximize_conversion_value.target_roas, 3.0)

  def test_accepts_decimal_targets(self):
    cpa_campaign = self._create_campaign(target_cpa="2.5")
    roas_campaign = self._create_campaign(
        bidding_strategy="MaximizeConversionValue", target_roas="3.5"
    )

    self.assertEqual(
        cpa_campaign.maximize_conversions.target_cpa_micros, 2_500_000
    )
    self.assertEqual(roas_campaign.maximize_conversion_value.target_roas, 3.5)

  def test_blank_target_cpa_means_no_target(self):
    campaign = self._create_campaign(target_cpa=" ")

    self.assertIn("maximize_conversions", campaign)
    self.assertEqual(campaign.maximize_conversions.target_cpa_micros, 0)

  def test_blank_target_roas_means_no_target(self):
    campaign = self._create_campaign(
        bidding_strategy="MaximizeConversionValue", target_roas=""
    )

    self.assertIn("maximize_conversion_value", campaign)
    self.assertEqual(campaign.maximize_conversion_value.target_roas, 0)

  def test_rejects_targets_that_are_not_positive_numbers(self):
    for value in _NOT_POSITIVE_NUMBERS:
      with self.subTest(value=value):
        with self.assertRaisesRegex(ValueError, "Target CPA should be"):
          self._create_campaign(target_cpa=value)
        with self.assertRaisesRegex(ValueError, "Target ROAS should be"):
          self._create_campaign(
              bidding_strategy="MaximizeConversionValue", target_roas=value
          )

  def test_creates_a_paused_performance_max_campaign(self):
    campaign = self._create_campaign()

    self.assertEqual(campaign.status.name, data_references.ApiStatus.paused)
    self.assertEqual(campaign.advertising_channel_type.name, "PERFORMANCE_MAX")

  def test_rejects_an_empty_campaign_name(self):
    with self.assertRaisesRegex(ValueError, "Campaign Name can't be empty"):
      self._create_campaign(campaign_name=" ")

  def test_rejects_an_unknown_campaign_status(self):
    for status in ("", "ACTIVE"):
      with self.subTest(status=status):
        with self.assertRaisesRegex(ValueError, "Campaign Status should be"):
          self._create_campaign(campaign_status=status)

  def test_rejects_an_unknown_eu_political_ads_value(self):
    for value in ("", "NO"):
      with self.subTest(value=value):
        with self.assertRaisesRegex(ValueError, "EU political ads should be"):
          self._create_campaign(eu_political_ads=value)

  def test_budget_operation_sets_amount_in_micros(self):
    operation = self.campaign_service.create_campaign_budget_operation(
        _CUSTOMER_ID, "10", "STANDARD"
    )

    budget = operation.campaign_budget_operation.create
    self.assertEqual(budget.amount_micros, 10_000_000)
    self.assertEqual(budget.delivery_method.name, "STANDARD")

  def test_budget_operation_accepts_a_decimal_budget(self):
    # 50.35 * 1,000,000 is 50349999.99... in floating point, so it's rounded.
    operation = self.campaign_service.create_campaign_budget_operation(
        _CUSTOMER_ID, "50.35", "STANDARD"
    )

    budget = operation.campaign_budget_operation.create
    self.assertEqual(budget.amount_micros, 50_350_000)

  def test_budget_operation_rejects_a_budget_that_is_not_a_positive_number(
      self,
  ):
    for budget in ("", *_NOT_POSITIVE_NUMBERS):
      with self.subTest(budget=budget):
        with self.assertRaisesRegex(ValueError, "should be a positive number"):
          self.campaign_service.create_campaign_budget_operation(
              _CUSTOMER_ID, budget, "STANDARD"
          )


class CampaignRowTest(unittest.TestCase):

  def setUp(self):
    super().setUp()
    sheet_service = mock.Mock()
    sheet_service.get_sheet_values.return_value = [
        [_ACCOUNT_NAME, _CUSTOMER_ID]
    ]
    self.campaign_service = campaign_creation.CampaignService(
        mock.Mock(), sheet_service, _make_ads_client()
    )

  def test_row_without_dates_or_target_is_valid(self):
    result = self.campaign_service.process_campaign_data_and_create_campaigns(
        _make_row(target_cpa="", start_date="", end_date="")
    )

    self.assertEqual(result["error_log"], "")
    self.assertEqual(result["customer_id"], _CUSTOMER_ID)
    self.assertEqual(len(result["operations"]), 2)

  def test_row_cut_short_by_the_sheets_api_gets_a_clear_error(self):
    # The Sheets API leaves out the empty cells at the end of a row.
    short_row = _make_row()[: data_references.NewCampaigns.campaign_start_date]

    result = self.campaign_service.process_campaign_data_and_create_campaigns(
        short_row
    )

    self.assertIsNone(result["operations"])
    self.assertIn("EU political ads should be", result["error_log"])

  def test_unknown_account_gets_a_clear_error(self):
    result = self.campaign_service.process_campaign_data_and_create_campaigns(
        _make_row(customer_name="Unknown account")
    )

    self.assertIsNone(result["operations"])
    self.assertEqual(
        result["error_log"],
        "Account 'Unknown account' isn't in the CustomerList.",
    )

  def test_empty_account_name_gets_a_clear_error(self):
    result = self.campaign_service.process_campaign_data_and_create_campaigns(
        _make_row(customer_name="")
    )

    self.assertIsNone(result["operations"])
    self.assertEqual(result["error_log"], "Account Name can't be empty.")

  @mock.patch.object(campaign_creation.utils, "process_operations_and_errors")
  def test_skips_uploaded_rows_and_rows_without_names(self, mock_process):
    rows = [
        [],
        ["", "", "", "", "STANDARD", data_references.ApiStatus.paused],
        _make_row(upload_status=data_references.RowStatus.uploaded),
        _make_row(start_date="", end_date=""),
        _make_row()[: data_references.NewCampaigns.campaign_start_date],
    ]

    self.campaign_service.process_campaign_input_sheet(rows)

    processed = [call.args for call in mock_process.call_args_list]
    self.assertEqual([args[3] for args in processed], [3, 4])
    self.assertEqual(processed[0][2], "")
    self.assertIn("EU political ads should be", processed[1][2])


_NewCustomer = data_references.NewCustomerAcquisition
_CAMPAIGN = f"customers/{_CUSTOMER_ID}/campaigns/5"
_GOAL = f"customers/{_CUSTOMER_ID}/goals/7"


class NewCustomerGoalTest(unittest.TestCase):

  def setUp(self):
    super().setUp()
    self.sheet_service = mock.Mock()
    self.sheet_service.get_sheet_values.return_value = [
        [_ACCOUNT_NAME, _CUSTOMER_ID]
    ]
    self.ads_service = mock.Mock()
    response = mock.Mock()
    response.mutate_operation_responses = [
        mock.Mock(),
        mock.Mock(**{"campaign_result.resource_name": _CAMPAIGN}),
    ]
    self.ads_service.bulk_mutate.return_value = (response, None)
    self.ads_service.retrieve_new_customer_goal.return_value = _GOAL
    self.campaign_service = campaign_creation.CampaignService(
        self.ads_service, self.sheet_service, _make_ads_client()
    )

  def _check(self, value: str, bidding_strategy: str = "MaximizeConversions"):
    row = _make_row(
        bidding_strategy=bidding_strategy, new_customer_acquisition=value
    )
    return self.campaign_service.process_campaign_data_and_create_campaigns(row)

  def _row_status(self) -> tuple[str, str]:
    """Returns the (status, message) last written to the NewCampaigns row."""
    kwargs = self.sheet_service.variable_update_sheet_status.call_args.kwargs
    args = self.sheet_service.variable_update_sheet_status.call_args.args
    self.assertEqual(
        kwargs["message_col_id"], data_references.NewCampaigns.error_message
    )
    return args[3], kwargs["error_message"]

  def test_maps_each_value_to_the_google_ads_target_option(self):
    for value, expected in (
        ("", None),
        ("TARGET_ALL_EQUALLY", None),
        ("BID_HIGHER_FOR_NEW_CUSTOMER", "TARGET_ALL"),
        ("TARGET_NEW_CUSTOMER", "TARGET_SPECIFIC"),
        (" target new customer ", "TARGET_SPECIFIC"),
    ):
      with self.subTest(value=value):
        result = self._check(value, "MaximizeConversionValue")

        self.assertEqual(result["error_log"], "")
        self.assertEqual(result["new_customer_target_option"], expected)

  def test_new_customers_only_works_with_maximize_conversions(self):
    result = self._check(_NewCustomer.target_new_customer)

    self.assertEqual(result["error_log"], "")
    self.assertEqual(result["new_customer_target_option"], "TARGET_SPECIFIC")

  def test_rejects_an_unknown_value_before_sending_anything(self):
    result = self._check("NEW_ONLY")

    self.assertIsNone(result["operations"])
    self.assertIn(
        "NewCustomerAcquisition 'NEW_ONLY' isn't valid", result["error_log"]
    )

  def test_bid_higher_needs_maximize_conversion_value(self):
    result = self._check(_NewCustomer.bid_higher_for_new_customer)

    self.assertIsNone(result["operations"])
    self.assertEqual(
        result["error_log"],
        "BID_HIGHER_FOR_NEW_CUSTOMER needs the MaximizeConversionValue bidding"
        " strategy.",
    )

  def test_links_the_new_campaign_to_the_account_goal(self):
    self.campaign_service.process_campaign_input_sheet(
        [_make_row(new_customer_acquisition=_NewCustomer.target_new_customer)]
    )

    self.ads_service.link_new_customer_goal.assert_called_once_with(
        _CUSTOMER_ID, _CAMPAIGN, _GOAL, "TARGET_SPECIFIC"
    )
    self.assertEqual(
        self._row_status(), (data_references.RowStatus.uploaded, "")
    )

  def test_no_account_goal_gives_an_uploaded_row_with_a_note(self):
    self.ads_service.retrieve_new_customer_goal.return_value = None

    self.campaign_service.process_campaign_input_sheet(
        [_make_row(new_customer_acquisition=_NewCustomer.target_new_customer)]
    )

    self.ads_service.link_new_customer_goal.assert_not_called()
    status, message = self._row_status()
    self.assertEqual(status, data_references.RowStatus.uploaded)
    self.assertIn("has no customer acquisition goal", message)

  def test_a_rejected_link_gives_an_uploaded_row_with_the_reason(self):
    failure = error_types.GoogleAdsFailure(
        errors=[error_types.GoogleAdsError(message="Goal can't be used.")]
    )
    self.ads_service.link_new_customer_goal.side_effect = (
        errors.GoogleAdsException(None, None, failure, "request-1")
    )

    self.campaign_service.process_campaign_input_sheet(
        [_make_row(new_customer_acquisition=_NewCustomer.target_new_customer)]
    )

    status, message = self._row_status()
    self.assertEqual(status, data_references.RowStatus.uploaded)
    self.assertIn("Google Ads said: Goal can't be used.", message)

  def test_an_unexpected_goal_error_still_marks_the_row_uploaded(self):
    self.ads_service.retrieve_new_customer_goal.side_effect = RuntimeError()

    self.campaign_service.process_campaign_input_sheet(
        [_make_row(new_customer_acquisition=_NewCustomer.target_new_customer)]
    )

    status, message = self._row_status()
    self.assertEqual(status, data_references.RowStatus.uploaded)
    self.assertIn("unexpected error", message)

  def test_looks_up_the_account_goal_once_per_account(self):
    row = _make_row(new_customer_acquisition=_NewCustomer.target_new_customer)

    self.campaign_service.process_campaign_input_sheet([row, list(row)])

    self.ads_service.retrieve_new_customer_goal.assert_called_once_with(
        _CUSTOMER_ID
    )
    self.assertEqual(self.ads_service.link_new_customer_goal.call_count, 2)

  def test_failed_campaign_gets_an_error_and_no_goal(self):
    self.ads_service.bulk_mutate.return_value = (None, "Campaign failed.")

    self.campaign_service.process_campaign_input_sheet(
        [_make_row(new_customer_acquisition=_NewCustomer.target_new_customer)]
    )

    self.ads_service.retrieve_new_customer_goal.assert_not_called()
    self.assertEqual(
        self._row_status(),
        (data_references.RowStatus.error, "Campaign failed."),
    )

  def test_rows_without_a_goal_send_no_goal_request(self):
    self.campaign_service.process_campaign_input_sheet(
        [_make_row(new_customer_acquisition=_NewCustomer.target_all_equally)]
    )

    self.ads_service.bulk_mutate.assert_called_once()
    self.ads_service.retrieve_new_customer_goal.assert_not_called()
    self.ads_service.link_new_customer_goal.assert_not_called()


_LOGO_URL = "https://example.com/logo.png"


class BrandGuidelinesTest(unittest.TestCase):

  def setUp(self):
    super().setUp()
    sheet_service = mock.Mock()
    sheet_service.get_sheet_values.return_value = [
        [_ACCOUNT_NAME, _CUSTOMER_ID]
    ]
    ads_client = _make_ads_client()
    self.drive_service = mock.Mock()
    self.drive_service.download_asset_content.return_value = b"logo bytes"
    # A real AssetService builds real v26 asset operations; only the download
    # is fake.
    asset_service = asset_creation.AssetService(
        ads_client, mock.Mock(), sheet_service, self.drive_service
    )
    self.campaign_service = campaign_creation.CampaignService(
        mock.Mock(), sheet_service, ads_client, asset_service
    )
    self.field_types = ads_client.enums.AssetFieldTypeEnum

  def _process(self, **row_values):
    return self.campaign_service.process_campaign_data_and_create_campaigns(
        _make_row(**row_values)
    )

  def test_business_name_and_logo_turn_on_brand_guidelines(self):
    result = self._process(business_name="Test Shop", logo=_LOGO_URL)

    self.assertEqual(result["error_log"], "")
    budget, campaign, name, logo, name_link, logo_link = result["operations"]
    self.assertTrue(budget.campaign_budget_operation.create.resource_name)
    created = campaign.campaign_operation.create
    self.assertTrue(created.brand_guidelines_enabled)
    self.assertEqual(name.asset_operation.create.text_asset.text, "Test Shop")
    self.assertEqual(
        logo.asset_operation.create.image_asset.data, b"logo bytes"
    )
    self.drive_service.download_asset_content.assert_called_once_with(_LOGO_URL)
    for link, asset, field_type in (
        (name_link, name, self.field_types.BUSINESS_NAME),
        (logo_link, logo, self.field_types.LOGO),
    ):
      campaign_asset = link.campaign_asset_operation.create
      self.assertEqual(campaign_asset.campaign, created.resource_name)
      self.assertEqual(
          campaign_asset.asset, asset.asset_operation.create.resource_name
      )
      self.assertEqual(campaign_asset.field_type, field_type)

  def test_both_blank_keeps_brand_guidelines_off(self):
    for row_values in ({}, {"business_name": " ", "logo": ""}):
      with self.subTest(row_values=row_values):
        result = self._process(**row_values)

        self.assertEqual(result["error_log"], "")
        self.assertEqual(len(result["operations"]), 2)
        self.assertFalse(
            result["operations"][
                1
            ].campaign_operation.create.brand_guidelines_enabled
        )
    self.drive_service.download_asset_content.assert_not_called()

  def test_only_one_of_business_name_and_logo_is_an_error(self):
    for row_values in (
        {"business_name": "Test Shop"},
        {"logo": _LOGO_URL},
    ):
      with self.subTest(row_values=row_values):
        result = self._process(**row_values)

        self.assertIsNone(result["operations"])
        self.assertEqual(
            result["error_log"],
            "Fill in both Business Name and Logo to turn on brand guidelines,"
            " or leave both blank.",
        )
    self.drive_service.download_asset_content.assert_not_called()

  def test_a_logo_that_cannot_be_read_is_a_row_error(self):
    self.drive_service.download_asset_content.side_effect = ValueError(
        "gs://bucket/logo.png wasn't found."
    )

    result = self._process(
        business_name="Test Shop", logo="gs://bucket/logo.png"
    )

    self.assertIsNone(result["operations"])
    self.assertEqual(
        result["error_log"], "Logo: gs://bucket/logo.png wasn't found."
    )

  def test_a_logo_that_is_not_a_link_is_a_row_error(self):
    result = self._process(business_name="Test Shop", logo="logo.png")

    self.assertIsNone(result["operations"])
    self.assertIn(
        "Logo: Asset URL logo.png is not a valid URL", result["error_log"]
    )


if __name__ == "__main__":
  unittest.main()
