import 'package:flutter/material.dart';

import '../google_sign_in_port.dart';
import 'outlined.dart';
import 'shared.dart';

/// Native mobile: Material OutlinedButton + `GoogleSignIn.signIn()` via [GoogleSignInPort].
class CoachGoogleSignInButton extends StatelessWidget {
  const CoachGoogleSignInButton({
    super.key,
    required this.variant,
    required this.enabled,
    required this.busy,
    this.googleSignInPort,
    required this.onIdToken,
    this.onError,
    this.onBusyChanged,
  });

  final CoachGoogleButtonVariant variant;
  final bool enabled;
  final bool busy;
  final GoogleSignInPort? googleSignInPort;
  final Future<void> Function(String idToken) onIdToken;
  final void Function(String message)? onError;
  final void Function(bool busy)? onBusyChanged;

  @override
  Widget build(BuildContext context) {
    return buildOutlinedGoogleSignInButton(
      variant: variant,
      enabled: enabled,
      busy: busy,
      googleSignInPort: googleSignInPort,
      onIdToken: onIdToken,
      onError: onError,
      onBusyChanged: onBusyChanged,
    );
  }
}