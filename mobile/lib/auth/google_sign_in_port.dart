import 'package:google_sign_in/google_sign_in.dart';

import '../config/api_config.dart';

/// Returns a Google ID token for the coach API, or null when the user cancels.
abstract class GoogleSignInPort {
  Future<String?> idToken();
}

class PluginGoogleSignInPort implements GoogleSignInPort {
  PluginGoogleSignInPort({GoogleSignIn? signIn})
      : _signIn = signIn ??
            GoogleSignIn(
              clientId: ApiConfig.googleServerClientId,
              serverClientId: ApiConfig.googleServerClientId,
            );

  final GoogleSignIn _signIn;

  @override
  Future<String?> idToken() async {
    final account = await _signIn.signIn();
    if (account == null) {
      return null;
    }
    final auth = await account.authentication;
    return auth.idToken;
  }
}