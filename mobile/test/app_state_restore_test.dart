import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';

import 'fakes.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:english_coach_api/api_v1.dart';

import 'package:english_coach_mobile/api/api_client.dart';
import 'package:english_coach_mobile/api/token_store.dart';
import 'package:english_coach_mobile/api/token_vault.dart';
import 'package:english_coach_mobile/app_state.dart';
import 'package:english_coach_mobile/audio/capture.dart';

class _NoOpCapture implements PcmCapture {
  @override
  Future<bool> start({void Function(List<int> frame)? onFrame}) async => false;

  @override
  Future<void> stop() async {}
}

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  const base = 'https://coach.test';

  test('restoreSession refreshes access when vault has refresh', () async {
    final vault = MemoryTokenVault();
    await vault.writeRefresh('refresh-1');

    final tokens = TokenStore(vault: vault);
    final client = ApiClient(
      tokens: tokens,
      baseUrl: base,
      httpClient: MockClient((request) async {
        if (request.url.path == pathAuthRefresh) {
          return http.Response(
            jsonEncode({
              'access_token': 'access-new',
              'refresh_token': 'refresh-2',
              'token_type': 'bearer',
              'expires_in': 900,
            }),
            200,
          );
        }
        return http.Response('{}', 404);
      }),
    );
    final appState = AppState(
      tokenStore: tokens,
      apiClient: client,
      capture: _NoOpCapture(),
      playback: FakePlayback(),
    );

    await appState.restoreSession();

    expect(appState.restoring, isFalse);
    expect(appState.authRequired, isFalse);
    expect(appState.tokens.isSignedIn, isTrue);
    expect(appState.tokens.accessToken, 'access-new');
    expect(await vault.readRefresh(), 'refresh-2');
  });

  test('restoreSession on transient refresh failure keeps vault refresh', () async {
    const storedRefresh = 'refresh-offline';
    final vault = MemoryTokenVault();
    await vault.writeRefresh(storedRefresh);

    final tokens = TokenStore(vault: vault);
    final client = ApiClient(
      tokens: tokens,
      baseUrl: base,
      httpClient: MockClient((request) async {
        if (request.url.path == pathAuthRefresh) {
          return http.Response(
            jsonEncode({
              'error': {'code': 'UNAVAILABLE', 'message': 'try again'},
            }),
            503,
          );
        }
        return http.Response('{}', 404);
      }),
    );
    final appState = AppState(
      tokenStore: tokens,
      apiClient: client,
      capture: _NoOpCapture(),
      playback: FakePlayback(),
    );

    await appState.restoreSession();

    expect(appState.restoring, isFalse);
    expect(appState.authRequired, isTrue);
    expect(appState.tokens.isSignedIn, isFalse);
    expect(await vault.readRefresh(), storedRefresh);
    expect(appState.tokens.refreshToken, storedRefresh);
  });

  test('restoreSession on 401 clears vault and requires auth', () async {
    final vault = MemoryTokenVault();
    await vault.writeRefresh('bad-refresh');

    final tokens = TokenStore(vault: vault);
    final client = ApiClient(
      tokens: tokens,
      baseUrl: base,
      httpClient: MockClient((request) async {
        if (request.url.path == pathAuthRefresh) {
          return http.Response(
            jsonEncode({
              'error': {'code': 'UNAUTHORIZED', 'message': 'invalid'},
            }),
            401,
          );
        }
        return http.Response('{}', 404);
      }),
    );
    final appState = AppState(
      tokenStore: tokens,
      apiClient: client,
      capture: _NoOpCapture(),
      playback: FakePlayback(),
    );

    await appState.restoreSession();

    expect(appState.restoring, isFalse);
    expect(appState.authRequired, isTrue);
    expect(appState.tokens.isSignedIn, isFalse);
    expect(await vault.readRefresh(), isNull);
  });

  test('restoreSession with empty vault is a no-op', () async {
    final vault = MemoryTokenVault();
    final tokens = TokenStore(vault: vault);
    final client = ApiClient(
      tokens: tokens,
      baseUrl: base,
      httpClient: MockClient((request) async => http.Response('{}', 404)),
    );
    final appState = AppState(
      tokenStore: tokens,
      apiClient: client,
      capture: _NoOpCapture(),
      playback: FakePlayback(),
    );

    await appState.restoreSession();

    expect(appState.authRequired, isFalse);
    expect(appState.tokens.isSignedIn, isFalse);
  });
}