import 'package:flutter/foundation.dart';
import 'package:google_sign_in/google_sign_in.dart';

import '../config/api_config.dart';

/// Platform-appropriate [GoogleSignIn] OAuth client parameters.
({String? clientId, String? serverClientId}) googleSignInOAuthParams(
    {required bool isWeb}) {
  if (isWeb) {
    return (
      clientId: ApiConfig.googleServerClientId,
      serverClientId: null,
    );
  }
  return (
    clientId: null,
    serverClientId: ApiConfig.googleServerClientId,
  );
}

/// Returns a Google ID token for the coach API, or null when the user cancels.
abstract class GoogleSignInPort {
  Future<String?> idToken();
}

class PluginGoogleSignInPort implements GoogleSignInPort {
  PluginGoogleSignInPort({GoogleSignIn? signIn, bool? isWeb})
      : _signIn = signIn ?? _defaultGoogleSignIn(isWeb ?? kIsWeb);

  final GoogleSignIn _signIn;

  static GoogleSignIn _defaultGoogleSignIn(bool isWeb) {
    return sharedCoachGoogleSignIn(isWeb: isWeb);
  }

  @override
  Future<String?> idToken() async {
    if (kIsWeb) {
      throw UnsupportedError(
        'Web must use CoachGoogleSignInButton (GIS renderButton), not signIn().',
      );
    }
    final account = await _signIn.signIn();
    if (account == null) {
      return null;
    }
    final auth = await account.authentication;
    return auth.idToken;
  }
}

/// Shared [GoogleSignIn] instance configuration for coach OAuth client IDs.
GoogleSignIn createCoachGoogleSignIn({required bool isWeb}) {
  final params = googleSignInOAuthParams(isWeb: isWeb);
  return GoogleSignIn(
    clientId: params.clientId,
    serverClientId: params.serverClientId,
  );
}

GoogleSignIn? _sharedCoachGoogleSignInWeb;
GoogleSignIn? _sharedCoachGoogleSignInMobile;

/// One [GoogleSignIn] per platform for GIS button and sign-out/disconnect.
GoogleSignIn sharedCoachGoogleSignIn({required bool isWeb}) {
  if (isWeb) {
    return _sharedCoachGoogleSignInWeb ??= createCoachGoogleSignIn(isWeb: true);
  }
  return _sharedCoachGoogleSignInMobile ??=
      createCoachGoogleSignIn(isWeb: false);
}

/// Clears shared instances (unit tests only).
@visibleForTesting
void resetSharedCoachGoogleSignInForTest() {
  _sharedCoachGoogleSignInWeb = null;
  _sharedCoachGoogleSignInMobile = null;
}

/// Best-effort Google session end; ignores platform errors.
Future<void> coachGoogleSignOut({bool isWeb = kIsWeb}) async {
  try {
    final signIn = sharedCoachGoogleSignIn(isWeb: isWeb);
    await signIn.signOut();
    await signIn.disconnect();
  } catch (_) {}
}