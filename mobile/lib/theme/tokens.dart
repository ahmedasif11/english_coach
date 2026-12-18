import 'package:flutter/material.dart';

// ——— "A quiet studio" design tokens ———

/// Light palette (default app chrome).
abstract final class AppColors {
  static const Color canvas = Color(0xFFFAF7F2);
  static const Color surface = Color(0xFFFFFFFF);
  static const Color surfaceRaised = Color(0xFFF3EEE6);
  static const Color hairline = Color(0xFFE6DFD3);
  static const Color ink = Color(0xFF1E1B17);
  static const Color inkMuted = Color(0xFF6B6358);
  static const Color accent = Color(0xFF107A6B);
  static const Color accentPressed = Color(0xFF0C5F54);
  static const Color onAccent = Color(0xFFFFFFFF);
}

/// Talk screen — listening room (dark immersive).
abstract final class TalkNightColors {
  static const Color nightGround = Color(0xFF0E1420);
  static const Color nightSurface = Color(0xFF141C2B);
  static const Color nightText = Color(0xFFEAF0F8);
  static const Color nightTextMuted = Color(0xFF93A0B4);
  static const Color voiceGlow = Color(0xFF5FD3C4);
}

/// Semantic status — always pair with icon + label (never color-only).
abstract final class StatusColors {
  static const Color positive = Color(0xFF2E7D5B);
  static const Color attention = Color(0xFFC9742A);
  static const Color info = Color(0xFF3B6FB0);
  static const Color error = Color(0xFFB3402F);

  static Color positiveTint([double alpha = 0.12]) =>
      positive.withValues(alpha: alpha);
  static Color attentionTint([double alpha = 0.12]) =>
      attention.withValues(alpha: alpha);
  static Color infoTint([double alpha = 0.12]) => info.withValues(alpha: alpha);
  static Color errorTint([double alpha = 0.12]) => error.withValues(alpha: alpha);
}

abstract final class AppSpacing {
  static const double space4 = 4;
  static const double space8 = 8;
  static const double space12 = 12;
  static const double space16 = 16;
  static const double space24 = 24;
  static const double space32 = 32;
}

abstract final class AppRadius {
  static const double radiusSm = 8;
  static const double radiusMd = 10;
  static const double radiusLg = 14;
  static const double radiusPill = 999;
}

abstract final class AppTypography {
  static const double displaySize = 30;
  static const double titleSize = 22;
  static const double bodySize = 16;
  static const double labelSize = 13;
  static const double captionSize = 12;
  static const double lineHeight = 1.4;

  static const FontWeight displayWeight = FontWeight.w600;
  static const FontWeight titleWeight = FontWeight.w600;
  static const FontWeight bodyWeight = FontWeight.w400;
  static const FontWeight labelWeight = FontWeight.w500;
  static const FontWeight captionWeight = FontWeight.w400;
}

/// Legacy alias surface — maps old Studio names to the new quiet-studio tokens.
abstract final class StudioTokens {
  static const Color ground = AppColors.canvas;
  static const Color panel = AppColors.surface;
  static const Color elevated = AppColors.surfaceRaised;
  static const Color hairline = AppColors.hairline;
  static const Color text = AppColors.ink;
  static const Color muted = AppColors.inkMuted;
  static const Color amber = AppColors.accent;
  static const Color amberDim = AppColors.accentPressed;
  static const Color errorClay = StatusColors.error;
  static const Color successSage = StatusColors.positive;

  static const double spaceUnit = AppSpacing.space8;
  static const double contentMaxWidth = 640;
  static const double panelRadius = AppRadius.radiusSm;
  static const double controlRadius = AppRadius.radiusMd;
  static const double accentRuleWidth = 2;
  static const double minTapTarget = 48;

  static const Duration stateMotion = Duration(milliseconds: 140);
  static const Duration reedMotion = Duration(milliseconds: 180);

  static const List<String> monoFallback = <String>[];

  static TextStyle mono(BuildContext context, {Color? color, double? fontSize}) {
    final base = Theme.of(context).textTheme.labelMedium ?? const TextStyle();
    return base.copyWith(
      color: color ?? AppColors.ink,
      fontSize: fontSize ?? AppTypography.captionSize,
      fontWeight: AppTypography.labelWeight,
      height: AppTypography.lineHeight,
      letterSpacing: 0.2,
    );
  }

  static TextStyle monoUpper(BuildContext context, {Color? color}) {
    return mono(context, color: color ?? AppColors.inkMuted).copyWith(
      letterSpacing: 0.6,
      fontWeight: FontWeight.w600,
    );
  }

  static TextStyle prose(BuildContext context, {Color? color, double? fontSize}) {
    final base = Theme.of(context).textTheme.bodyLarge ?? const TextStyle();
    return base.copyWith(
      color: color ?? AppColors.ink,
      fontSize: fontSize ?? AppTypography.bodySize,
      height: AppTypography.lineHeight,
    );
  }
}

/// A slip of paper: white, square-cornered, with a rule down the left edge.
/// The rule is hairline by default and carries a status colour when given one.
class ConsolePanel extends StatelessWidget {
  const ConsolePanel({
    super.key,
    required this.child,
    this.accentColor = AppColors.hairline,
    this.padding = const EdgeInsets.fromLTRB(
      AppSpacing.space16,
      AppSpacing.space12,
      AppSpacing.space16,
      AppSpacing.space12,
    ),
  });

  final Widget child;
  final Color accentColor;
  final EdgeInsetsGeometry padding;

  @override
  Widget build(BuildContext context) {
    return Container(
      width: double.infinity,
      decoration: BoxDecoration(
        color: AppColors.surface,
        border: Border(
          left: BorderSide(color: accentColor, width: 3),
          top: const BorderSide(color: AppColors.hairline),
          right: const BorderSide(color: AppColors.hairline),
          bottom: const BorderSide(color: AppColors.hairline),
        ),
      ),
      padding: padding,
      child: child,
    );
  }
}

/// Heading for a block of content (serif, sentence case).
class SectionLabel extends StatelessWidget {
  const SectionLabel(this.text, {super.key});

  final String text;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.only(
        top: AppSpacing.space8,
        bottom: AppSpacing.space8,
      ),
      child: Text(
        text,
        style: const TextStyle(
          fontFamily: 'Georgia',
          fontFamilyFallback: ['Times New Roman', 'serif'],
          fontSize: 19,
          fontWeight: FontWeight.w600,
          color: AppColors.ink,
          height: 1.25,
        ),
      ),
    );
  }
}

/// Centres content up to [StudioTokens.contentMaxWidth].
class StudioContent extends StatelessWidget {
  const StudioContent({super.key, required this.child, this.padding});

  final Widget child;
  final EdgeInsetsGeometry? padding;

  @override
  Widget build(BuildContext context) {
    return Align(
      alignment: Alignment.topCenter,
      child: ConstrainedBox(
        constraints: const BoxConstraints(maxWidth: StudioTokens.contentMaxWidth),
        child: Padding(
          padding: padding ?? const EdgeInsets.all(AppSpacing.space16),
          child: child,
        ),
      ),
    );
  }
}