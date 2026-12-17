class ApiConfig {
  static const String _defaultBase = 'http://127.0.0.1:8765';

  static const String _defaultGoogleServerClientId =
      '54727296985-4l6bv9gbmi32ml93i1auabhemmt53g6s.apps.googleusercontent.com';

  static const String base = String.fromEnvironment(
    'API_BASE',
    defaultValue: _defaultBase,
  );

  static const String googleServerClientId = String.fromEnvironment(
    'GOOGLE_SERVER_CLIENT_ID',
    defaultValue: _defaultGoogleServerClientId,
  );

  static bool get hasBase => base.isNotEmpty;

  static bool get hasGoogleServerClientId => googleServerClientId.isNotEmpty;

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