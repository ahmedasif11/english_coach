import 'package:flutter_test/flutter_test.dart';

import 'package:english_coach_mobile/config/api_config.dart';

void main() {
  test('API_BASE defaults empty without dart-define', () {
    expect(ApiConfig.base, isEmpty);
  });
}