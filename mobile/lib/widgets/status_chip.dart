import 'package:flutter/material.dart';

import '../theme/tokens.dart';

/// Small status tag. Label and icon carry the meaning; colour only reinforces.
/// Confirmed = solid tint, suspected = outline only.
class StatusChip extends StatelessWidget {
  const StatusChip({
    super.key,
    required this.label,
    this.confirmed = true,
    this.accentColor,
  });

  final String label;
  final bool confirmed;
  final Color? accentColor;

  @override
  Widget build(BuildContext context) {
    final color = accentColor ?? (confirmed ? StudioTokens.successSage : StudioTokens.amberDim);

    return Semantics(
      label: label,
      child: Container(
        padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
        decoration: BoxDecoration(
          color: confirmed ? color.withValues(alpha: 0.12) : Colors.transparent,
          border: confirmed ? null : Border.all(color: color),
          borderRadius: BorderRadius.circular(AppRadius.radiusSm - 2),
        ),
        child: Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(
              confirmed ? Icons.check_circle_outline : Icons.edit_note_outlined,
              size: 14,
              color: color,
              semanticLabel: confirmed ? 'Confirmed' : 'Suspected',
            ),
            const SizedBox(width: 6),
            Text(
              label,
              style: TextStyle(
                fontSize: AppTypography.captionSize,
                fontWeight: AppTypography.labelWeight,
                color: AppColors.ink,
                height: AppTypography.lineHeight,
              ),
            ),
          ],
        ),
      ),
    );
  }
}
