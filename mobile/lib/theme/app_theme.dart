import 'package:flutter/material.dart';

import 'tokens.dart';

ThemeData studioAppTheme() {
  const scheme = ColorScheme(
    brightness: Brightness.dark,
    primary: StudioTokens.amber,
    onPrimary: StudioTokens.ground,
    secondary: StudioTokens.amberDim,
    onSecondary: StudioTokens.text,
    error: StudioTokens.errorClay,
    onError: StudioTokens.ground,
    surface: StudioTokens.panel,
    onSurface: StudioTokens.text,
  );

  final base = ThemeData(
    useMaterial3: true,
    brightness: Brightness.dark,
    colorScheme: scheme,
    scaffoldBackgroundColor: StudioTokens.ground,
    canvasColor: StudioTokens.ground,
    dividerColor: StudioTokens.hairline,
    splashColor: StudioTokens.amber.withValues(alpha: 0.12),
    highlightColor: StudioTokens.amber.withValues(alpha: 0.08),
  );

  return base.copyWith(
    appBarTheme: const AppBarTheme(
      backgroundColor: StudioTokens.ground,
      foregroundColor: StudioTokens.text,
      elevation: 0,
      scrolledUnderElevation: 0,
      centerTitle: false,
    ),
    textTheme: TextTheme(
      displayLarge: TextStyle(color: scheme.onSurface, height: 1.3),
      headlineMedium: TextStyle(
        color: scheme.onSurface,
        fontSize: 22,
        fontWeight: FontWeight.w600,
        height: 1.3,
      ),
      titleLarge: TextStyle(
        color: scheme.onSurface,
        fontSize: 18,
        fontWeight: FontWeight.w600,
      ),
      bodyLarge: TextStyle(color: scheme.onSurface, fontSize: 16, height: 1.5),
      bodyMedium: TextStyle(color: scheme.onSurface, fontSize: 14, height: 1.45),
      labelLarge: TextStyle(
        color: scheme.onSurface,
        fontSize: 14,
        fontWeight: FontWeight.w600,
        fontFamilyFallback: StudioTokens.monoFallback,
        letterSpacing: 1,
      ),
    ),
    inputDecorationTheme: InputDecorationTheme(
      filled: true,
      fillColor: StudioTokens.elevated,
      contentPadding: const EdgeInsets.symmetric(horizontal: 12, vertical: 14),
      border: OutlineInputBorder(
        borderRadius: BorderRadius.circular(StudioTokens.controlRadius),
        borderSide: const BorderSide(color: StudioTokens.hairline),
      ),
      enabledBorder: OutlineInputBorder(
        borderRadius: BorderRadius.circular(StudioTokens.controlRadius),
        borderSide: const BorderSide(color: StudioTokens.hairline),
      ),
      focusedBorder: OutlineInputBorder(
        borderRadius: BorderRadius.circular(StudioTokens.controlRadius),
        borderSide: const BorderSide(color: StudioTokens.amber, width: 2),
      ),
      labelStyle: TextStyle(
        color: StudioTokens.muted,
        fontFamilyFallback: StudioTokens.monoFallback,
        fontSize: 12,
        letterSpacing: 1,
      ),
      hintStyle: TextStyle(color: StudioTokens.muted.withValues(alpha: 0.8)),
    ),
    elevatedButtonTheme: ElevatedButtonThemeData(
      style: ElevatedButton.styleFrom(
        backgroundColor: StudioTokens.amber,
        foregroundColor: StudioTokens.ground,
        minimumSize: const Size(64, StudioTokens.minTapTarget),
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(StudioTokens.controlRadius),
        ),
      ),
    ),
    filledButtonTheme: FilledButtonThemeData(
      style: FilledButton.styleFrom(
        backgroundColor: StudioTokens.amber,
        foregroundColor: StudioTokens.ground,
        minimumSize: const Size(64, StudioTokens.minTapTarget),
        padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 12),
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(StudioTokens.controlRadius),
        ),
      ),
    ),
    outlinedButtonTheme: OutlinedButtonThemeData(
      style: OutlinedButton.styleFrom(
        foregroundColor: StudioTokens.text,
        minimumSize: const Size(64, StudioTokens.minTapTarget),
        side: const BorderSide(color: StudioTokens.hairline),
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(StudioTokens.controlRadius),
        ),
      ),
    ),
    textButtonTheme: TextButtonThemeData(
      style: TextButton.styleFrom(
        foregroundColor: StudioTokens.amber,
        minimumSize: const Size(64, StudioTokens.minTapTarget),
      ),
    ),
    switchTheme: SwitchThemeData(
      thumbColor: WidgetStateProperty.resolveWith((states) {
        if (states.contains(WidgetState.selected)) {
          return StudioTokens.amber;
        }
        return StudioTokens.muted;
      }),
      trackColor: WidgetStateProperty.resolveWith((states) {
        if (states.contains(WidgetState.selected)) {
          return StudioTokens.amberDim.withValues(alpha: 0.5);
        }
        return StudioTokens.elevated;
      }),
    ),
    cardTheme: CardThemeData(
      color: StudioTokens.panel,
      elevation: 0,
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(StudioTokens.panelRadius),
        side: const BorderSide(color: StudioTokens.hairline),
      ),
    ),
    focusColor: StudioTokens.amber.withValues(alpha: 0.35),
    hoverColor: StudioTokens.amber.withValues(alpha: 0.08),
  );
}