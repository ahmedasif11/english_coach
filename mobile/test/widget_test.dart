import 'package:flutter_test/flutter_test.dart';

import 'package:english_coach_mobile/config/api_config.dart';

void main() {
  test('API_BASE defaults to local API without dart-define', () {
    expect(ApiConfig.base, 'http://127.0.0.1:8765');
  });

  test('GOOGLE_SERVER_CLIENT_ID defaults to Web OAuth client id', () {
    expect(ApiConfig.googleServerClientId, isNotEmpty);
    expect(
      ApiConfig.googleServerClientId,
      endsWith('.apps.googleusercontent.com'),
    );
  });
}