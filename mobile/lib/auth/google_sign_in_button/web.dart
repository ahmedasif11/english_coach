import 'dart:async';

import 'package:flutter/material.dart';
import 'package:google_sign_in/google_sign_in.dart';
import 'package:google_sign_in_web/web_only.dart' as gsi_web;

import '../google_sign_in_port.dart';
import 'outlined.dart';
import 'shared.dart';

/// Web: GIS `renderButton` when no test port is injected; otherwise OutlinedButton.
class CoachGoogleSignInButton extends StatefulWidget {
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
  State<CoachGoogleSignInButton> createState() => _CoachGoogleSignInButtonState();
}

class _CoachGoogleSignInButtonState extends State<CoachGoogleSignInButton> {
  GoogleSignIn? _signIn;
  StreamSubscription<GoogleSignInAccount?>? _userSub;
  bool _handlingUser = false;

  @override
  void initState() {
    super.initState();
    if (widget.googleSignInPort != null) {
      return;
    }
    final signIn = createCoachGoogleSignIn(isWeb: true);
    _signIn = signIn;
  }

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    if (widget.googleSignInPort != null || _signIn == null) {
      return;
    }
    _userSub ??= _signIn!.onCurrentUserChanged.listen(_onCurrentUserChanged);
  }

  @override
  void dispose() {
    unawaited(_userSub?.cancel());
    super.dispose();
  }

  Future<void> _onCurrentUserChanged(GoogleSignInAccount? account) async {
    if (account == null || _handlingUser || widget.busy) {
      return;
    }
    _handlingUser = true;
    widget.onBusyChanged?.call(true);
    try {
      final auth = await account.authentication;
      final token = auth.idToken;
      if (token == null || token.isEmpty) {
        widget.onError?.call(kGoogleMissingIdTokenMessage);
        return;
      }
      await widget.onIdToken(token);
    } catch (e) {
      widget.onError?.call(_userMessage(e));
    } finally {
      _handlingUser = false;
      widget.onBusyChanged?.call(false);
    }
  }

  gsi_web.GSIButtonText _gsiText() {
    return switch (widget.variant) {
      CoachGoogleButtonVariant.continueWith =>
        gsi_web.GSIButtonText.continueWith,
      CoachGoogleButtonVariant.signUpWith => gsi_web.GSIButtonText.signupWith,
    };
  }

  @override
  Widget build(BuildContext context) {
    if (widget.googleSignInPort != null) {
      return buildOutlinedGoogleSignInButton(
        variant: widget.variant,
        enabled: widget.enabled,
        busy: widget.busy,
        googleSignInPort: widget.googleSignInPort,
        onIdToken: widget.onIdToken,
        onError: widget.onError,
        onBusyChanged: widget.onBusyChanged,
      );
    }

    final label = widget.variant.materialLabel;
    final gisButton = SizedBox(
      width: double.infinity,
      height: 44,
      child: gsi_web.renderButton(
        configuration: gsi_web.GSIButtonConfiguration(
          minimumWidth: 400,
          size: gsi_web.GSIButtonSize.large,
          text: _gsiText(),
        ),
      ),
    );

    final interactive = widget.enabled && !widget.busy;
    return Semantics(
      label: label,
      button: true,
      enabled: interactive,
      child: IgnorePointer(
        ignoring: !interactive,
        child: Opacity(
          opacity: interactive ? 1 : 0.38,
          child: gisButton,
        ),
      ),
    );
  }
}

String _userMessage(Object e) => 'Google sign-in failed. Try again.';