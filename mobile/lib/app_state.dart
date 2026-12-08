import 'package:flutter/foundation.dart';

import 'api/api_client.dart';
import 'api/token_store.dart';
import 'audio/capture.dart';
import 'audio/playback.dart';
import 'audio/record_capture.dart';
import 'audio/flutter_pcm_playback.dart';

class AppState extends ChangeNotifier {
  AppState({TokenStore? tokenStore, ApiClient? apiClient, PcmCapture? capture, PcmPlayback? playback}) {
    final store = tokenStore ?? TokenStore();
    api = apiClient ?? ApiClient(tokens: store);
    tokens = api.tokens;
    if (apiClient == null) {
      api.onAuthRequired = _onAuthRequired;
    }
    this.capture = capture ?? RecordCapture();
    this.playback = playback ?? FlutterPcmPlayback();
  }

  late final TokenStore tokens;
  late final ApiClient api;
  late final PcmCapture capture;
  late final PcmPlayback playback;

  bool authRequired = false;

  void _onAuthRequired() {
    authRequired = true;
    notifyListeners();
  }

  void signedIn() {
    authRequired = false;
    notifyListeners();
  }

  void signedOut() {
    tokens.clear();
    authRequired = true;
    notifyListeners();
  }
}