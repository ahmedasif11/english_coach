import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:english_coach_api/api_v1.dart';

import 'package:english_coach_mobile/api/api_client.dart';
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

  test('logout clears vault', () async {
    final vault = MemoryTokenVault();
    final tokens = TokenStore(vault: vault)..setTokens(access: 'a', refresh: 'r');
    await tokens.persist();
    final client = ApiClient(
      tokens: tokens,
      baseUrl: base,
      httpClient: MockClient((request) async {
        return http.Response('', 204);
      }),
    );
    await client.logout();
    expect(await vault.readRefresh(), isNull);
    expect(tokens.isSignedIn, isFalse);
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