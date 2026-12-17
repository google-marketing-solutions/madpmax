/**
 * Copyright 2026 Google LLC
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
 * @fileoverview Shows the progress of an Upload or Refresh in a small window.
 * The Cloud Function writes the status of each run to the hidden RunStatus
 * tab, and the window (progress_window.html) reads it every few seconds.
 */

/** Name of the hidden tab that holds the status of the latest run. */
const RUN_STATUS_SHEET_NAME = 'RunStatus';

/** Range of the status row, below the header row. */
const RUN_STATUS_RANGE = 'A2:I2';

/**
 * Opens a window that shows the progress of a run. The window doesn't block
 * the Sheet, so people can keep working.
 * @param {?string} runId ID of the run, as returned by pubsub(). Nothing is
 *     shown if it's null, because then the run didn't start.
 * @param {string} title What the run does, like 'Upload'.
 */
function showProgress(runId, title) {
  if (!runId) {
    return;
  }
  const template = HtmlService.createTemplateFromFile('progress_window');
  template.runId = runId;
  const page = template.evaluate().setWidth(380).setHeight(160);
  SpreadsheetApp.getUi().showModelessDialog(page, `${title} progress`);
}

/**
 * Returns the status of the latest run, for the progress window.
 * @return {?{runId: string, state: string, step: number, totalSteps: number,
 *     stepName: string, updated: string, message: string}} The status, or null
 *     if no run has written a status yet.
 */
function getRunStatus() {
  const sheet = SpreadsheetApp.getActiveSpreadsheet().getSheetByName(
    RUN_STATUS_SHEET_NAME,
  );
  if (!sheet) {
    return null;
  }
  const [runId, , state, step, totalSteps, stepName, , updated, message] = sheet
    .getRange(RUN_STATUS_RANGE)
    .getDisplayValues()[0];
  return {
    runId,
    state,
    step: Number(step) || 0,
    totalSteps: Number(totalSteps) || 1,
    stepName,
    updated,
    message,
  };
}

/**
 * Refreshes the Sheet after a run is done: rebuilds the saved list behind the
 * campaign and asset group dropdowns, fills in the Asset Check column and warns
 * about Assets rows that a campaign with brand guidelines doesn't accept.
 */
function refreshAfterRun() {
  updateUploadedValuesIntoProperty();
  checkMinimumAssets(SpreadsheetApp.getActiveSpreadsheet());
  checkBrandGuidelinesAssets(SpreadsheetApp.getActiveSpreadsheet());
}
