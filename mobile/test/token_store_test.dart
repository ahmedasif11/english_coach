import 'package:flutter_test/flutter_test.dart';

import 'package:english_coach_mobile/api/token_store.dart';
import 'package:english_coach_mobile/api/token_vault.dart';

void main() {
  group('MemoryTokenVault', () {
    test('write, read, and delete refresh round-trip', () async {
      final vault = MemoryTokenVault();
      expect(await vault.readRefresh(), isNull);

      await vault.writeRefresh('refresh-a');
      expect(await vault.readRefresh(), 'refresh-a');

      await vault.writeRefresh(null);
      expect(await vault.readRefresh(), isNull);
    });
  });

  group('TokenStore', () {
    test('hydrate loads refresh from vault; not signed in until access set', () async {
      final vault = MemoryTokenVault();
      await vault.writeRefresh('stored-refresh');

      final store = TokenStore(vault: vault);
      expect(store.isSignedIn, isFalse);

      await store.hydrate();
      expect(store.refreshToken, 'stored-refresh');
      expect(store.accessToken, isNull);
      expect(store.isSignedIn, isFalse);

      store.setTokens(access: 'access', refresh: 'stored-refresh');
      expect(store.isSignedIn, isTrue);
    });

    test('persist writes refresh to vault', () async {
      final vault = MemoryTokenVault();
      final store = TokenStore(vault: vault);
      store.setTokens(access: 'a', refresh: 'r1');
      await store.persist();
      expect(await vault.readRefresh(), 'r1');
    });

    test('clear removes RAM tokens and vault entry', () async {
      final vault = MemoryTokenVault();
      final store = TokenStore(vault: vault);
      store.setTokens(access: 'a', refresh: 'r1');
      await store.persist();

      await store.clear();
      expect(store.accessToken, isNull);
      expect(store.refreshToken, isNull);
      expect(store.isSignedIn, isFalse);
      expect(await vault.readRefresh(), isNull);
    });
  });
}