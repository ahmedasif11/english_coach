/// Which Google button copy to show (GIS text on web, Material label on mobile).
enum CoachGoogleButtonVariant {
  continueWith,
  signUpWith,
}

extension CoachGoogleButtonVariantLabels on CoachGoogleButtonVariant {
  String get materialLabel => switch (this) {
        CoachGoogleButtonVariant.continueWith => 'Continue with Google',
        CoachGoogleButtonVariant.signUpWith => 'Sign up with Google',
      };
}

/// User-facing message when GIS/auth returns no JWT.
const String kGoogleMissingIdTokenMessage =
    'Google did not return a sign-in token. Try again.';