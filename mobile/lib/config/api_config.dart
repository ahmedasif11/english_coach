class ApiConfig {
  static const String base = String.fromEnvironment('API_BASE', defaultValue: '');

  static bool get hasBase => base.isNotEmpty;

  static String restUrl(String path) {
    if (!hasBase) {
      return path;
    }
    return '$base$path';
  }

  static String resolveWsUrl(String wsUrl) {
    final ws = wsUrl.trim();
    if (ws.startsWith('ws://') || ws.startsWith('wss://')) {
      return ws;
    }
    if (!hasBase) {
      return ws;
    }
    final wsBase = base
        .replaceFirst(RegExp(r'^http://', caseSensitive: false), 'ws://')
        .replaceFirst(RegExp(r'^https://', caseSensitive: false), 'wss://');
    if (ws.startsWith('/')) {
      return '$wsBase$ws';
    }
    return '$wsBase/$ws';
  }
}