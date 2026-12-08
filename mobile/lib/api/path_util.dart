String fillApiPath(String template, Map<String, String> params) {
  var path = template;
  for (final entry in params.entries) {
    path = path.replaceAll('{${entry.key}}', Uri.encodeComponent(entry.value));
  }
  return path;
}