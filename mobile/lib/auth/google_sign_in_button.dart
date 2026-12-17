export 'google_sign_in_button/shared.dart'
    show CoachGoogleButtonVariant, kGoogleMissingIdTokenMessage;

export 'google_sign_in_button/stub.dart'
    if (dart.library.js_util) 'google_sign_in_button/web.dart'
    if (dart.library.io) 'google_sign_in_button/mobile.dart';