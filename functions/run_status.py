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
"""Shows the progress of a run in a hidden RunStatus tab of the Sheet.

The Sheet's progress window reads this tab every few seconds. Writing the
status is best effort: if it fails, the error is logged and the run goes on.
"""

from collections.abc import Callable
import datetime
from absl import logging
import httplib2
from googleapiclient import errors
import sheet_api

SHEET_NAME = "RunStatus"
RUNNING = "RUNNING"
DONE = "DONE"
FAILED = "FAILED"
# The steps of an Upload, in order. Other actions have a single step.
UPLOAD_STEPS: tuple[str, ...] = (
    "Reading the tabs",
    "Creating campaigns",
    "Creating asset groups",
    "Adding assets",
    "Adding sitelinks",
)

_HEADER: tuple[str, ...] = (
    "Run ID",
    "Action",
    "State",
    "Step",
    "Total steps",
    "Step name",
    "Started",
    "Updated",
    "Message",
)
_RANGE = f"{SHEET_NAME}!A1:I2"
_MAX_MESSAGE_LENGTH = 500
# Errors that can happen while writing to the Sheet.
_WRITE_ERRORS = (
    errors.HttpError,
    httplib2.HttpLib2Error,
    OSError,
    ValueError,
    KeyError,
)


def _now() -> str:
  """Returns the current UTC time, like "2026-12-10T14:30:05+00:00"."""
  return datetime.datetime.now(datetime.timezone.utc).isoformat(
      timespec="seconds"
  )


class RunStatus:
  """Reports the progress of one run (an Upload, Refresh or Delete).

  The status is one row under a header row in the RunStatus tab. The tab is
  created, hidden, the first time it's needed, so older Sheets keep working.
  """

  def __init__(
      self,
      get_sheet_service: Callable[[], sheet_api.SheetsService],
      run_id: str,
      action: str,
      total_steps: int = 1,
  ) -> None:
    """Constructs the RunStatus instance.

    Args:
      get_sheet_service: Returns the Sheets service to write with. It's only
        called when the first status is written.
      run_id: ID of the run, so the progress window can tell runs apart.
      action: What the run does, like "UPLOAD" or "REFRESH".
      total_steps: Number of steps in the run.
    """
    self._get_sheet_service = get_sheet_service
    self._run_id = run_id
    self._action = action
    self._total_steps = total_steps
    self._step = 0
    self._step_name = ""
    self._started = ""
    self._tab_ready = False

  def start(self) -> None:
    """Marks the run as started."""
    self._started = _now()
    self._step_name = "Starting"
    self._write(RUNNING)

  def step(self, step_name: str) -> None:
    """Marks the start of the next step.

    Args:
      step_name: What the step does, like "Creating campaigns".
    """
    self._step = min(self._step + 1, self._total_steps)
    self._step_name = step_name
    self._write(RUNNING)

  def finish(self) -> None:
    """Marks the run as done."""
    self._step = self._total_steps
    self._step_name = "Done"
    self._write(DONE)

  def fail(self, message: str) -> None:
    """Marks the run as failed.

    Args:
      message: Why the run failed.
    """
    self._write(FAILED, message[:_MAX_MESSAGE_LENGTH])

  def _write(self, state: str, message: str = "") -> None:
    """Writes the status row. Errors are logged, never raised.

    Args:
      state: RUNNING, DONE or FAILED.
      message: Why the run failed, if it did.
    """
    row = [
        self._run_id,
        self._action,
        state,
        self._step,
        self._total_steps,
        self._step_name,
        self._started,
        _now(),
        message,
    ]
    try:
      sheet_service = self._get_sheet_service()
      if not self._tab_ready:
        if sheet_service.get_sheet_id(SHEET_NAME) is None:
          sheet_service.batch_update_requests(
              [
                  {
                      "addSheet": {
                          "properties": {"title": SHEET_NAME, "hidden": True}
                      }
                  }
              ]
          )
        self._tab_ready = True
      sheet_service.set_values(_RANGE, [list(_HEADER), row])
    except _WRITE_ERRORS as e:
      logging.warning("Couldn't update the %s tab: %s", SHEET_NAME, e)
