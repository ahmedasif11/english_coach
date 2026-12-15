import 'package:flutter/material.dart';

import '../theme/tokens.dart';

/// Mono status chip — label is primary; colour and shape distinguish confirmed vs suspected.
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
    final mono = StudioTokens.mono(context, fontSize: 11);

    return Semantics(
      label: label,
      child: Container(
        padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
        decoration: BoxDecoration(
          color: confirmed ? color.withValues(alpha: 0.15) : Colors.transparent,
          border: confirmed ? null : Border.all(color: color),
          borderRadius: BorderRadius.circular(StudioTokens.controlRadius),
        ),
        child: Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(
              confirmed ? Icons.square : Icons.crop_square,
              size: 10,
              color: color,
              semanticLabel: confirmed ? 'Confirmed' : 'Suspected',
            ),
            const SizedBox(width: 6),
            Text(label.toUpperCase(), style: mono.copyWith(color: StudioTokens.text)),
          ],
        ),
      ),
    );
  }
}