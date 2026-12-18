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
"""Module containing all data mappings.

Mad pMax works with a spreadsheet as data source, when changes are made to the
spreadsheet template, or sheetnames, they need to be updated here.
"""
import dataclasses
import enum


@dataclasses.dataclass()
class ConfigFile:
  """Instance with mapping of the config file.

  Attributes:
    use_proto_plus: Whether or not to use proto-plus messages.
    client_id: OAuth cleint id.
    client_secret: OAuth secret.
    refresh_token: Refresh token for Google Ads API access.
    login_customer_id: Google Ads customer id of MCC level.
    customer_id_inclusion_list: String representation of list of Google Ads
          customer ids.
    spreadsheet_id: Id of spreadsheet to work with. Consist of numbers and
        letters. Eg take form the link to your template spreadsheet
        https://docs.google.com/spreadsheets/d/{spreadsheet_id}
    developer_token: Optional, and blank by default. Google Ads API access now
        comes from the Google Cloud project that owns the OAuth client, so the
        developer token is no longer needed. A blank token isn't sent.
    access_token: Optional, and blank by default. Without it, a fresh access
        token is fetched with the refresh token.
  """

  use_proto_plus: bool
  client_id: str
  client_secret: str
  refresh_token: str
  login_customer_id: int
  customer_id_inclusion_list: str
  spreadsheet_id: str
  developer_token: str = ""
  access_token: str = ""


@dataclasses.dataclass(frozen=True)
class SheetNames:
  """A mapping of the sheetnames in input spreadsheet.

  Mad pMax relies on sheetnames to collect the input data, send it to the API
  and write status back to the sheet. This enum ensures a correct mapping to
  sheetnames, maintained from one single place.

  Atrributes:
    customers: Sheetname in spreadsheet containing customer details.
    campaigns: Sheetname in spreadsheet containing campaign details.
    new_campaigns: Sheetname in spreadsheet containing campaign input.
    asset_groups: Sheetname in spreadsheet containing asset group details.
    new_asset_groups: Sheetname in spreadsheet containing campaign input.
    sitelinks: Sheetname in spreadsheet containing sitelinks details and input.
    assets: Sheetname in spreadsheet containing assets details and input.
  """
  customers: str = "CustomerList"
  campaigns: str = "CampaignList"
  new_campaigns: str = "NewCampaigns"
  asset_groups: str = "AssetGroupList"
  new_asset_groups: str = "NewAssetGroups"
  sitelinks: str = "Sitelinks"
  assets: str = "Assets"


@dataclasses.dataclass(frozen=True)
class SheetRanges:
  """A mapping of the sheet ranges in input spreadsheet.

  Mad pMax relies on ranges on the sheet to collect the input data, send it to
  the API and write status back to the sheet. This enum ensures a correct column
  reference, maintained from one single place.

  Atrributes:
    customers: Range in spreadsheet containing customer details.
    campaigns: Range in spreadsheet containing campaign details.
    new_campaigns: Range in spreadsheet containing campaign input.
    asset_groups: Range in spreadsheet containing asset group details.
    new_asset_groups: Range in spreadsheet containing campaign input.
    sitelinks: Range in spreadsheet containing sitelinks details and input.
    assets: Range in spreadsheet containing assets details and input.
  """
  customers: str = "A6:B"
  campaigns: str = "A6:E"
  new_campaigns: str = "A6:O"
  asset_groups: str = "A6:F"
  new_asset_groups: str = "A6:AU"
  sitelinks: str = "A6:J"
  assets: str = "A6:L"


@dataclasses.dataclass(frozen=True)
class NewCampaigns:
  """Column map for newCampaigns sheet.

  Spreadsheet API returns a list of lists when retrieving data from a sheet.
  Column ids are needed to read and write the correct data  fields from the
  sheet. This class provides a mapping from column names to column ids. In case
  the sheet get's edited the tool can be updated from this single place.

  Atrributes:
    campaign_upload_status: Column reference with the upload status.
    customer_name: Column reference with the customer name.
    campaign_name: Column reference with the campaign name.
    campaign_budget: Column reference with the campaign budget.
    budget_delivery_method: Column reference with the budget delivery method.
    campaign_status: Column reference with the campaign status.
    bidding_strategy: Column reference with the bidding strategy.
    campaign_target_roas: Column reference with the target roas goal.
    campaign_target_cpa: Column reference with the target cpa goal.
    campaign_start_date: Column reference with the start date of the campaign.
    campaign_end_date: Column reference with the end date of the campaign.
    eu_political_ads: Column reference with the EU political ads declaration.
    new_customer_acquisition: Column reference with the optional new-customer
      goal mode (see NewCustomerAcquisition).
    business_name: Column reference with the optional business name for
      brand guidelines.
    logo: Column reference with the optional logo link for brand guidelines.
    error_message: Column reference with the error message.
  """

  campaign_upload_status: int = 0
  customer_name: int = 1
  campaign_name: int = 2
  campaign_budget: int = 3
  budget_delivery_method: int = 4
  campaign_status: int = 5
  bidding_strategy: int = 6
  campaign_target_roas: int = 7
  campaign_target_cpa: int = 8
  campaign_start_date: int = 9
  campaign_end_date: int = 10
  eu_political_ads: int = 11
  new_customer_acquisition: int = 12
  business_name: int = 13
  logo: int = 14
  error_message: int = 15


@dataclasses.dataclass(frozen=True)
class CustomerList:
  """Column map for customerList sheet.

  Spreadsheet API returns a list of lists when retrieving data from a sheet.
  Column ids are needed to read and write the correct data  fields from the
  sheet. This class provides a mapping from column names to column ids. In case
  the sheet get's edited the tool can be updated from this single place.

  Atrributes:
    customer_name: Column ID for customer name in the CustomerList sheet.
    customer_id: Column ID for customer id in the CustomerList sheet.
  """
  customer_name: int = 0
  customer_id: int = 1


@dataclasses.dataclass(frozen=True)
class CampaignList:
  """Column map for campaignList sheet.

  Spreadsheet API returns a list of lists when retrieving data from a sheet.
  Column ids are needed to read and write the correct data  fields from the
  sheet. This class provides a mapping from column names to column ids. In case
  the sheet get's edited the tool can be updated from this single place.

  Atrributes:
    customer_name: Column ID for customer name in the CustomerList sheet.
    customer_id: Column ID for customer id in the CustomerList sheet.
    campaign_name: Column ID for customer name in the CustomerList sheet.
    campaign_id: Column ID for customer id in the CustomerList sheet.
    brand_guidelines: Column ID for whether the campaign has brand guidelines
      switched on ("Yes" or "No", see BrandGuidelines).
  """

  customer_name: int = 0
  customer_id: int = 1
  campaign_name: int = 2
  campaign_id: int = 3
  brand_guidelines: int = 4


@dataclasses.dataclass(frozen=True)
class BrandGuidelines:
  """Values of the Brand Guidelines column in the CampaignList sheet.

  Atrributes:
    enabled: The campaign has brand guidelines switched on.
    disabled: The campaign doesn't have brand guidelines switched on.
  """

  enabled: str = "Yes"
  disabled: str = "No"


@dataclasses.dataclass(frozen=True)
class RowStatus:
  """Map for the status of a sheet row.

  The status can be "UPLOADED", "ERROR", or "DELETED", depending on the
  API request status for the input row.

  Atrributes:
    uploaded: Successfully uploaded to Google Ads.
    error: Error occured during processing.
    deleted: Successfully deleted from Google Ads.
  """

  uploaded: str = "UPLOADED"
  error: str = "ERROR"
  deleted: str = "DELETED"


@dataclasses.dataclass(frozen=True)
class ApiStatus:
  """Map for the status of an item e.g. campaign in Google Ads.

  The status can be either set to "ENABLED" or "PAUSED".

  Atrributes:
    paused: Google Ads entity is paused from serving impressions.
    enabled: Google Ads entity is enabled to serve impressions.
  """
  paused: str = "PAUSED"
  enabled: str = "ENABLED"


@dataclasses.dataclass(frozen=True)
class EuPoliticalAds:
  """Map for the eu political ads policy flag of an campaign.

  The status can be either set to "CONTAINS_EU_POLITICAL_ADVERTISING" or 
  "DOES_NOT_CONTAIN_EU_POLITICAL_ADVERTISING".

  Atrributes:
    yes: Campaign contains EU political ads.
    no: Campaign does not contain EU political ads.
  """
  yes: str = "CONTAINS_EU_POLITICAL_ADVERTISING"
  no: str = "DOES_NOT_CONTAIN_EU_POLITICAL_ADVERTISING"


@dataclasses.dataclass(frozen=True)
class NewCustomerAcquisition:
  """Values of the NewCustomerAcquisition column on the NewCampaigns sheet.

  The Sheet keeps these names because they say what each mode does. Google Ads
  API v26 sets the mode as the target option of the campaign's link to the
  account's new customer acquisition goal, where TARGET_ALL means "bid higher
  for new customers" (not "all customers equally").

  Atrributes:
    target_all_equally: No new-customer goal on the campaign (the default, also
      used when the cell is blank).
    bid_higher_for_new_customer: Bid higher for new customers than for existing
      customers. Google Ads target option TARGET_ALL.
    target_new_customer: Only bid for new customers. Google Ads target option
      TARGET_SPECIFIC.
  """

  target_all_equally: str = "TARGET_ALL_EQUALLY"
  bid_higher_for_new_customer: str = "BID_HIGHER_FOR_NEW_CUSTOMER"
  target_new_customer: str = "TARGET_NEW_CUSTOMER"


@dataclasses.dataclass(frozen=True)
class Assets:
  """Map for the columns of Assets sheet.

  Spreadsheet API returns a list of lists when retrieving data from a sheet.
  Column ids are needed to read and write the correct data  fields from the
  sheet. This class provides a mapping from column names to column ids. In case
  the sheet get's edited the tool can be updated from this single place.

  Atrributes:
    status: Column reference with the upload status.
    delete_asset: Column reference for the delete option.
    customer_name: Column reference with the customer name.
    campaign_name: Column reference with the campaign name.
    asset_group_name: Column reference with the asset group name.
    type: Column reference with the type.
    asset_text: Column reference with the asset text.
    asset_call_to_action: Column reference with the call to action for the
        asset.
    asset_url: Column reference with the asset url.
    asset_thumbnail: Column reference with the asset thumbnail.
    error_message: Column reference with the error message.
    asset_group_asset: Column reference with the asset group asset.
  """

  status: int = 0
  delete_asset: int = 1
  customer_name: int = 2
  campaign_name: int = 3
  asset_group_name: int = 4
  type: int = 5
  asset_text: int = 6
  asset_call_to_action: int = 7
  asset_url: int = 8
  asset_thumbnail: int = 9
  error_message: int = 10
  asset_group_asset: int = 11


@dataclasses.dataclass(frozen=True)
class AssetTypes:
  """A mapping of the asset type input spreadsheet.

  Mad pMax asset creation requires specific asset types. This enum ensures a 
  correct mapping to asset types, maintained from one single place.

  Atrributes:
    marketing_image: Asset type for marketing image.
    square_image: Asset type for square image.
    portrait_marketing_image: Asset type for portrait marketing image.
    square_logo: Asset type for square logo.
    landscape_logo: Asset type for landscape logo.
    youtube_video: Asset type for youtube video.
    headline: Asset type for headline.
    description: Asset type for description.
    long_headline: Asset type for long headline.
    business_name: Asset type for business name.
    call_to_action: Asset type for call to action.
    sitelink: Asset type for sitelink.
  """
  marketing_image: str = "MARKETING_IMAGE"
  square_image: str = "SQUARE_MARKETING_IMAGE"
  portrait_marketing_image: str = "PORTRAIT_MARKETING_IMAGE"
  square_logo: str = "LOGO"
  landscape_logo: str = "LANDSCAPE_LOGO"
  youtube_video: str = "YOUTUBE_VIDEO"
  headline: str = "HEADLINE"
  description: str = "DESCRIPTION"
  long_headline: str = "LONG_HEADLINE"
  business_name: str = "BUSINESS_NAME"
  call_to_action: str = "CALL_TO_ACTION_SELECTION"
  sitelink: str = "SITELINK"


@dataclasses.dataclass(frozen=True)
class AssetGroupList:
  """Map for the columns of AssetGroupList sheet.

  Spreadsheet API returns a list of lists when retrieving data from a sheet.
  Column ids are needed to read and write the correct data  fields from the
  sheet. This class provides a mapping from column names to column ids. In case
  the sheet get's edited the tool can be updated from this single place.

  Atrributes:
    customer_name: Column reference with the customer name.
    customer_id: Column reference with the customer id.
    campaign_name: Column reference with the campaign name.
    camapign_id: Column reference with the camapign id.
    asset_group_name: Column reference with the asset group name.
    asset_group_id: Column reference with the asset group id.
  """
  customer_name: int = 0
  customer_id: int = 1
  campaign_name: int = 2
  camapign_id: int = 3
  asset_group_name: int = 4
  asset_group_id: int = 5


@dataclasses.dataclass(frozen=True)
class Sitelinks:
  """Column map for Sitelinks sheet.

  Spreadsheet API returns a list of lists when retrieving data from a sheet.
  Column ids are needed to read and write the correct data  fields from the
  sheet. This class provides a mapping from column names to column ids. In case
  the sheet get's edited the tool can be updated from this single place.

  Atrributes:
    upload_status: Column reference with the upload status.
    delete_sitelink: Column reference with the delete status.
    customer_name: Column reference with the customer name.
    campaign_name: Column reference with the campaign name.
    link_text: Column reference with the link text.
    final_urls: Column reference with the final urls.
    description1: Column reference with the description 1.
    description2: Column reference with the description 2.
    error_message: Column reference with the error message.
    sitelink_resource: Column reference with the GA resource name.
  """
  upload_status: int = 0
  delete_sitelink: int = 1
  customer_name: int = 2
  campaign_name: int = 3
  link_text: int = 4
  final_urls: int = 5
  description1: int = 6
  description2: int = 7
  error_message: int = 8
  sitelink_resource: int = 9


class newAssetGroupsColumnMap(enum.IntEnum):
  """Column map for new Asset Group Column Map sheet.

  Spreadsheet API returns a list of lists when retrieving data from a sheet.
  Column ids are needed to read and write the correct data fields from the
  sheet. This class provides a mapping from column names to column ids. In case
  the sheet get's edited the tool can be updated from this single place.

  Atrributes:
    status: Column reference with the upload status.
    asset_check: Column reference for the asset check.
    customer_name: Column reference with the customer name.
    campaign_name: Column reference with the campaign name.
    asset_group_name: Column reference with the asset group name.
    asset_group_status: Column reference with the asset group status.
    final_url: Column reference for the final URL for the asset group creation.
    mobile_url: Column reference for the mobile URL for the asset group creation.
    path1: Column reference for the first path.
    path2: Column reference for the second path.
    headline1 to headline15: Column references for the headlines. Headlines 1
      to 3 are required.
    description1 to description5: Column references for the descriptions.
      Descriptions 1 and 2 are required.
    long_headline to long_headline5: Column references for the long
      headlines. The first one is required.
    business_name: Column reference for the business name.
    marketing_image: Column reference for the marketing image.
    more_marketing_images: Column reference for more marketing images, one
      link per line.
    square_marketing_image: Column reference for the square marketing image.
    more_square_marketing_images: Column reference for more square marketing
      images, one link per line.
    portrait_marketing_images: Column reference for the portrait marketing
      images, one link per line.
    logo: Column reference for the logo.
    more_logos: Column reference for more logos, one link per line.
    landscape_logos: Column reference for the landscape logos, one link per
      line.
    youtube_videos: Column reference for the YouTube videos, one link per
      line.
    call_to_action: Column reference for the call to action.
    message: Column reference for the message.
  """

  STATUS = 0
  ASSET_CHECK = 1
  CUSTOMER_NAME = 2
  CAMPAIGN_NAME = 3
  ASSET_GROUP_NAME = 4
  ASSET_GROUP_STATUS = 5
  FINAL_URL = 6
  MOBILE_URL = 7
  PATH1 = 8
  PATH2 = 9
  HEADLINE1 = 10
  HEADLINE2 = 11
  HEADLINE3 = 12
  HEADLINE4 = 13
  HEADLINE5 = 14
  HEADLINE6 = 15
  HEADLINE7 = 16
  HEADLINE8 = 17
  HEADLINE9 = 18
  HEADLINE10 = 19
  HEADLINE11 = 20
  HEADLINE12 = 21
  HEADLINE13 = 22
  HEADLINE14 = 23
  HEADLINE15 = 24
  DESCRIPTION1 = 25
  DESCRIPTION2 = 26
  DESCRIPTION3 = 27
  DESCRIPTION4 = 28
  DESCRIPTION5 = 29
  LONG_HEADLINE = 30
  LONG_HEADLINE2 = 31
  LONG_HEADLINE3 = 32
  LONG_HEADLINE4 = 33
  LONG_HEADLINE5 = 34
  BUSINESS_NAME = 35
  MARKETING_IMAGE = 36
  MORE_MARKETING_IMAGES = 37
  SQUARE_MARKETING_IMAGE = 38
  MORE_SQUARE_MARKETING_IMAGES = 39
  PORTRAIT_MARKETING_IMAGES = 40
  LOGO = 41
  MORE_LOGOS = 42
  LANDSCAPE_LOGOS = 43
  YOUTUBE_VIDEOS = 44
  CALL_TO_ACTION = 45
  MESSAGE = 46
