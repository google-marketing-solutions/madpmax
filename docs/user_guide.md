# MadPMax User Guide: Scale Your PMAX Campaigns

## Understanding pMax Execute Functions

Find the pMax execute button in the spreadsheet menu.

* **Refresh Spreadsheet**:
  * **Refresh All Sheets**: Imports all of your current information from Google Ads.
  * **Refresh Individual Tabs**: Update specific tabs (CustomerList, CampaignList, AssetGroupList) separately.
* **Upload to Google Ads**:
  * Uploads all new entries and re-tries any errors. Send any new campaigns, asset groups, or assets you've created in the sheet to Google Ads.

## Setting Up New Campaigns, Asset Groups, and Assets
> Note: You can create multiple campaigns, asset groups, and assets in bulk, before using the  “Upload to Google Ads” button.

Follow these steps for each component:

  **New Campaigns (NewCampaigns tab)**:
  1. Select the Google Ads account from the dropdown.
  2. Fill in the campaign details (name, budget, etc.).
  3. Click "Upload to Google Ads"

**New Asset Groups (NewAssetGroup tab)**:
 1. Select the account and campaign.
  Note: Pay attention to the minimum requirements for new asset groups (check column B).
  Note: If the campaign uses brand guidelines, its business name and logos are set on the campaign in Google Ads. Mad PMax then leaves out the Business Name, Logo, More Logos and Landscape Logos columns, and you can leave them blank even if column B says they're missing.
 1. Enter the asset group details.
 2. Optionally, add more assets in the same row, so the asset group is complete from the start:
    * Up to 15 headlines, 5 descriptions and 5 long headlines (Headline 4 to 15, Description 3 to 5, Long Headline 2 to 5).
    * More marketing images, more square images, portrait images, more logos, landscape logos and YouTube videos. Put one link per line in these cells.
    * Google Ads allows at most 20 images in total (marketing, square and portrait together), 5 logos in total (logo, more logos and landscape logos together) and 15 YouTube videos per asset group.
    * A call to action, like "Learn more" or "Shop now". Leave it blank to let Google Ads choose.
 3. Click "Upload to Google Ads"

  The asset group and all its assets are created together, or not at all. If something in the row is wrong, nothing is created and the error is shown in the last column of the row.

**Assets (Assets tab)**:
 1. Select the account, campaign, and asset group.
 2. Choose the asset type (Text, Image, YouTube video, etc.).
 3. Enter the required information (Text, URLs, Call-to-action types).
 4. Click "Upload to Google Ads"
**Sitelinks**:
 1. Set up sitelinks using the same process as assets.

### Important Notes
* **Mandatory Fields**: The CustomerList tab must have at least one entry for campaigns to be created.
* **Minimum Requirements**: Be sure to meet the minimum requirements for asset groups (indicated in column B of the NewAssetGroup tab).
* **Errors**: Check the status column and the end of the row for error messages if an upload fails.
* **Do Not Modify**: Avoid modifying columns A and B, as well as the first five rows of each tab.

### Additional Tips
* Use the spreadsheet functions (drag down, copy/paste) for efficient data entry.
* For Image and YouTube assets, provide publicly accessible URLs (ideally from a CDN).
