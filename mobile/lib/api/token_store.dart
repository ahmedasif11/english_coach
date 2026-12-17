import 'token_vault.dart';

class TokenStore {
  TokenStore({TokenVault? vault}) : _vault = vault ?? MemoryTokenVault();

  final TokenVault _vault;

  String? accessToken;
  String? refreshToken;

  void setTokens({required String access, required String refresh}) {
    accessToken = access;
    refreshToken = refresh;
  }

  Future<void> hydrate() async {
    accessToken = null;
    refreshToken = await _vault.readRefresh();
  }

  Future<void> persist() async {
    await _vault.writeRefresh(refreshToken);
  }

  Future<void> clear() async {
    accessToken = null;
    refreshToken = null;
    await _vault.writeRefresh(null);
  }

  bool get isSignedIn => accessToken != null && accessToken!.isNotEmpty;
}