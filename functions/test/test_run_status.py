# Copyright 2026 Google LLC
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
"""Tests for the run status shown in the Sheet."""

import unittest
from unittest import mock
from googleapiclient import errors
import run_status


def _status_rows(sheet_service):
  """Returns the status rows written, without the header row."""
  return [call.args[1][1] for call in sheet_service.set_values.call_args_list]


class RunStatusTest(unittest.TestCase):

  def setUp(self):
    super().setUp()
    self.sheet_service = mock.Mock()
    self.sheet_service.get_sheet_id.return_value = 123
    self.status = run_status.RunStatus(
        lambda: self.sheet_service, "run-1", "UPLOAD", total_steps=3
    )

  def test_writes_header_and_status_to_the_run_status_tab(self):
    self.status.start()

    cell_range, rows = self.sheet_service.set_values.call_args.args
    self.assertEqual(cell_range, "RunStatus!A1:I2")
    self.assertEqual(rows[0][:3], ["Run ID", "Action", "State"])
    self.assertEqual(
        rows[1][:6], ["run-1", "UPLOAD", "RUNNING", 0, 3, "Starting"]
    )
    self.assertEqual(rows[1][6], rows[1][7])

  def test_creates_the_tab_hidden_when_it_is_missing(self):
    self.sheet_service.get_sheet_id.return_value = None

    self.status.start()
    self.status.step("Creating campaigns")

    self.sheet_service.batch_update_requests.assert_called_once_with(
        [{"addSheet": {"properties": {"title": "RunStatus", "hidden": True}}}]
    )
    self.sheet_service.get_sheet_id.assert_called_once_with("RunStatus")

  def test_keeps_an_existing_tab(self):
    self.status.start()

    self.sheet_service.batch_update_requests.assert_not_called()

  def test_counts_steps_and_finishes_at_the_last_one(self):
    self.status.start()
    for step_name in ("One", "Two", "Three", "Four"):
      self.status.step(step_name)
    self.status.finish()

    self.assertEqual(
        [(row[2], row[3], row[5]) for row in _status_rows(self.sheet_service)],
        [
            ("RUNNING", 0, "Starting"),
            ("RUNNING", 1, "One"),
            ("RUNNING", 2, "Two"),
            ("RUNNING", 3, "Three"),
            ("RUNNING", 3, "Four"),
            ("DONE", 3, "Done"),
        ],
    )

  def test_failure_keeps_the_step_and_shows_a_short_reason(self):
    self.status.start()
    self.status.step("Creating campaigns")
    self.status.fail("x" * 600)

    row = _status_rows(self.sheet_service)[-1]
    self.assertEqual(row[2:6], ["FAILED", 1, 3, "Creating campaigns"])
    self.assertEqual(row[8], "x" * 500)

  def test_write_errors_are_logged_and_the_run_goes_on(self):
    self.sheet_service.set_values.side_effect = errors.HttpError(
        mock.Mock(status=403), b"Forbidden"
    )

    with self.assertLogs(level="WARNING") as logs:
      self.status.start()
      self.status.finish()

    self.assertEqual(len(logs.records), 2)
    self.assertIn("Couldn't update the RunStatus tab", logs.output[0])

  def test_no_sheet_service_is_logged_and_the_run_goes_on(self):
    status = run_status.RunStatus(
        mock.Mock(side_effect=OSError("config.yaml not found")),
        "run-1",
        "UPLOAD",
    )

    with self.assertLogs(level="WARNING"):
      status.start()

  def test_gets_the_sheet_service_only_when_writing(self):
    get_sheet_service = mock.Mock(return_value=self.sheet_service)

    status = run_status.RunStatus(get_sheet_service, "run-1", "REFRESH")
    get_sheet_service.assert_not_called()
    status.start()

    get_sheet_service.assert_called_once()


if __name__ == "__main__":
  unittest.main()
