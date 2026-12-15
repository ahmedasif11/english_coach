import 'package:flutter/material.dart';

/// Studio design tokens (T-104) — single source for colours, rhythm, and mono data type.
abstract final class StudioTokens {
  static const Color ground = Color(0xFF16130F);
  static const Color panel = Color(0xFF1F1B16);
  static const Color elevated = Color(0xFF272118);
  static const Color hairline = Color(0xFF332C22);
  static const Color text = Color(0xFFEDE6DA);
  static const Color muted = Color(0xFFA89C88);
  static const Color amber = Color(0xFFE8A33D);
  static const Color amberDim = Color(0xFF8A6526);
  static const Color errorClay = Color(0xFFC96A4A);
  static const Color successSage = Color(0xFF7E9B6B);

  static const double spaceUnit = 8;
  static const double contentMaxWidth = 640;
  static const double panelRadius = 8;
  static const double controlRadius = 6;
  static const double accentRuleWidth = 2;
  static const double minTapTarget = 44;

  static const Duration stateMotion = Duration(milliseconds: 140);
  static const Duration reedMotion = Duration(milliseconds: 180);

  static const List<String> monoFallback = ['monospace'];

  static TextStyle mono(BuildContext context, {Color? color, double? fontSize}) {
    final base = Theme.of(context).textTheme.bodyMedium ?? const TextStyle();
    return base.copyWith(
      fontFamilyFallback: monoFallback,
      color: color ?? text,
      fontSize: fontSize ?? 12,
      letterSpacing: 1.2,
      height: 1.35,
    );
  }

  static TextStyle monoUpper(BuildContext context, {Color? color}) {
    return mono(context, color: color ?? muted).copyWith(
      letterSpacing: 2,
      fontWeight: FontWeight.w500,
    );
  }

  static TextStyle prose(BuildContext context, {Color? color, double? fontSize}) {
    final base = Theme.of(context).textTheme.bodyLarge ?? const TextStyle();
    return base.copyWith(color: color ?? text, fontSize: fontSize, height: 1.5);
  }
}

/// Console panel: rounded card with optional left accent rule.
class ConsolePanel extends StatelessWidget {
  const ConsolePanel({
    super.key,
    required this.child,
    this.accentColor = StudioTokens.hairline,
    this.padding = const EdgeInsets.all(StudioTokens.spaceUnit * 2),
  });

  final Widget child;
  final Color accentColor;
  final EdgeInsetsGeometry padding;

  @override
  Widget build(BuildContext context) {
    return Container(
      width: double.infinity,
      decoration: BoxDecoration(
        color: StudioTokens.panel,
        borderRadius: BorderRadius.circular(StudioTokens.panelRadius),
        border: Border(
          left: BorderSide(color: accentColor, width: StudioTokens.accentRuleWidth),
        ),
      ),
      padding: padding,
      child: child,
    );
  }
}

class SectionLabel extends StatelessWidget {
  const SectionLabel(this.text, {super.key});

  final String text;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.only(bottom: StudioTokens.spaceUnit),
      child: Text(
        text.toUpperCase(),
        style: StudioTokens.monoUpper(context),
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
          padding: padding ?? const EdgeInsets.all(StudioTokens.spaceUnit * 2),
          child: child,
        ),
      ),
    );
  }
}