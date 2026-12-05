export const RUN_IN_PROGRESS_EVENT = "research-panel:run-in-progress";

export interface RunInProgressDetail {
  runId: number | null;
}

export function notifyRunInProgress(runId: number | null): void {
  window.dispatchEvent(
    new CustomEvent<RunInProgressDetail>(RUN_IN_PROGRESS_EVENT, { detail: { runId } }),
  );
}
