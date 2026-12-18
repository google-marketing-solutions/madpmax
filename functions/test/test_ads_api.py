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
"""Tests for ads_api."""

import unittest
from unittest import mock

import ads_api
from google.ads.googleads import client
from google.ads.googleads import errors
from google.ads.googleads.v26.enums.types import asset_link_status
from google.ads.googleads.v26.errors.types import campaign_error
from google.ads.googleads.v26.errors.types import database_error
from google.ads.googleads.v26.errors.types import errors as error_types
from google.ads.googleads.v26.errors.types import internal_error
from google.ads.googleads.v26.errors.types import quota_error
from google.ads.googleads.v26.resources.types import asset_group_asset as asset_group_asset_resource
from google.ads.googleads.v26.resources.types import campaign as campaign_resource
from google.auth import credentials
import grpc
import main

_CONCURRENT_MODIFICATION = error_types.ErrorCode(
    database_error=database_error.DatabaseErrorEnum.DatabaseError.CONCURRENT_MODIFICATION
)
_DUPLICATE_CAMPAIGN_NAME = error_types.ErrorCode(
    campaign_error=campaign_error.CampaignErrorEnum.CampaignError.DUPLICATE_CAMPAIGN_NAME
)


def _rejection(*codes: error_types.ErrorCode) -> errors.GoogleAdsException:
  """Returns the exception for a request that Google Ads rejected."""
  failure = error_types.GoogleAdsFailure(
      errors=[
          error_types.GoogleAdsError(error_code=code, message=f"Error {i}")
          for i, code in enumerate(codes)
      ]
  )
  return errors.GoogleAdsException(None, None, failure, "request-1")


class BrandGuidelinesLookupTest(unittest.TestCase):

  def setUp(self):
    super().setUp()
    self.ads_client = mock.Mock()
    self.search = self.ads_client.get_service.return_value.search
    self.ad_service = ads_api.AdService(self.ads_client)

  def _row(self, enabled: bool) -> mock.Mock:
    row = mock.Mock()
    row.campaign.brand_guidelines_enabled = enabled
    return row

  def test_returns_the_campaign_setting(self):
    for enabled in (True, False):
      with self.subTest(enabled=enabled):
        self.search.return_value = [self._row(enabled)]

        self.assertIs(
            self.ad_service.is_brand_guidelines_enabled("123", "456"), enabled
        )

    query = self.search.call_args.kwargs["query"]
    self.assertIn("campaign.brand_guidelines_enabled", query)
    self.assertIn("campaign.id = 456", query)
    self.assertEqual(self.search.call_args.kwargs["customer_id"], "123")

  def test_rejects_a_campaign_id_that_is_not_a_number(self):
    with self.assertRaisesRegex(ValueError, "isn't a number"):
      self.ad_service.is_brand_guidelines_enabled("123", "1 OR 1=1")

    self.search.assert_not_called()

  def test_raises_when_the_campaign_is_not_found(self):
    self.search.return_value = []

    with self.assertRaisesRegex(ValueError, "wasn't found in Google Ads"):
      self.ad_service.is_brand_guidelines_enabled("123", "456")


class NewCustomerGoalTest(unittest.TestCase):

  def setUp(self):
    super().setUp()
    # A real client builds real v26 request protos; only the services are fake.
    self.ads_client = client.GoogleAdsClient(
        credentials=credentials.AnonymousCredentials(),
        version=main._API_VERSIONAPI_VERSION,  # pylint: disable=protected-access
        use_proto_plus=True,
    )
    self.service = mock.Mock()
    patcher = mock.patch.object(
        self.ads_client, "get_service", return_value=self.service
    )
    patcher.start()
    self.addCleanup(patcher.stop)
    self.ad_service = ads_api.AdService(self.ads_client)

  def test_returns_the_account_goal(self):
    row = mock.Mock()
    row.goal.resource_name = "customers/123/goals/7"
    self.service.search.return_value = [row]

    self.assertEqual(
        self.ad_service.retrieve_new_customer_goal("123"),
        "customers/123/goals/7",
    )
    query = self.service.search.call_args.kwargs["query"]
    self.assertIn("goal.goal_type = 'NEW_CUSTOMER_ACQUISITION'", query)
    self.assertEqual(self.service.search.call_args.kwargs["customer_id"], "123")

  def test_returns_none_without_an_account_goal(self):
    self.service.search.return_value = []

    self.assertIsNone(self.ad_service.retrieve_new_customer_goal("123"))

  def test_links_the_campaign_with_the_target_option(self):
    modes = self.ads_client.enums.CustomerLifecycleOptimizationModeEnum
    for target_option, expected in (
        ("TARGET_ALL", modes.TARGET_ALL),
        ("TARGET_SPECIFIC", modes.TARGET_SPECIFIC),
    ):
      with self.subTest(target_option=target_option):
        self.ad_service.link_new_customer_goal(
            "123",
            "customers/123/campaigns/5",
            "customers/123/goals/7",
            target_option,
        )

        kwargs = self.service.mutate_campaign_goal_configs.call_args.kwargs
        self.assertEqual(kwargs["customer_id"], "123")
        goal_config = kwargs["operations"][0].create
        self.assertEqual(goal_config.campaign, "customers/123/campaigns/5")
        self.assertEqual(goal_config.goal, "customers/123/goals/7")
        self.assertEqual(
            goal_config.campaign_new_customer_acquisition_settings.target_option,
            expected,
        )

  @mock.patch.object(ads_api.time, "sleep", autospec=True)
  def test_sends_the_link_again_after_a_temporary_rejection(self, _):
    self.service.mutate_campaign_goal_configs.side_effect = [
        _rejection(_CONCURRENT_MODIFICATION),
        mock.Mock(),
    ]

    self.ad_service.link_new_customer_goal(
        "123",
        "customers/123/campaigns/5",
        "customers/123/goals/7",
        "TARGET_ALL",
    )

    self.assertEqual(self.service.mutate_campaign_goal_configs.call_count, 2)


@mock.patch.object(ads_api.time, "sleep", autospec=True)
class ImageUrlLookupTest(unittest.TestCase):

  def setUp(self):
    super().setUp()
    self.ads_client = mock.Mock()
    self.search = self.ads_client.get_service.return_value.search
    self.ad_service = ads_api.AdService(self.ads_client)

  def _row(self, link: str, url: str) -> mock.Mock:
    row = mock.Mock()
    row.asset_group_asset.resource_name = link
    row.asset.image_asset.full_size.url = url
    return row

  def test_returns_the_image_address_of_each_link(self, sleep):
    links = [
        "customers/123/assetGroupAssets/1~2~LOGO",
        "customers/123/assetGroupAssets/1~3~MARKETING_IMAGE",
    ]
    self.search.return_value = [
        self._row(links[0], "https://example.com/logo"),
        self._row(links[1], ""),
    ]

    urls = self.ad_service.retrieve_image_urls("123", links)

    self.assertEqual(urls, {links[0]: "https://example.com/logo"})
    query = self.search.call_args.kwargs["query"]
    self.assertIn("asset.image_asset.full_size.url", query)
    self.assertIn(f"IN ('{links[0]}', '{links[1]}')", query)
    self.assertEqual(self.search.call_args.kwargs["customer_id"], "123")
    sleep.assert_not_called()

  def test_sends_no_request_without_links(self, sleep):
    self.assertEqual(self.ad_service.retrieve_image_urls("123", []), {})

    self.search.assert_not_called()
    sleep.assert_not_called()

  def test_searches_again_after_a_temporary_rejection(self, sleep):
    link = "customers/123/assetGroupAssets/1~2~LOGO"
    self.search.side_effect = [
        _rejection(_CONCURRENT_MODIFICATION),
        [self._row(link, "https://example.com/logo")],
    ]

    urls = self.ad_service.retrieve_image_urls("123", [link])

    self.assertEqual(urls, {link: "https://example.com/logo"})
    self.assertEqual(self.search.call_count, 2)
    sleep.assert_called_once()


@mock.patch.object(ads_api.time, "sleep", autospec=True)
class BulkMutateRetryTest(unittest.TestCase):

  def setUp(self):
    super().setUp()
    self.ads_client = mock.Mock()
    self.mutate = self.ads_client.get_service.return_value.mutate
    self.ad_service = ads_api.AdService(self.ads_client)

  def test_sends_the_request_again_after_a_temporary_rejection(self, sleep):
    temporary_codes = (
        _CONCURRENT_MODIFICATION,
        error_types.ErrorCode(
            internal_error=internal_error.InternalErrorEnum.InternalError.INTERNAL_ERROR
        ),
        error_types.ErrorCode(
            internal_error=internal_error.InternalErrorEnum.InternalError.TRANSIENT_ERROR
        ),
        error_types.ErrorCode(
            quota_error=quota_error.QuotaErrorEnum.QuotaError.RESOURCE_TEMPORARILY_EXHAUSTED
        ),
    )
    for code in temporary_codes:
      with self.subTest(code=code):
        self.mutate.reset_mock()
        sleep.reset_mock()
        response = mock.Mock()
        self.mutate.side_effect = [_rejection(code), response]

        result = self.ad_service.bulk_mutate([], "123", True)

        self.assertEqual(result, (response, None))
        self.assertEqual(self.mutate.call_count, 2)
        sleep.assert_called_once()

  def test_does_not_send_the_request_again_after_a_lasting_rejection(
      self, sleep
  ):
    lasting_rejections = {
        "lasting error": _rejection(_DUPLICATE_CAMPAIGN_NAME),
        "temporary and lasting errors": _rejection(
            _CONCURRENT_MODIFICATION, _DUPLICATE_CAMPAIGN_NAME
        ),
        "deadline exceeded": _rejection(
            error_types.ErrorCode(
                internal_error=internal_error.InternalErrorEnum.InternalError.DEADLINE_EXCEEDED
            )
        ),
        "daily quota": _rejection(
            error_types.ErrorCode(
                quota_error=quota_error.QuotaErrorEnum.QuotaError.RESOURCE_EXHAUSTED
            )
        ),
        "no error details": _rejection(),
    }
    for name, rejection in lasting_rejections.items():
      with self.subTest(name):
        self.mutate.reset_mock()
        self.mutate.side_effect = [rejection, mock.Mock()]

        response, error_message = self.ad_service.bulk_mutate([], "123")

        self.assertIsNone(response)
        self.assertIn('Request with ID "request-1" failed', error_message)
        self.mutate.assert_called_once()
    sleep.assert_not_called()

  def test_gives_up_after_three_attempts(self, sleep):
    self.mutate.side_effect = [
        _rejection(_CONCURRENT_MODIFICATION) for _ in range(3)
    ]

    response, error_message = self.ad_service.bulk_mutate([], "123")

    self.assertIsNone(response)
    self.assertIn('Error message: "Error 0".', error_message)
    self.assertEqual(self.mutate.call_count, 3)
    first_wait, second_wait = (call.args[0] for call in sleep.call_args_list)
    self.assertTrue(1 <= first_wait <= 1.5, first_wait)
    self.assertTrue(2 <= second_wait <= 2.5, second_wait)

  def test_does_not_send_the_request_again_after_a_timeout(self, sleep):
    self.mutate.side_effect = grpc.RpcError("Deadline Exceeded")

    with self.assertRaises(grpc.RpcError):
      self.ad_service.bulk_mutate([], "123")

    self.mutate.assert_called_once()
    sleep.assert_not_called()

  def test_sends_the_same_request_on_every_attempt(self, sleep):
    del sleep  # Unused.
    self.mutate.side_effect = [_rejection(_CONCURRENT_MODIFICATION), None]

    self.ad_service.bulk_mutate(["operation"], "123", True)

    first_request, second_request = (
        call.kwargs["request"] for call in self.mutate.call_args_list
    )
    self.assertIs(first_request, second_request)
    self.assertEqual(first_request.mutate_operations, ["operation"])
    self.assertIs(first_request.partial_failure, True)


class RetrieveAllAssetsTest(unittest.TestCase):

  def test_skips_removed_asset_group_assets(self):
    ads_client = mock.Mock()
    search = ads_client.get_service.return_value.search

    ads_api.AdService(ads_client).retrieve_all_assets("123")

    search.assert_called_once()
    query = search.call_args.kwargs["query"]
    self.assertIn("asset_group_asset.status != 'REMOVED'", query)
    self.assertEqual(search.call_args.kwargs["customer_id"], "123")

  def test_asset_group_asset_status_and_removed_exist_in_the_api(self):
    self.assertIn(
        "status", asset_group_asset_resource.AssetGroupAsset.meta.fields
    )
    self.assertTrue(
        hasattr(
            asset_link_status.AssetLinkStatusEnum.AssetLinkStatus, "REMOVED"
        )
    )


class RetrieveAllCampaignsTest(unittest.TestCase):

  def test_reads_brand_guidelines_in_the_same_query(self):
    ads_client = mock.Mock()
    search = ads_client.get_service.return_value.search

    ads_api.AdService(ads_client).retrieve_all_campaigns("123")

    search.assert_called_once()
    query = search.call_args.kwargs["query"]
    self.assertIn("campaign.brand_guidelines_enabled", query)
    self.assertEqual(search.call_args.kwargs["customer_id"], "123")

  def test_brand_guidelines_field_exists_in_the_api(self):
    self.assertIn(
        "brand_guidelines_enabled", campaign_resource.Campaign.meta.fields
    )


if __name__ == "__main__":
  unittest.main()
