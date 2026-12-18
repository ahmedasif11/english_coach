import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:english_coach_api/api_v1.dart';

import 'package:english_coach_mobile/api/api_client.dart';
import 'package:english_coach_mobile/api/path_util.dart';
import 'package:english_coach_mobile/api/token_store.dart';
import 'package:english_coach_mobile/api/token_vault.dart';

void main() {
  const base = 'https://coach.test';

  test('newIdempotencyKey yields different keys per call', () {
    final a = ApiClient.newIdempotencyKey();
    final b = ApiClient.newIdempotencyKey();
    expect(a, isNot(equals(b)));
    expect(a.length, inInclusiveRange(16, 64));
    expect(b.length, inInclusiveRange(16, 64));
  });

  test('email login posts to the login route', () async {
    String? authUrl;
    final client = ApiClient(
      tokens: TokenStore(),
      baseUrl: base,
      httpClient: MockClient((request) async {
        authUrl = request.url.toString();
        return http.Response(
          jsonEncode({
            'access_token': 'a',
            'refresh_token': 'r',
            'token_type': 'bearer',
            'expires_in': 900,
          }),
          201,
        );
      }),
    );
    await client.loginWithEmailPassword('u@example.com', 'password12');
    expect(authUrl, '$base$pathAuthLogin');
  });

  test('email login persists refresh into vault', () async {
    final vault = MemoryTokenVault();
    final client = ApiClient(
      tokens: TokenStore(vault: vault),
      baseUrl: base,
      httpClient: MockClient((request) async {
        return http.Response(
          jsonEncode({
            'access_token': 'a',
            'refresh_token': 'r',
            'token_type': 'bearer',
            'expires_in': 900,
          }),
          200,
        );
      }),
    );
    await client.loginWithEmailPassword('u@example.com', 'password12');
    expect(await vault.readRefresh(), 'r');
  });

  test('sign-in posts only to the API base', () async {
    String? authUrl;
    final client = ApiClient(
      tokens: TokenStore(),
      baseUrl: base,
      httpClient: MockClient((request) async {
        authUrl = request.url.toString();
        return http.Response(
          jsonEncode({
            'access_token': 'a',
            'refresh_token': 'r',
            'token_type': 'bearer',
            'expires_in': 900,
          }),
          200,
        );
      }),
    );
    await client.loginWithIdToken('tok');
    expect(authUrl, '$base$pathAuthGoogle');
  });

  test('fetchReview refreshes on 401 then returns not_ready', () async {
    var refreshCalls = 0;
    var reviewCalls = 0;
    final reviewPath = fillApiPath(pathSessionsSession_idReview, {'session_id': '7'});
    final tokens = TokenStore()
      ..setTokens(access: 'old', refresh: 'refresh-1');
    final client = ApiClient(
      tokens: tokens,
      baseUrl: base,
      httpClient: MockClient((request) async {
        if (request.url.path == pathAuthRefresh) {
          refreshCalls++;
          return http.Response(
            jsonEncode({
              'access_token': 'new',
              'refresh_token': 'refresh-2',
              'token_type': 'bearer',
              'expires_in': 900,
            }),
            200,
          );
        }
        if (request.url.path == Uri.parse(base + reviewPath).path) {
          reviewCalls++;
          if (reviewCalls == 1) {
            return http.Response(
              jsonEncode({
                'error': {'code': 'UNAUTHORIZED', 'message': 'expired'},
              }),
              401,
            );
          }
          return http.Response(
            jsonEncode({
              'error': {
                'code': 'REVIEW_NOT_READY',
                'message': 'review not ready',
                'retryable': true,
              },
              'status': 'analyzing',
              'progress': 0.5,
              'job_id': 9,
            }),
            404,
          );
        }
        return http.Response('{}', 404);
      }),
    );
    final result = await client.fetchReview(7);
    expect(refreshCalls, 1);
    expect(reviewCalls, 2);
    expect(result.state, 'not_ready');
    expect(result.sessionStatus, 'analyzing');
    expect(result.progress, 0.5);
    expect(result.jobId, 9);
  });

  test('refresh runs once on 401 and retries', () async {
    var refreshCalls = 0;
    var profileCalls = 0;
    final tokens = TokenStore()
      ..setTokens(access: 'old', refresh: 'refresh-1');
    final client = ApiClient(
      tokens: tokens,
      baseUrl: base,
      httpClient: MockClient((request) async {
        if (request.url.path == pathAuthRefresh) {
          refreshCalls++;
          return http.Response(
            jsonEncode({
              'access_token': 'new',
              'refresh_token': 'refresh-2',
              'token_type': 'bearer',
              'expires_in': 900,
            }),
            200,
          );
        }
        if (request.url.path == pathProfile) {
          profileCalls++;
          if (profileCalls == 1) {
            return http.Response(
              jsonEncode({
                'error': {'code': 'UNAUTHORIZED', 'message': 'x'},
              }),
              401,
            );
          }
          return http.Response(jsonEncode({'learner_id': 1}), 200);
        }
        return http.Response('{}', 404);
      }),
    );
    await client.request(pathProfile);
    expect(refreshCalls, 1);
    expect(profileCalls, 2);
    expect(tokens.accessToken, 'new');
  });

  test('logout posts refresh_token and clears vault', () async {
    Map<String, dynamic>? logoutBody;
    final vault = MemoryTokenVault();
    final tokens = TokenStore(vault: vault)..setTokens(access: 'a', refresh: 'r');
    await tokens.persist();
    final client = ApiClient(
      tokens: tokens,
      baseUrl: base,
      httpClient: MockClient((request) async {
        logoutBody = jsonDecode(request.body) as Map<String, dynamic>;
        return http.Response('', 204);
      }),
    );
    await client.logout();
    expect(logoutBody, {'refresh_token': 'r'});
    expect(await vault.readRefresh(), isNull);
    expect(tokens.isSignedIn, isFalse);
  });

  test('logout clears vault even when API returns 422', () async {
    final vault = MemoryTokenVault();
    final tokens = TokenStore(vault: vault)..setTokens(access: 'a', refresh: 'r');
    await tokens.persist();
    final client = ApiClient(
      tokens: tokens,
      baseUrl: base,
      httpClient: MockClient((request) async {
        return http.Response(
          jsonEncode({
            'error': {'code': 'VALIDATION_ERROR', 'message': 'Invalid refresh token'},
          }),
          422,
        );
      }),
    );
    await client.logout();
    expect(await vault.readRefresh(), isNull);
    expect(tokens.isSignedIn, isFalse);
  });

  test('getMe and patchMe use pathMe', () async {
    String? getUrl;
    String? patchBody;
    final tokens = TokenStore()..setTokens(access: 'a', refresh: 'r');
    final client = ApiClient(
      tokens: tokens,
      baseUrl: base,
      httpClient: MockClient((request) async {
        if (request.method == 'GET') {
          getUrl = request.url.toString();
          return http.Response(
            jsonEncode({
              'display_email': 'u@example.com',
              'auth_kind': 'password',
              'created_at': '2026-01-01T00:00:00Z',
            }),
            200,
          );
        }
        patchBody = request.body;
        return http.Response(
          jsonEncode({
            'display_email': 'new@example.com',
            'auth_kind': 'password',
            'created_at': '2026-01-01T00:00:00Z',
          }),
          200,
        );
      }),
    );
    await client.getMe();
    expect(getUrl, '$base$pathMe');
    await client.patchMe(displayEmail: 'new@example.com', currentPassword: 'password12');
    expect(patchBody, isNotNull);
    final decoded = jsonDecode(patchBody!) as Map<String, dynamic>;
    expect(decoded['display_email'], 'new@example.com');
    expect(decoded['current_password'], 'password12');
  });

  test('changePassword posts to pathAuthPassword', () async {
    String? url;
    String? body;
    final tokens = TokenStore()..setTokens(access: 'a', refresh: 'r');
    final client = ApiClient(
      tokens: tokens,
      baseUrl: base,
      httpClient: MockClient((request) async {
        url = request.url.toString();
        body = request.body;
        return http.Response('', 204);
      }),
    );
    await client.changePassword(
      currentPassword: 'oldpassword1',
      newPassword: 'newpassword1',
    );
    expect(url, '$base$pathAuthPassword');
    final decoded = jsonDecode(body!) as Map<String, dynamic>;
    expect(decoded['current_password'], 'oldpassword1');
    expect(decoded['new_password'], 'newpassword1');
  });

  test('putProfile PUTs JSON body to pathProfile', () async {
    String? body;
    final tokens = TokenStore()..setTokens(access: 'a', refresh: 'r');
    final client = ApiClient(
      tokens: tokens,
      baseUrl: base,
      httpClient: MockClient((request) async {
        body = request.body;
        return http.Response(
          jsonEncode({'display_name': 'Alex', 'l1': 'Urdu', 'goals': ['g']}),
          200,
        );
      }),
    );
    await client.putProfile({'l1': 'Urdu', 'goals': ['Speak']});
    expect(jsonDecode(body!), {'l1': 'Urdu', 'goals': ['Speak']});
  });

  test('deleteAccount uses DELETE on pathMe', () async {
    String? method;
    String? url;
    final tokens = TokenStore()..setTokens(access: 'a', refresh: 'r');
    final client = ApiClient(
      tokens: tokens,
      baseUrl: base,
      httpClient: MockClient((request) async {
        method = request.method;
        url = request.url.toString();
        return http.Response('', 204);
      }),
    );
    await client.deleteAccount();
    expect(method, 'DELETE');
    expect(url, '$base$pathMe');
  });
}