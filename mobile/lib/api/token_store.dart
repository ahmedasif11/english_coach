class TokenStore {
  String? accessToken;
  String? refreshToken;

  void setTokens({required String access, required String refresh}) {
    accessToken = access;
    refreshToken = refresh;
  }

  void clear() {
    accessToken = null;
    refreshToken = null;
  }

  bool get isSignedIn => accessToken != null && accessToken!.isNotEmpty;
}