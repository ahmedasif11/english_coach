/// Display labels for mastery states (doc 05 §6, doc 06).
const Map<String, String> masteryStateLabels = {
  'unassessed': 'Unassessed',
  'needs_practice': 'Needs practice',
  'improving': 'Improving',
  'mastered': 'Mastered',
};

String masteryStateLabel(String state) {
  return masteryStateLabels[state] ?? state;
}