"use client";

type StateViewBase = {
  className?: string;
};

type LoadingProps = StateViewBase & {
  variant: "loading";
  label?: string;
};

type ErrorProps = StateViewBase & {
  variant: "error";
  message: string;
  onRetry?: () => void;
};

type EmptyProps = StateViewBase & {
  variant: "empty";
  message: string;
  actionLabel: string;
  onAction: () => void;
};

type JobRunningProps = StateViewBase & {
  variant: "jobRunning";
  label?: string;
  percent?: number | null;
};

export type StateViewProps = LoadingProps | ErrorProps | EmptyProps | JobRunningProps;

export function StateView(props: StateViewProps) {
  const extra = props.className ? ` ${props.className}` : "";

  if (props.variant === "loading") {
    return (
      <div className={`state-view${extra}`} role="status" aria-live="polite">
        <div className="state-view__row">
          <span className="state-view__icon" aria-hidden="true">
            …
          </span>
          <span className="status-label">{props.label ?? "Loading"}</span>
        </div>
        <div className="state-view__loading-bar" aria-hidden="true" />
      </div>
    );
  }

  if (props.variant === "error") {
    return (
      <div className={`state-view state-view--error${extra}`} role="alert">
        <div className="state-view__row">
          <span className="state-view__icon" aria-hidden="true">
            !
          </span>
          <span className="status-label">Error</span>
        </div>
        <p className="state-view__message status-error">{props.message}</p>
        {props.onRetry && (
          <button type="button" className="btn-primary" onClick={props.onRetry}>
            Retry
          </button>
        )}
      </div>
    );
  }

  if (props.variant === "empty") {
    return (
      <div className={`state-view state-view--empty${extra}`} role="status">
        <div className="state-view__row">
          <span className="state-view__icon" aria-hidden="true">
            —
          </span>
          <span className="status-label">Empty</span>
        </div>
        <p className="state-view__message">{props.message}</p>
        <button type="button" className="btn-primary" onClick={props.onAction}>
          {props.actionLabel}
        </button>
      </div>
    );
  }

  const pct =
    props.percent != null && Number.isFinite(props.percent)
      ? Math.max(0, Math.min(100, Math.round(props.percent)))
      : null;

  return (
    <div className={`state-view state-view--job${extra}`} role="status" aria-live="polite">
      <div className="state-view__row">
        <span className="state-view__icon" aria-hidden="true">
          %
        </span>
        <span className="status-label">{props.label ?? "Running"}</span>
      </div>
      {pct !== null ? (
        <>
          <p className="state-view__message">
            <span className="status-label">Progress:</span> {pct}%
          </p>
          <div className="state-view__track" aria-hidden="true">
            <div className="state-view__fill" style={{ width: `${pct}%` }} />
          </div>
        </>
      ) : (
        <p className="state-view__message">
          <span className="status-label">Status:</span> running
        </p>
      )}
    </div>
  );
}