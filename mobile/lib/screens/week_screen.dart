import 'package:flutter/material.dart';

import '../api/api_errors.dart';
import '../app_state.dart';
import '../theme/tokens.dart';
import '../widgets/state_view.dart';
import '../widgets/status_chip.dart';

class WeekScreen extends StatefulWidget {
  const WeekScreen({super.key, required this.appState});

  final AppState appState;

  @override
  State<WeekScreen> createState() => _WeekScreenState();
}

class _WeekScreenState extends State<WeekScreen> {
  final _weekStartController = TextEditingController();
  bool _loading = true;
  String? _error;
  Map<String, dynamic>? _summary;

  @override
  void initState() {
    super.initState();
    _reload();
  }

  @override
  void dispose() {
    _weekStartController.dispose();
    super.dispose();
  }

  Future<void> _reload() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final start = _weekStartController.text.trim();
      final summary = await widget.appState.api.getWeeklySummary(
        weekStart: start.isEmpty ? null : start,
      );
      if (mounted) {
        setState(() {
          _summary = summary;
          _loading = false;
        });
      }
    } catch (e) {
      if (mounted) {
        setState(() {
          _loading = false;
          _error = e is ApiException ? e.message : 'Could not load weekly summary.';
        });
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final facts = _summary?['facts'] is Map
        ? Map<String, dynamic>.from(_summary!['facts'] as Map)
        : null;
    final prose = _summary?['prose']?.toString() ?? '';
    final proseEmpty = prose.trim().isEmpty;

    return Scaffold(
      appBar: AppBar(title: const Text('Week')),
      body: StudioContent(
        child: ListView(
          children: [
            TextField(
              controller: _weekStartController,
              decoration: const InputDecoration(
                labelText: 'Week start (optional, YYYY-MM-DD)',
              ),
              onSubmitted: (_) => _reload(),
            ),
            Align(
              alignment: Alignment.centerLeft,
              child: FilledButton(onPressed: _reload, child: const Text('Load')),
            ),
            const SizedBox(height: StudioTokens.spaceUnit * 2),
            if (_loading) const StateView.loading(),
            if (_error != null)
              StateView.error(errorMessage: _error, onRetry: _reload),
            if (!_loading && _error == null && _summary != null) ...[
              if (_summary!['week_start'] is String)
                Text(
                  'WEEK ${_summary!['week_start']}',
                  style: StudioTokens.mono(context),
                ),
              const SizedBox(height: StudioTokens.spaceUnit * 2),
              const SectionLabel('Facts'),
              if (facts != null)
                ConsolePanel(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text('Minutes: ${facts['minutes']}', style: StudioTokens.mono(context)),
                      Text('Sessions: ${facts['sessions']}', style: StudioTokens.mono(context)),
                      Text('Words: ${facts['words']}', style: StudioTokens.mono(context)),
                      if (facts['lexicon_kept'] is Map)
                        Text(
                          'Words kept: ${(facts['lexicon_kept'] as Map)['count']}',
                          style: StudioTokens.mono(context),
                        ),
                      if (facts['lexicon_established'] is Map)
                        Text(
                          'Words established: ${(facts['lexicon_established'] as Map)['count']}',
                          style: StudioTokens.mono(context),
                        ),
                      if (facts['top_grammar_category'] is Map) ...[
                        Builder(
                          builder: (context) {
                            final top = facts['top_grammar_category'] as Map;
                            return Text(
                              'Top grammar focus: ${top['category_id']} (${top['count']})',
                              style: StudioTokens.mono(context),
                            );
                          },
                        ),
                      ],
                      if (facts['next_focus'] is Map) ...[
                        Builder(
                          builder: (context) {
                            final nf = facts['next_focus'] as Map;
                            return Text(
                              'Next focus: ${nf['title']} — ${nf['reason']}',
                              style: StudioTokens.prose(context, fontSize: 14),
                            );
                          },
                        ),
                      ],
                    ],
                  ),
                ),
              const SizedBox(height: StudioTokens.spaceUnit * 2),
              const SectionLabel('Weekly summary'),
              if (proseEmpty)
                ConsolePanel(
                  child: Text(
                    'No summary prose for this week yet.',
                    style: StudioTokens.prose(context),
                  ),
                )
              else
                ConsolePanel(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(prose, style: StudioTokens.prose(context)),
                      if (_summary?['prose_source'] == 'template')
                        Padding(
                          padding: const EdgeInsets.only(top: StudioTokens.spaceUnit),
                          child: StatusChip(
                            label: 'source template',
                            confirmed: true,
                            accentColor: StudioTokens.muted,
                          ),
                        ),
                    ],
                  ),
                ),
            ],
          ],
        ),
      ),
    );
  }
}