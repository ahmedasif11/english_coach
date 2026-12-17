import 'package:flutter/material.dart';

import '../google_sign_in_port.dart';
import 'shared.dart';

Future<void> runOutlinedGoogleSignIn({
  required GoogleSignInPort port,
  required Future<void> Function(String idToken) onIdToken,
  void Function(String message)? onError,
  void Function(bool busy)? onBusyChanged,
}) async {
  onBusyChanged?.call(true);
  try {
    String? token;
    try {
      token = await port.idToken();
    } catch (_) {
      onError?.call('Google sign-in failed. Try again.');
      return;
    }
    if (token == null) {
      return;
    }
    await onIdToken(token);
  } finally {
    onBusyChanged?.call(false);
  }
}

Widget buildOutlinedGoogleSignInButton({
  required CoachGoogleButtonVariant variant,
  required bool enabled,
  required bool busy,
  required GoogleSignInPort? googleSignInPort,
  required Future<void> Function(String idToken) onIdToken,
  void Function(String message)? onError,
  void Function(bool busy)? onBusyChanged,
}) {
  final label = variant.materialLabel;
  return Semantics(
    label: label,
    button: true,
    child: OutlinedButton.icon(
      onPressed: !enabled || busy
          ? null
          : () => runOutlinedGoogleSignIn(
                port: googleSignInPort ?? PluginGoogleSignInPort(),
                onIdToken: onIdToken,
                onError: onError,
                onBusyChanged: onBusyChanged,
              ),
      icon: const Icon(Icons.g_mobiledata, size: 28),
      label: Text(label),
    ),
  );
}