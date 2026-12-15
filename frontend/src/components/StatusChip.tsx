"use client";

type ChipMark = "square" | "diamond" | "ring";

type StatusChipProps = {
  label: string;
  /** Solid fill = confirmed; outlined/dashed = suspected or provisional */
  confirmed?: boolean;
  mark?: ChipMark;
  className?: string;
};

export function StatusChip({
  label,
  confirmed = true,
  mark = "square",
  className,
}: StatusChipProps) {
  const markClass =
    mark === "diamond"
      ? "status-chip__mark status-chip__mark--diamond"
      : mark === "ring"
        ? "status-chip__mark status-chip__mark--ring"
        : "status-chip__mark status-chip__mark--square";

  return (
    <span
      className={
        confirmed
          ? `status-chip${className ? ` ${className}` : ""}`
          : `status-chip status-chip--outlined${className ? ` ${className}` : ""}`
      }
    >
      <span className={markClass} aria-hidden="true" />
      {label}
    </span>
  );
}