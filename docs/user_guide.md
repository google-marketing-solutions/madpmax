# MadPMax User Guide: Scale Your PMAX Campaigns

## Understanding pMax Execute Functions

Find the pMax execute button in the spreadsheet menu.

* **Refresh Spreadsheet**:
  * **Refresh All Sheets**: Imports all of your current information from Google Ads.
  * **Refresh Individual Tabs**: Update specific tabs (CustomerList, CampaignList, AssetGroupList) separately.
* **Upload to Google Ads**:
  * Uploads all new entries and re-tries any errors. Send any new campaigns, asset groups, or assets you've created in the sheet to Google Ads.
* **Delete Assets**:
  * Deletes `UPLOADED` rows on the Assets tab whose **Delete Asset** box (column B) is ticked. Deleted rows stay in the sheet with status `DELETED` and their box cleared, and are skipped on future uploads and refreshes. Rows that can't be deleted stay `UPLOADED` with the error in the Error Message column.
  * Note: On older copies of the sheet, add `DELETED` to the **Status** column (column A) dropdown under **Data → Data validation** so it appears in its own color without an invalid-value warning.

## Setting Up New Campaigns, Asset Groups, and Assets
> Note: You can create multiple campaigns, asset groups, and assets in bulk, before using the  “Upload to Google Ads” button.

Follow these steps for each component:

  **New Campaigns (NewCampaigns tab)**:
  1. Select the Google Ads account from the dropdown.
  2. Fill in the campaign details (name, budget, etc.).
  3. Optionally, choose a new-customer goal in the NewCustomerAcquisition column:
     * Blank or `TARGET_ALL_EQUALLY`: no new-customer goal (new and existing customers are treated the same).
     * `BID_HIGHER_FOR_NEW_CUSTOMER`: bid higher for new customers than for existing customers. Needs the MaximizeConversionValue bidding strategy.
     * `TARGET_NEW_CUSTOMER`: only bid for new customers.

     The account needs a customer acquisition goal in Google Ads; for `BID_HIGHER_FOR_NEW_CUSTOMER`, also set the extra value for new customers on that goal. If the campaign is created but the goal can't be set, the row is still marked UPLOADED and the Error Message column says why; turn the goal on in the campaign settings in Google Ads.
  4. Optionally, turn on brand guidelines by filling in both Business Name and Logo (a Drive, Cloud Storage or web link to a square image). The business name and logo are then set on the campaign, and its asset groups don't need their own. Leave both blank to keep brand guidelines off. **Brand guidelines can't be turned off once a campaign has them.**
  5. Click "Upload to Google Ads"

  Note: The NewCampaigns columns are A–L for the campaign settings, M NewCustomerAcquisition, N Business Name, O Logo and P Error Message. Sheets made before this change have Error Message in column M: move it to P.

**New Asset Groups (NewAssetGroup tab)**:
 1. Select the account and campaign.
  Note: Pay attention to the minimum requirements for new asset groups (check column B).
  Note: If the campaign uses brand guidelines (Brand Guidelines is Yes in the CampaignList tab, or the new campaign has a Business Name and Logo in the NewCampaigns tab), its business name and logos are set on the campaign in Google Ads. Mad PMax then leaves out the Business Name, Logo, More Logos and Landscape Logos columns, and column B doesn't ask for them. If you fill them in anyway, column B shows a warning that they'll be ignored.
  Note: To see which campaigns use brand guidelines, check column E (Brand Guidelines, "Yes" or "No") of the CampaignList tab. Refresh fills it in from Google Ads.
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
  Note: A campaign with brand guidelines doesn't accept BUSINESS_NAME, LOGO or LANDSCAPE_LOGO assets on its asset groups. The Sheet shows a warning for these rows, and Upload gives them an error.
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
* For Image assets, use a Google Drive link, a Cloud Storage link (see below), or a publicly accessible URL (ideally from a CDN). YouTube videos need a YouTube link.
* After an image row on the Assets tab is uploaded, its Thumbnail shows the copy Google Ads keeps, so it also works for Drive and Cloud Storage links. The Source URL keeps your link.

### Images in Cloud Storage
You can keep your images and logos in a Cloud Storage bucket and put their links in the Sheet. Any of these formats works:
* `gs://my-bucket/folder/image.png`
* `https://storage.googleapis.com/my-bucket/folder/image.png`
* `https://storage.cloud.google.com/my-bucket/folder/image.png` (the link Cloud Console copies)

Mad PMax reads the files with its own service account, `mad-pmax-runner@<your-project-id>.iam.gserviceaccount.com`, so the bucket doesn't need to be public.
* **Bucket in the project where Mad PMax is installed:** no setup is needed. The service account can read all buckets in that project.
* **Bucket in another project:** give the service account the **Storage Object Viewer** role on that bucket (in Cloud Console: the bucket → Permissions → Grant access).

If a file can't be read, the row shows an error that says whether access is missing or the file wasn't found.
Anyone who can edit the Sheet can upload any image the service account can read, so keep creatives in buckets meant for them.
