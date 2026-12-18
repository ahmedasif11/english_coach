import 'package:flutter/material.dart';

import '../theme/app_theme.dart';
import '../theme/tokens.dart';

/// Screen title: an optional small line above a serif heading.
class ScreenHeading extends StatelessWidget {
  const ScreenHeading({
    super.key,
    required this.title,
    this.eyebrow,
    this.size = 30,
  });

  final String title;
  final String? eyebrow;
  final double size;

  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        if (eyebrow != null) ...[
          Text(
            eyebrow!,
            style: const TextStyle(
              fontSize: AppTypography.labelSize,
              fontWeight: AppTypography.labelWeight,
              color: AppColors.inkMuted,
              height: AppTypography.lineHeight,
              letterSpacing: 0.2,
            ),
          ),
          const SizedBox(height: AppSpacing.space4),
        ],
        Text(title, style: AppTheme.serif(fontSize: size)),
      ],
    );
  }
}

/// Small label that introduces a group of rows or fields.
class GroupLabel extends StatelessWidget {
  const GroupLabel(this.text, {super.key, this.trailing});

  final String text;
  final String? trailing;

  @override
  Widget build(BuildContext context) {
    return Row(
      crossAxisAlignment: CrossAxisAlignment.baseline,
      textBaseline: TextBaseline.alphabetic,
      children: [
        Text(
          text,
          style: const TextStyle(
            fontSize: AppTypography.labelSize,
            fontWeight: FontWeight.w600,
            color: AppColors.inkMuted,
            height: AppTypography.lineHeight,
            letterSpacing: 0.3,
          ),
        ),
        if (trailing != null) ...[
          const SizedBox(width: AppSpacing.space8),
          Text(
            trailing!,
            style: const TextStyle(
              fontSize: AppTypography.captionSize,
              color: AppColors.inkMuted,
              height: AppTypography.lineHeight,
            ),
          ),
        ],
      ],
    );
  }
}

/// Icon + label status. Colour is never the only signal.
class InlineStatus extends StatelessWidget {
  const InlineStatus({
    super.key,
    required this.icon,
    required this.label,
    required this.color,
    this.size = 16,
    this.textSize = AppTypography.labelSize,
  });

  final IconData icon;
  final String label;
  final Color color;
  final double size;
  final double textSize;

  @override
  Widget build(BuildContext context) {
    return Row(
      mainAxisSize: MainAxisSize.min,
      children: [
        Icon(icon, size: size, color: color),
        const SizedBox(width: 6),
        Flexible(
          child: Text(
            label,
            style: TextStyle(
              fontSize: textSize,
              fontWeight: AppTypography.labelWeight,
              color: color,
              height: AppTypography.lineHeight,
            ),
          ),
        ),
      ],
    );
  }
}

/// A row on ruled paper: hairline underneath, optional hairline on top.
class RuledRow extends StatelessWidget {
  const RuledRow({
    super.key,
    required this.child,
    this.onTap,
    this.topRule = false,
    this.padding = const EdgeInsets.symmetric(vertical: 14),
  });

  final Widget child;
  final VoidCallback? onTap;
  final bool topRule;
  final EdgeInsetsGeometry padding;

  @override
  Widget build(BuildContext context) {
    const side = BorderSide(color: AppColors.hairline);
    final content = Padding(padding: padding, child: child);
    return DecoratedBox(
      decoration: BoxDecoration(
        border: Border(
          top: topRule ? side : BorderSide.none,
          bottom: side,
        ),
      ),
      child: onTap == null
          ? content
          : InkWell(
              onTap: onTap,
              child: ConstrainedBox(
                constraints:
                    const BoxConstraints(minHeight: StudioTokens.minTapTarget),
                child: content,
              ),
            ),
    );
  }
}

/// Navigation row: title, one muted line, chevron.
class NavRow extends StatelessWidget {
  const NavRow({
    super.key,
    required this.title,
    required this.subtitle,
    required this.onTap,
    this.topRule = false,
  });

  final String title;
  final String subtitle;
  final VoidCallback onTap;
  final bool topRule;

  @override
  Widget build(BuildContext context) {
    return RuledRow(
      onTap: onTap,
      topRule: topRule,
      child: Row(
        children: [
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  title,
                  style: const TextStyle(
                    fontSize: AppTypography.bodySize,
                    fontWeight: FontWeight.w600,
                    color: AppColors.ink,
                    height: AppTypography.lineHeight,
                  ),
                ),
                Text(
                  subtitle,
                  style: const TextStyle(
                    fontSize: AppTypography.labelSize,
                    color: AppColors.inkMuted,
                    height: AppTypography.lineHeight,
                  ),
                ),
              ],
            ),
          ),
          const Icon(Icons.chevron_right, color: AppColors.inkMuted),
        ],
      ),
    );
  }
}
