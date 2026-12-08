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


if __name__ == "__main__":
  unittest.main()
