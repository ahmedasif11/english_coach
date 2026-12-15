import 'package:flutter/material.dart';

import '../api/api_errors.dart';
import '../app_state.dart';
import '../mastery_labels.dart';
import '../theme/tokens.dart';
import '../widgets/state_view.dart';
import '../widgets/status_chip.dart';

class ProgressScreen extends StatefulWidget {
  const ProgressScreen({super.key, required this.appState});

  final AppState appState;

  @override
  State<ProgressScreen> createState() => _ProgressScreenState();
}

class _ProgressScreenState extends State<ProgressScreen> {
  bool _loading = true;
  String? _error;
  List<dynamic> _mastery = [];
  Map<String, dynamic>? _metrics;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final results = await Future.wait([
        widget.appState.api.getLearnerMastery(),
        widget.appState.api.getLearnerMetrics(range: '30d'),
      ]);
      if (mounted) {
        setState(() {
          _mastery = results[0] as List<dynamic>;
          _metrics = Map<String, dynamic>.from(results[1] as Map);
          _loading = false;
        });
      }
    } catch (e) {
      if (mounted) {
        setState(() {
          _loading = false;
          _error = e is ApiException ? e.message : 'Could not load progress.';
        });
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final sessions = _metrics?['sessions'] as List<dynamic>? ?? [];
    return Scaffold(
      appBar: AppBar(title: const Text('Progress')),
      body: StudioContent(
        child: ListView(
          children: [
            const SectionLabel('Mastery states'),
            Wrap(
              spacing: StudioTokens.spaceUnit,
              children: masteryStateLabels.values
                  .map((label) => StatusChip(label: label, confirmed: true))
                  .toList(),
            ),
            const SizedBox(height: StudioTokens.spaceUnit * 2),
            if (_loading) const StateView.loading(),
            if (_error != null)
              StateView.error(errorMessage: _error, onRetry: _load),
            if (!_loading && _error == null) ...[
              const SectionLabel('Last 30 days'),
              Text(
                'PRACTICE MIN ${_metrics?['practice_minutes'] ?? 0}',
                style: StudioTokens.mono(context),
              ),
              const SizedBox(height: StudioTokens.spaceUnit),
              if (sessions.isEmpty)
                StateView.empty(
                  emptyMessage: 'No conversation days recorded yet.',
                  emptyActionLabel: 'Reload',
                  onEmptyAction: _load,
                )
              else
                ConsolePanel(
                  child: Column(
                    children: sessions.whereType<Map>().map((row) {
                      return Padding(
                        padding: const EdgeInsets.only(bottom: StudioTokens.spaceUnit),
                        child: Row(
                          children: [
                            Expanded(
                              child: Text(
                                row['date']?.toString() ?? '',
                                style: StudioTokens.mono(context),
                              ),
                            ),
                            Text(
                              'W${row['words'] ?? ''} M${row['minutes'] ?? ''} E${row['errors_per_100w'] ?? ''}',
                              style: StudioTokens.mono(context, color: StudioTokens.muted),
                            ),
                          ],
                        ),
                      );
                    }).toList(),
                  ),
                ),
              const SizedBox(height: StudioTokens.spaceUnit * 2),
              const SectionLabel('Concepts'),
              ..._mastery.whereType<Map>().map((raw) {
                final row = Map<String, dynamic>.from(raw);
                final title = row['title']?.toString() ?? row['concept_id']?.toString() ?? '';
                final state = masteryStateLabel(row['state']?.toString() ?? '');
                final regressed = row['regressed'] == true;
                final draft = row['card_reviewed'] == false;
                return Padding(
                  padding: const EdgeInsets.only(bottom: StudioTokens.spaceUnit),
                  child: ConsolePanel(
                    child: Row(
                      children: [
                        Expanded(child: Text(title, style: StudioTokens.prose(context, fontSize: 14))),
                        StatusChip(
                          label: state,
                          confirmed: row['state']?.toString() == 'mastered',
                        ),
                        if (regressed)
                          StatusChip(label: 'regressed', confirmed: false),
                        if (draft)
                          StatusChip(label: 'draft', confirmed: false),
                      ],
                    ),
                  ),
                );
              }),
            ],
          ],
        ),
      ),
    );
  }
}