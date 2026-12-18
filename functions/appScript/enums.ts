/**
 * Copyright 2024 Google LLC
 *
 * Licensed under the Apache License, Version 2.0 (the "License");
 * you may not use this file except in compliance with the License.
 * You may obtain a copy of the License at
 *
 *       http://www.apache.org/licenses/LICENSE-2.0
 *
 * Unless required by applicable law or agreed to in writing, software
 * distributed under the License is distributed on an "AS IS" BASIS,
 * WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
 * See the License for the specific language governing permissions and
 * limitations under the License.
 */

/**
 * Sheetnames as in the master spreadsheet.
 * @enum {string}
 */
const SHEET_NAMES = {
  CUSTOMERS: 'CustomerList',
  CAMPAIGNS: 'CampaignList',
  ASSET_GROUPS: 'AssetGroupList',
  ASSETS: 'Assets',
  SITELINKS: 'Sitelinks',
  NEW_CAMPAIGNS: 'NewCampaigns',
  NEW_ASSET_GROUPS: 'NewAssetGroups',
};

/**
 * Minimum asset requirements per pmax asset group.
 * @enum {number}
 */
const REQUIRED_ASSETS = {
  HEADLINES: 3,
  LONG_HEADLINES: 1,
  DESCRIPTIONS: 2,
  BUSINESS_NAME: 1,
  MARKETING_IMAGE: 1,
  SQUARE_IMAGE: 1,
  LOGO: 1,
};

/**
 * Column mapping for the NewAssetGroups sheet.
 *
 * Only the columns that the Apps Script reads are listed. Headlines 4 to 15,
 * descriptions 3 to 5, long headlines 2 to 5 and call to action are optional
 * and sit between these columns. The cells for more images, logos and videos
 * can hold one link per line. The error message is the last column (AU).
 * @enum {number}
 */
const NEW_ASSET_GROUPS = {
  STATUS: 0,
  ASSET_CHECK: 1,
  ACCOUNT_NAME: 2,
  CAMPAIGN_NAME: 3,
  ASSET_GROUP_NAME: 4,
  ASSET_GROUP_STATUS: 5,
  FINAL_URL: 6,
  MOBILE_URL: 7,
  PATH1: 8,
  PATH2: 9,
  HEADLINE1: 10,
  HEADLINE2: 11,
  HEADLINE3: 12,
  DESCRIPTION1: 25,
  DESCRIPTION2: 26,
  LONG_HEADLINE: 30,
  BUSINESS_NAME: 35,
  MARKETING_IMAGE: 36,
  MORE_MARKETING_IMAGES: 37,
  SQUARE_IMAGE: 38,
  MORE_SQUARE_IMAGES: 39,
  PORTRAIT_IMAGES: 40,
  LOGO: 41,
  MORE_LOGOS: 42,
  LANDSCAPE_LOGOS: 43,
  YOUTUBE_VIDEOS: 44
};

/**
 * Most assets of a kind that one asset group can have in Google Ads. Images
 * (marketing, square and portrait) share one limit, and so do logos (square
 * and landscape).
 * @enum {number}
 */
const MAX_ASSETS = {
  IMAGES: 20,
  LOGOS: 5,
  YOUTUBE_VIDEOS: 15
};

/**
 * Column mapping for the NewCampaigns sheet.
 *
 * Columns D to L hold the budget, status, bidding and date settings. Filling
 * in both the business name and the logo turns on brand guidelines for the
 * new campaign.
 * @enum {number}
 */
const NEW_CAMPAIGNS = {
  STATUS: 0,
  ACCOUNT_NAME: 1,
  CAMPAIGN_NAME: 2,
  NEW_CUSTOMER_ACQUISITION: 12,
  BUSINESS_NAME: 13,
  LOGO: 14,
  ERROR_MESSAGE: 15
};

/**
 * Values for the NewCustomerAcquisition column of the NewCampaigns sheet. A
 * blank cell means TARGET_ALL_EQUALLY.
 * @const {!Array<string>}
 */
const NEW_CUSTOMER_ACQUISITION_GOALS = [
  'TARGET_ALL_EQUALLY',
  'BID_HIGHER_FOR_NEW_CUSTOMER',
  'TARGET_NEW_CUSTOMER'
];

/**
 * Column mapping for the Assets sheet.
 * @enum {number}
 */
const ASSETS = {
  STATUS: 0,
  DELETE_OPTION: 1,
  ACCOUNT_NAME: 2,
  CAMPAIGN_NAME: 3,
  ASSET_GROUP_NAME: 4,
  TYPE: 5
};

/**
 * Assets tab types that a campaign with brand guidelines doesn't accept on
 * its asset groups, because they belong to the campaign.
 * @const {!Array<string>}
 */
const CAMPAIGN_BRAND_ASSET_TYPES = ['BUSINESS_NAME', 'LOGO', 'LANDSCAPE_LOGO'];

/**
 * Column mapping for the Sitelinks sheet.
 * @enum {number}
 */
const SITELINKS = {
  STATUS: 0,
  DELETE_OPTION: 1,
  ACCOUNT_NAME: 2,
  CAMPAIGN_NAME: 3,
  LINK_TEXT: 4
};

/**
 * Column mapping for the AssetGroupList sheet.
 * @enum {number}
 */
const ASSET_GROUP_LIST = {
  CUSTOMER_NAME: 0,
  CUSTOMER_ID: 1,
  CAMPAIGN_NAME: 2,
  CAMPAIGN_ID: 3,
  ASSET_GROUP_NAME: 4,
  ASSET_GROUP_ID: 5
};

/**
 * Column mapping for the CampaignList sheet.
 * @enum {number}
 */
const CAMPAIGN_LIST = {
  CUSTOMER_NAME: 0,
  CUSTOMER_ID: 1,
  CAMPAIGN_NAME: 2,
  CAMPAIGN_ID: 3,
  BRAND_GUIDELINES: 4
};

/**
 * Column mapping for the CustomerList sheet.
 * @enum {number}
 */
const CUSTOMER_LIST = {
  CUSTOMER_NAME: 0,
  CUSTOMER_ID: 1
};

/**
 * Row Status codes as in the master spreadsheet.
 * @enum {string}
 */
const ROW_STATUS = {
  UPLOADED: 'UPLOADED',
  ERROR: 'ERROR',
  DELETED: 'DELETED'
}

/**
 * Asset Types for pMAx as in the master spreadsheet.
 * @enum {string}
 */
const ASSET_TYPES = {
  HEADLINE: 'HEADLINE',
  LONG_HEADLINE: 'LONG_HEADLINE',
  DESCRIPTION: 'DESCRIPTION',
  BUSINESS: 'BUSINESS',
  IMAGE: 'IMAGE',
  SQUARE_IMAGE: 'SQUARE_IMAGE',
  LOGO: 'LOGO'
}
