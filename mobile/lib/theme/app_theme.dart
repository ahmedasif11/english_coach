import 'package:flutter/material.dart';

import 'tokens.dart';

/// Material themes for English Coach ("a quiet studio").
abstract final class AppTheme {
  static const List<String> _quoteFallback = [
    'Georgia',
    'Times New Roman',
    'serif',
  ];

  /// Serif style for Review quoted speech (offline-safe, no assets).
  static TextStyle quoteStyle({Color? color, double? fontSize}) {
    return TextStyle(
      fontFamily: 'Georgia',
      fontFamilyFallback: _quoteFallback,
      color: color ?? AppColors.ink,
      fontSize: fontSize ?? AppTypography.bodySize,
      height: AppTypography.lineHeight,
      fontStyle: FontStyle.italic,
    );
  }

  /// Serif for headings and anything the coach "says" or the learner reads
  /// closely. System serif only, so nothing has to be bundled.
  static TextStyle serif({
    Color? color,
    double? fontSize,
    FontWeight? fontWeight,
    double? height,
    FontStyle? fontStyle,
    double? letterSpacing,
  }) {
    return TextStyle(
      fontFamily: 'Georgia',
      fontFamilyFallback: _quoteFallback,
      color: color ?? AppColors.ink,
      fontSize: fontSize ?? AppTypography.titleSize,
      fontWeight: fontWeight ?? FontWeight.w600,
      height: height ?? 1.25,
      fontStyle: fontStyle,
      letterSpacing: letterSpacing,
    );
  }

  static ThemeData get light => _buildLight();

  static ThemeData get talkTheme => _buildTalk();

  static ThemeData _buildLight() {
    final scheme = ColorScheme.fromSeed(
      seedColor: AppColors.accent,
      brightness: Brightness.light,
    ).copyWith(
      primary: AppColors.accent,
      onPrimary: AppColors.onAccent,
      primaryContainer: AppColors.surfaceRaised,
      onPrimaryContainer: AppColors.ink,
      secondary: AppColors.accentPressed,
      onSecondary: AppColors.onAccent,
      surface: AppColors.surface,
      onSurface: AppColors.ink,
      onSurfaceVariant: AppColors.inkMuted,
      outline: AppColors.hairline,
      outlineVariant: AppColors.hairline,
      error: StatusColors.error,
      onError: AppColors.onAccent,
      errorContainer: StatusColors.errorTint(0.14),
      onErrorContainer: StatusColors.error,
    );

    final textTheme = _sansTextTheme(scheme);

    final base = ThemeData(
      useMaterial3: true,
      brightness: Brightness.light,
      colorScheme: scheme,
      scaffoldBackgroundColor: AppColors.canvas,
      canvasColor: AppColors.canvas,
      dividerColor: AppColors.hairline,
      textTheme: textTheme,
      splashColor: AppColors.accent.withValues(alpha: 0.12),
      highlightColor: AppColors.accent.withValues(alpha: 0.08),
    );

    return base.copyWith(
      appBarTheme: AppBarTheme(
        backgroundColor: AppColors.canvas,
        foregroundColor: AppColors.ink,
        elevation: 0,
        scrolledUnderElevation: 0,
        centerTitle: false,
        titleTextStyle: serif(fontSize: 22, color: AppColors.ink),
      ),
      inputDecorationTheme: InputDecorationTheme(
        filled: true,
        fillColor: AppColors.surfaceRaised,
        contentPadding: const EdgeInsets.symmetric(
          horizontal: AppSpacing.space16,
          vertical: AppSpacing.space12,
        ),
        border: OutlineInputBorder(
          borderRadius: BorderRadius.circular(AppRadius.radiusMd),
          borderSide: const BorderSide(color: AppColors.hairline),
        ),
        enabledBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(AppRadius.radiusMd),
          borderSide: const BorderSide(color: AppColors.hairline),
        ),
        focusedBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(AppRadius.radiusMd),
          borderSide: const BorderSide(color: AppColors.accent, width: 2),
        ),
        labelStyle: TextStyle(
          color: AppColors.inkMuted,
          fontSize: AppTypography.labelSize,
          fontWeight: AppTypography.labelWeight,
          height: AppTypography.lineHeight,
        ),
        hintStyle: TextStyle(
          color: AppColors.inkMuted.withValues(alpha: 0.85),
          height: AppTypography.lineHeight,
        ),
      ),
      filledButtonTheme: FilledButtonThemeData(
        style: FilledButton.styleFrom(
          backgroundColor: AppColors.accent,
          foregroundColor: AppColors.onAccent,
          disabledBackgroundColor: AppColors.hairline,
          disabledForegroundColor: AppColors.inkMuted,
          minimumSize: const Size(64, StudioTokens.minTapTarget),
          padding: const EdgeInsets.symmetric(
            horizontal: AppSpacing.space24,
            vertical: AppSpacing.space12,
          ),
          shape: RoundedRectangleBorder(
            borderRadius: BorderRadius.circular(AppRadius.radiusMd),
          ),
          textStyle: textTheme.labelLarge,
        ).copyWith(
          overlayColor: WidgetStateProperty.resolveWith((states) {
            if (states.contains(WidgetState.pressed)) {
              return AppColors.accentPressed.withValues(alpha: 0.35);
            }
            return null;
          }),
          backgroundColor: WidgetStateProperty.resolveWith((states) {
            if (states.contains(WidgetState.disabled)) {
              return AppColors.hairline;
            }
            if (states.contains(WidgetState.pressed)) {
              return AppColors.accentPressed;
            }
            return AppColors.accent;
          }),
        ),
      ),
      elevatedButtonTheme: ElevatedButtonThemeData(
        style: ElevatedButton.styleFrom(
          backgroundColor: AppColors.accent,
          foregroundColor: AppColors.onAccent,
          minimumSize: const Size(64, StudioTokens.minTapTarget),
          padding: const EdgeInsets.symmetric(
            horizontal: AppSpacing.space24,
            vertical: AppSpacing.space12,
          ),
          shape: RoundedRectangleBorder(
            borderRadius: BorderRadius.circular(AppRadius.radiusMd),
          ),
        ),
      ),
      outlinedButtonTheme: OutlinedButtonThemeData(
        style: OutlinedButton.styleFrom(
          foregroundColor: AppColors.accent,
          minimumSize: const Size(64, StudioTokens.minTapTarget),
          side: const BorderSide(color: AppColors.hairline),
          padding: const EdgeInsets.symmetric(
            horizontal: AppSpacing.space16,
            vertical: AppSpacing.space12,
          ),
          shape: RoundedRectangleBorder(
            borderRadius: BorderRadius.circular(AppRadius.radiusMd),
          ),
        ),
      ),
      textButtonTheme: TextButtonThemeData(
        style: TextButton.styleFrom(
          foregroundColor: AppColors.accent,
          minimumSize: const Size(64, StudioTokens.minTapTarget),
          padding: const EdgeInsets.symmetric(
            horizontal: AppSpacing.space12,
            vertical: AppSpacing.space8,
          ),
        ),
      ),
      switchTheme: SwitchThemeData(
        thumbColor: WidgetStateProperty.resolveWith((states) {
          if (states.contains(WidgetState.selected)) {
            return AppColors.onAccent;
          }
          return AppColors.inkMuted;
        }),
        trackColor: WidgetStateProperty.resolveWith((states) {
          if (states.contains(WidgetState.selected)) {
            return AppColors.accent;
          }
          return AppColors.surfaceRaised;
        }),
      ),
      cardTheme: CardThemeData(
        color: AppColors.surface,
        elevation: 0,
        margin: EdgeInsets.zero,
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(AppRadius.radiusMd),
          side: const BorderSide(color: AppColors.hairline),
        ),
      ),
      dividerTheme: const DividerThemeData(
        color: AppColors.hairline,
        thickness: 1,
        space: 1,
      ),
      focusColor: AppColors.accent.withValues(alpha: 0.35),
      hoverColor: AppColors.accent.withValues(alpha: 0.08),
    );
  }

  static ThemeData _buildTalk() {
    final scheme = ColorScheme(
      brightness: Brightness.dark,
      primary: TalkNightColors.voiceGlow,
      onPrimary: TalkNightColors.nightGround,
      secondary: AppColors.accent,
      onSecondary: AppColors.onAccent,
      surface: TalkNightColors.nightSurface,
      onSurface: TalkNightColors.nightText,
      onSurfaceVariant: TalkNightColors.nightTextMuted,
      outline: TalkNightColors.nightTextMuted.withValues(alpha: 0.35),
      error: StatusColors.error,
      onError: AppColors.onAccent,
    );

    final textTheme = _sansTextTheme(scheme);

    return ThemeData(
      useMaterial3: true,
      brightness: Brightness.dark,
      colorScheme: scheme,
      scaffoldBackgroundColor: TalkNightColors.nightGround,
      canvasColor: TalkNightColors.nightGround,
      dividerColor: TalkNightColors.nightTextMuted.withValues(alpha: 0.25),
      textTheme: textTheme,
      appBarTheme: AppBarTheme(
        backgroundColor: TalkNightColors.nightGround,
        foregroundColor: TalkNightColors.nightText,
        elevation: 0,
        scrolledUnderElevation: 0,
      ),
      cardTheme: CardThemeData(
        color: TalkNightColors.nightSurface,
        elevation: 0,
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(AppRadius.radiusMd),
          side: BorderSide(
            color: TalkNightColors.nightTextMuted.withValues(alpha: 0.2),
          ),
        ),
      ),
      filledButtonTheme: FilledButtonThemeData(
        style: FilledButton.styleFrom(
          backgroundColor: TalkNightColors.voiceGlow,
          foregroundColor: TalkNightColors.nightGround,
          minimumSize: const Size(64, StudioTokens.minTapTarget),
          padding: const EdgeInsets.symmetric(
            horizontal: AppSpacing.space24,
            vertical: AppSpacing.space12,
          ),
          shape: RoundedRectangleBorder(
            borderRadius: BorderRadius.circular(AppRadius.radiusMd),
          ),
        ),
      ),
    );
  }

  static TextTheme _sansTextTheme(ColorScheme scheme) {
    final color = scheme.onSurface;
    final muted = scheme.onSurfaceVariant;

    TextStyle base({
      required double size,
      FontWeight weight = AppTypography.bodyWeight,
      Color? c,
    }) {
      return TextStyle(
        color: c ?? color,
        fontSize: size,
        fontWeight: weight,
        height: AppTypography.lineHeight,
      );
    }

    TextStyle sf(TextStyle t) => t.copyWith(
          fontFamily: 'Georgia',
          fontFamilyFallback: _quoteFallback,
          height: 1.25,
        );

    return TextTheme(
      displayLarge: sf(base(
        size: AppTypography.displaySize,
        weight: AppTypography.displayWeight,
      )),
      displayMedium: sf(base(
        size: AppTypography.titleSize + 4,
        weight: AppTypography.displayWeight,
      )),
      displaySmall: sf(base(
        size: AppTypography.titleSize + 2,
        weight: AppTypography.titleWeight,
      )),
      headlineLarge: sf(base(
        size: AppTypography.titleSize,
        weight: AppTypography.titleWeight,
      )),
      headlineMedium: sf(base(
        size: AppTypography.titleSize,
        weight: AppTypography.titleWeight,
      )),
      headlineSmall: sf(base(
        size: AppTypography.bodySize + 2,
        weight: AppTypography.titleWeight,
      )),
      titleLarge: base(
        size: AppTypography.bodySize + 2,
        weight: AppTypography.titleWeight,
      ),
      titleMedium: base(
        size: AppTypography.bodySize,
        weight: AppTypography.labelWeight,
      ),
      titleSmall: base(
        size: AppTypography.labelSize,
        weight: AppTypography.labelWeight,
      ),
      bodyLarge: base(size: AppTypography.bodySize),
      bodyMedium: base(size: AppTypography.labelSize),
      bodySmall: base(size: AppTypography.captionSize, c: muted),
      labelLarge: base(
        size: AppTypography.labelSize,
        weight: AppTypography.labelWeight,
      ),
      labelMedium: base(
        size: AppTypography.captionSize,
        weight: AppTypography.labelWeight,
      ),
      labelSmall: base(
        size: AppTypography.captionSize,
        weight: AppTypography.captionWeight,
        c: muted,
      ),
    );
  }
}

/// Legacy entry — [main.dart] uses this until screens adopt [AppTheme.light].
ThemeData studioAppTheme() => AppTheme.light;