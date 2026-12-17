import 'package:english_coach_mobile/auth/google_sign_in_port.dart';
import 'package:english_coach_mobile/config/api_config.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  tearDown(resetSharedCoachGoogleSignInForTest);

  test('sharedCoachGoogleSignIn returns one instance per platform', () {
    final a = sharedCoachGoogleSignIn(isWeb: true);
    final b = sharedCoachGoogleSignIn(isWeb: true);
    expect(identical(a, b), isTrue);

    final m1 = sharedCoachGoogleSignIn(isWeb: false);
    final m2 = sharedCoachGoogleSignIn(isWeb: false);
    expect(identical(m1, m2), isTrue);
    expect(identical(a, m1), isFalse);
  });

  test('googleSignInOAuthParams uses clientId on web only', () {
    final web = googleSignInOAuthParams(isWeb: true);
    expect(web.clientId, ApiConfig.googleServerClientId);
    expect(web.serverClientId, isNull);

    final mobile = googleSignInOAuthParams(isWeb: false);
    expect(mobile.clientId, isNull);
    expect(mobile.serverClientId, ApiConfig.googleServerClientId);
  });
}