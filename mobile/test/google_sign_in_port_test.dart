import 'package:english_coach_mobile/auth/google_sign_in_port.dart';
import 'package:english_coach_mobile/config/api_config.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  test('googleSignInOAuthParams uses clientId on web only', () {
    final web = googleSignInOAuthParams(isWeb: true);
    expect(web.clientId, ApiConfig.googleServerClientId);
    expect(web.serverClientId, isNull);

    final mobile = googleSignInOAuthParams(isWeb: false);
    expect(mobile.clientId, isNull);
    expect(mobile.serverClientId, ApiConfig.googleServerClientId);
  });
}