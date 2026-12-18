import 'package:flutter/foundation.dart';

import 'api/api_client.dart';
import 'api/api_errors.dart';
import 'api/token_store.dart';
import 'audio/capture.dart';
import 'audio/playback.dart';
import 'audio/playback_create.dart'
    if (dart.library.js_interop) 'audio/playback_create_web.dart';
import 'audio/record_capture.dart';
import 'auth/google_sign_in_port.dart';

class AppState extends ChangeNotifier {
  AppState({
    TokenStore? tokenStore,
    ApiClient? apiClient,
    PcmCapture? capture,
    PcmPlayback? playback,
    Future<void> Function()? googleSignOut,
  }) : _googleSignOut = googleSignOut ?? coachGoogleSignOut {
    final store = tokenStore ?? TokenStore();
    api = apiClient ?? ApiClient(tokens: store);
    tokens = api.tokens;
    if (apiClient == null) {
      api.onAuthRequired = _onAuthRequired;
    }
    this.capture = capture ?? RecordCapture();
    this.playback = playback ?? createPcmPlayback();
  }

  final Future<void> Function() _googleSignOut;

  late final TokenStore tokens;
  late final ApiClient api;
  late final PcmCapture capture;
  late final PcmPlayback playback;

  bool authRequired = false;
  bool restoring = false;

  void _onAuthRequired() {
    authRequired = true;
    notifyListeners();
  }

  Future<void> restoreSession() async {
    restoring = true;
    notifyListeners();
    try {
      await tokens.hydrate();
      if (tokens.refreshToken == null || tokens.refreshToken!.isEmpty) {
        return;
      }
      await api.refreshAccessToken();
      authRequired = false;
    } catch (e) {
      authRequired = true;
      if (e is ApiException && e.status == 401) {
        await tokens.clear();
      }
    } finally {
      restoring = false;
      notifyListeners();
    }
  }

  void signedIn() {
    authRequired = false;
    notifyListeners();
  }

  Future<void> signedOut() async {
    await tokens.clear();
    authRequired = true;
    notifyListeners();
  }

  /// Ends coach session: GIS disconnect, server revoke, local tokens, auth gate.
  Future<void> logOut() async {
    await _googleSignOut();
    try {
      await api.logout();
    } catch (_) {
      // Local session ends even when revoke fails.
    }
    await signedOut();
  }
}