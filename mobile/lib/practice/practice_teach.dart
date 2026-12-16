import 'package:flutter/material.dart';

import '../theme/app_theme.dart';
import '../theme/tokens.dart';
import '../widgets/status_chip.dart';

List<String> teachSafeStrings(dynamic value, {int limit = 4}) {
  if (value is! List) {
    return [];
  }
  return value.whereType<String>().take(limit).toList();
}

List<String> teachCorrectExamples(dynamic examples) {
  if (examples == null || examples is! Map) {
    return [];
  }
  return teachSafeStrings(examples['correct']);
}

class PracticeTeachBlock extends StatelessWidget {
  const PracticeTeachBlock({
    super.key,
    required this.sections,
    required this.cardReviewed,
  });

  final Map<String, dynamic> sections;
  final bool cardReviewed;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final correctExamples = teachCorrectExamples(sections['examples']);
    final explain = sections['explain'];
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        if (!cardReviewed) ...[
          StatusChip(
            label: 'Draft card',
            confirmed: false,
            accentColor: StatusColors.attention,
          ),
          const SizedBox(height: AppSpacing.space12),
          Text(
            'The owner has not reviewed this teaching card yet.',
            style: theme.textTheme.bodySmall,
          ),
          const SizedBox(height: AppSpacing.space16),
        ],
        if (explain is Map) ...[
          if (explain['what'] is String)
            Text(
              explain['what'] as String,
              style: theme.textTheme.bodyLarge?.copyWith(
                color: AppColors.ink,
                fontSize: AppTypography.bodySize + 1,
              ),
            ),
          if (explain['when'] is List) ...[
            const SizedBox(height: AppSpacing.space12),
            ...((explain['when'] as List).map((line) {
              return Padding(
                padding: const EdgeInsets.only(bottom: AppSpacing.space8),
                child: Row(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Padding(
                      padding: const EdgeInsets.only(top: 2),
                      child: Icon(
                        Icons.circle,
                        size: 6,
                        color: AppColors.accent,
                        semanticLabel: 'Bullet',
                      ),
                    ),
                    const SizedBox(width: AppSpacing.space12),
                    Expanded(
                      child: Text(
                        line.toString(),
                        style: theme.textTheme.bodyMedium,
                      ),
                    ),
                  ],
                ),
              );
            })),
          ],
        ],
        if (correctExamples.isNotEmpty) ...[
          const SizedBox(height: AppSpacing.space24),
          Text(
            'CORRECT EXAMPLES',
            style: theme.textTheme.labelMedium?.copyWith(
              color: AppColors.inkMuted,
              letterSpacing: 0.6,
              fontWeight: FontWeight.w600,
            ),
          ),
          const SizedBox(height: AppSpacing.space12),
          ...correctExamples.map((sentence) {
            return Padding(
              padding: const EdgeInsets.only(bottom: AppSpacing.space12),
              child: Container(
                width: double.infinity,
                padding: const EdgeInsets.all(AppSpacing.space16),
                decoration: BoxDecoration(
                  color: AppColors.surfaceRaised,
                  borderRadius: BorderRadius.circular(AppRadius.radiusMd),
                  border: Border.all(color: AppColors.hairline),
                ),
                child: Text(
                  sentence,
                  style: AppTheme.quoteStyle(),
                ),
              ),
            );
          }),
        ],
      ],
    );
  }
}