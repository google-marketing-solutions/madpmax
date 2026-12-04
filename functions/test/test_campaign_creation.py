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

import campaign_creation
import data_references
from google.ads.googleads import client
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
) -> list[str]:
  """Returns a valid NewCampaigns row (columns A to L) with the given values.

  Args:
    upload_status: Value of the upload status column.
    customer_name: Value of the account name column.
    campaign_name: Value of the campaign name column.
    target_cpa: Value of the Target CPA column.
    start_date: Value of the Start Date column.
    end_date: Value of the End Date column.
  """
  return [
      upload_status,
      customer_name,
      campaign_name,
      "10",
      "STANDARD",
      data_references.ApiStatus.paused,
      "MaximizeConversions",
      "",
      target_cpa,
      start_date,
      end_date,
      data_references.EuPoliticalAds.no,
  ]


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


if __name__ == "__main__":
  unittest.main()
