import 'package:flutter/material.dart';

import '../theme/app_theme.dart';
import '../theme/tokens.dart';

enum StateViewKind { loading, error, empty, jobRunning }

/// Shared loading / error / empty / job-running presentation.
///
/// Plain on purpose: a sentence, a thin rule, at most one action. No
/// illustrations, no boxed panels.
class StateView extends StatelessWidget {
  const StateView.loading({super.key, this.message = 'Loading'})
      : kind = StateViewKind.loading,
        errorMessage = null,
        emptyMessage = null,
        onRetry = null,
        onEmptyAction = null,
        emptyActionLabel = null,
        progressPercent = null;

  const StateView.error({
    super.key,
    required this.errorMessage,
    this.onRetry,
  })  : kind = StateViewKind.error,
        message = 'Error',
        emptyMessage = null,
        onEmptyAction = null,
        emptyActionLabel = null,
        progressPercent = null;

  const StateView.empty({
    super.key,
    required this.emptyMessage,
    this.emptyActionLabel,
    this.onEmptyAction,
  })  : kind = StateViewKind.empty,
        message = 'Empty',
        errorMessage = null,
        onRetry = null,
        progressPercent = null;

  const StateView.jobRunning({
    super.key,
    this.progressPercent,
  })  : kind = StateViewKind.jobRunning,
        message = 'Running',
        errorMessage = null,
        emptyMessage = null,
        onRetry = null,
        onEmptyAction = null,
        emptyActionLabel = null;

  final StateViewKind kind;
  final String message;
  final String? errorMessage;
  final String? emptyMessage;
  final VoidCallback? onRetry;
  final VoidCallback? onEmptyAction;
  final String? emptyActionLabel;
  final int? progressPercent;

  @override
  Widget build(BuildContext context) {
    const bodyStyle = TextStyle(
      fontSize: AppTypography.bodySize,
      color: AppColors.ink,
      height: AppTypography.lineHeight,
    );
    const mutedStyle = TextStyle(
      fontSize: AppTypography.labelSize,
      color: AppColors.inkMuted,
      height: AppTypography.lineHeight,
    );

    switch (kind) {
      case StateViewKind.loading:
        return Padding(
          padding: const EdgeInsets.symmetric(vertical: AppSpacing.space24),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            mainAxisSize: MainAxisSize.min,
            children: [
              Text(message, style: mutedStyle),
              const SizedBox(height: AppSpacing.space8),
              const LinearProgressIndicator(
                minHeight: 2,
                backgroundColor: AppColors.hairline,
                color: AppColors.accent,
              ),
            ],
          ),
        );
      case StateViewKind.error:
        return Container(
          width: double.infinity,
          padding: const EdgeInsets.fromLTRB(
            AppSpacing.space12,
            AppSpacing.space8,
            AppSpacing.space8,
            AppSpacing.space8,
          ),
          decoration: BoxDecoration(
            color: StatusColors.errorTint(0.07),
            border: const Border(
              left: BorderSide(color: StatusColors.error, width: 3),
            ),
          ),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  const Padding(
                    padding: EdgeInsets.only(top: 3),
                    child: Icon(
                      Icons.error_outline,
                      size: 18,
                      color: StatusColors.error,
                    ),
                  ),
                  const SizedBox(width: AppSpacing.space8),
                  Expanded(child: Text(errorMessage ?? '', style: bodyStyle)),
                ],
              ),
              if (onRetry != null)
                Align(
                  alignment: Alignment.centerLeft,
                  child: TextButton(
                    onPressed: onRetry,
                    child: const Text('Retry'),
                  ),
                ),
            ],
          ),
        );
      case StateViewKind.empty:
        return Padding(
          padding: const EdgeInsets.symmetric(vertical: AppSpacing.space12),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                emptyMessage ?? '',
                style: AppTheme.serif(
                  fontSize: 18,
                  fontWeight: FontWeight.w400,
                  color: AppColors.ink,
                ),
              ),
              if (onEmptyAction != null && emptyActionLabel != null) ...[
                const SizedBox(height: AppSpacing.space8),
                FilledButton(
                  onPressed: onEmptyAction,
                  child: Text(emptyActionLabel!),
                ),
              ],
            ],
          ),
        );
      case StateViewKind.jobRunning:
        final pct = progressPercent;
        return Padding(
          padding: const EdgeInsets.symmetric(vertical: AppSpacing.space12),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                pct != null ? 'Running ${pct.clamp(0, 100)}%' : 'Running',
                style: mutedStyle,
              ),
              const SizedBox(height: AppSpacing.space8),
              if (pct != null)
                LinearProgressIndicator(
                  value: pct.clamp(0, 100) / 100,
                  minHeight: 3,
                  backgroundColor: AppColors.hairline,
                  color: AppColors.accent,
                )
              else
                const LinearProgressIndicator(
                  minHeight: 2,
                  backgroundColor: AppColors.hairline,
                  color: AppColors.accent,
                ),
            ],
          ),
        );
    }
  }
}
