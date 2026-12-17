import 'package:flutter_secure_storage/flutter_secure_storage.dart';

/// Persists the refresh token outside RAM (Android keystore via secure storage).
abstract class TokenVault {
  Future<String?> readRefresh();

  /// Pass null to delete the stored refresh token.
  Future<void> writeRefresh(String? token);
}

class MemoryTokenVault implements TokenVault {
  String? _refresh;

  @override
  Future<String?> readRefresh() async => _refresh;

  @override
  Future<void> writeRefresh(String? token) async {
    _refresh = token;
  }
}

class SecureTokenVault implements TokenVault {
  SecureTokenVault({FlutterSecureStorage? storage})
      : _storage = storage ??
            const FlutterSecureStorage(
              aOptions: AndroidOptions(encryptedSharedPreferences: true),
            );

  static const _refreshKey = 'coach.refresh';

  final FlutterSecureStorage _storage;

  @override
  Future<String?> readRefresh() => _storage.read(key: _refreshKey);

  @override
  Future<void> writeRefresh(String? token) async {
    if (token == null || token.isEmpty) {
      await _storage.delete(key: _refreshKey);
    } else {
      await _storage.write(key: _refreshKey, value: token);
    }
  }
}