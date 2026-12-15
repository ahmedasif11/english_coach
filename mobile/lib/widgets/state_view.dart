import 'package:flutter/material.dart';

import '../theme/tokens.dart';

enum StateViewKind { loading, error, empty, jobRunning }

/// Shared loading / error / empty / job-running presentation.
class StateView extends StatelessWidget {
  const StateView.loading({super.key, this.message = 'LOADING'})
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
        message = 'ERROR',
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
        message = 'EMPTY',
        errorMessage = null,
        onRetry = null,
        progressPercent = null;

  const StateView.jobRunning({
    super.key,
    this.progressPercent,
  })  : kind = StateViewKind.jobRunning,
        message = 'RUNNING',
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
    final monoLabel = StudioTokens.monoUpper(context);
    switch (kind) {
      case StateViewKind.loading:
        return Padding(
          padding: const EdgeInsets.symmetric(vertical: StudioTokens.spaceUnit * 3),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              Text(message, style: monoLabel),
              const SizedBox(height: StudioTokens.spaceUnit * 2),
              const LinearProgressIndicator(
                minHeight: 2,
                backgroundColor: StudioTokens.hairline,
                color: StudioTokens.amber,
              ),
            ],
          ),
        );
      case StateViewKind.error:
        return ConsolePanel(
          accentColor: StudioTokens.errorClay,
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Row(
                children: [
                  const Icon(Icons.report_gmailerrorred_outlined, color: StudioTokens.errorClay),
                  const SizedBox(width: StudioTokens.spaceUnit),
                  Text('ERROR', style: monoLabel.copyWith(color: StudioTokens.errorClay)),
                ],
              ),
              const SizedBox(height: StudioTokens.spaceUnit),
              Text(errorMessage ?? '', style: StudioTokens.prose(context)),
              if (onRetry != null) ...[
                const SizedBox(height: StudioTokens.spaceUnit * 2),
                FilledButton(
                  onPressed: onRetry,
                  child: const Text('Retry'),
                ),
              ],
            ],
          ),
        );
      case StateViewKind.empty:
        return ConsolePanel(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Text('EMPTY', style: monoLabel),
              const SizedBox(height: StudioTokens.spaceUnit),
              Text(emptyMessage ?? '', style: StudioTokens.prose(context)),
              if (onEmptyAction != null && emptyActionLabel != null) ...[
                const SizedBox(height: StudioTokens.spaceUnit * 2),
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
        return ConsolePanel(
          accentColor: StudioTokens.amberDim,
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Text(
                pct != null ? 'RUNNING ${pct.clamp(0, 100)}%' : 'RUNNING',
                style: monoLabel,
              ),
              const SizedBox(height: StudioTokens.spaceUnit),
              if (pct != null)
                LinearProgressIndicator(
                  value: pct.clamp(0, 100) / 100,
                  minHeight: 4,
                  backgroundColor: StudioTokens.hairline,
                  color: StudioTokens.amber,
                )
              else
                const LinearProgressIndicator(
                  minHeight: 2,
                  backgroundColor: StudioTokens.hairline,
                  color: StudioTokens.amber,
                ),
            ],
          ),
        );
    }
  }
}