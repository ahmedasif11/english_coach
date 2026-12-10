/** Display labels for mastery states (doc 05 §6, doc 06). */
export const MASTERY_STATE_LABELS: Record<string, string> = {
  unassessed: "Unassessed",
  needs_practice: "Needs practice",
  improving: "Improving",
  mastered: "Mastered",
};

export function masteryStateLabel(state: string): string {
  return MASTERY_STATE_LABELS[state] ?? state;
}