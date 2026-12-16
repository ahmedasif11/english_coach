import 'package:flutter/material.dart';

import '../api/api_errors.dart';
import '../app_state.dart';
import '../theme/tokens.dart';
import '../widgets/state_view.dart';
import 'talk_screen.dart';

typedef ScenarioLevel = String;

class ScenariosScreen extends StatefulWidget {
  const ScenariosScreen({super.key, required this.appState});

  final AppState appState;

  @override
  State<ScenariosScreen> createState() => _ScenariosScreenState();
}

class _ScenariosScreenState extends State<ScenariosScreen> {
  bool _loading = true;
  String? _error;
  String? _startError;
  List<Map<String, dynamic>> _scenarios = [];
  final Map<String, ScenarioLevel> _levels = {};
  String? _busyId;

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
      final raw = await widget.appState.api.listScenarios();
      final scenarios =
          raw.whereType<Map>().map((m) => Map<String, dynamic>.from(m)).toList();
      if (mounted) {
        setState(() {
          _scenarios = scenarios;
          for (final s in scenarios) {
            final id = s['id']?.toString();
            if (id != null) {
              _levels.putIfAbsent(id, () => 'default');
            }
          }
          _loading = false;
        });
      }
    } catch (e) {
      if (mounted) {
        setState(() {
          _loading = false;
          _error = e is ApiException ? e.message : 'Could not load scenarios.';
        });
      }
    }
  }

  Future<void> _start(String scenarioId) async {
    setState(() {
      _busyId = scenarioId;
      _startError = null;
    });
    final level = _levels[scenarioId] ?? 'default';
    try {
      final session = await widget.appState.api.createSession(
        mode: 'conversation',
        scenarioId: scenarioId,
        level: level,
      );
      if (!mounted) {
        return;
      }
      await Navigator.of(context).push(
        MaterialPageRoute<void>(
          builder: (_) => TalkScreen(
            appState: widget.appState,
            pendingSession: session,
          ),
        ),
      );
    } catch (e) {
      setState(() {
        _startError = e is ApiException ? e.message : 'Could not start scenario.';
      });
    } finally {
      if (mounted) {
        setState(() => _busyId = null);
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Scenarios')),
      body: StudioContent(
        child: ListView(
          children: [
            if (_loading) const StateView.loading(message: 'Loading'),
            if (_error != null)
              StateView.error(errorMessage: _error, onRetry: _load),
            if (_startError != null)
              StateView.error(errorMessage: _startError),
            if (!_loading && _error == null && _scenarios.isEmpty)
              StateView.empty(
                emptyMessage: 'No scenarios available.',
                emptyActionLabel: 'Reload',
                onEmptyAction: _load,
              ),
            if (!_loading && _error == null) ..._scenarios.map(_scenarioBlock),
          ],
        ),
      ),
    );
  }

  Widget _scenarioBlock(Map<String, dynamic> scenario) {
    final id = scenario['id']?.toString() ?? '';
    final title = scenario['title']?.toString() ?? id;
    final goals = scenario['goals'] as List<dynamic>? ?? [];
    final busy = _busyId == id;
    final level = _levels[id] ?? 'default';

    final goalTexts = goals.whereType<Map>().map((g) {
      return g['text']?.toString() ?? g['id']?.toString() ?? '';
    }).where((t) => t.isNotEmpty).take(3).toList();

    return Padding(
      padding: const EdgeInsets.only(bottom: AppSpacing.space16),
      child: Material(
        color: AppColors.surface,
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(AppRadius.radiusMd),
          side: const BorderSide(color: AppColors.hairline),
        ),
        child: Padding(
          padding: const EdgeInsets.all(AppSpacing.space16),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Text(
                title,
                style: TextStyle(
                  fontSize: AppTypography.bodySize + 2,
                  fontWeight: AppTypography.titleWeight,
                  color: AppColors.ink,
                  height: AppTypography.lineHeight,
                ),
              ),
              if (goalTexts.isNotEmpty) ...[
                const SizedBox(height: AppSpacing.space12),
                ...goalTexts.map(
                  (text) => Padding(
                    padding: const EdgeInsets.only(bottom: AppSpacing.space4),
                    child: Row(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Icon(
                          Icons.flag_outlined,
                          size: 16,
                          color: AppColors.accent.withValues(alpha: 0.85),
                        ),
                        const SizedBox(width: AppSpacing.space8),
                        Expanded(
                          child: Text(
                            text,
                            style: TextStyle(
                              fontSize: AppTypography.labelSize,
                              color: AppColors.inkMuted,
                              height: AppTypography.lineHeight,
                            ),
                          ),
                        ),
                      ],
                    ),
                  ),
                ),
              ],
              const SizedBox(height: AppSpacing.space16),
              Text(
                'Difficulty',
                style: TextStyle(
                  fontSize: AppTypography.labelSize,
                  fontWeight: AppTypography.labelWeight,
                  color: AppColors.inkMuted,
                  height: AppTypography.lineHeight,
                ),
              ),
              const SizedBox(height: AppSpacing.space8),
              SegmentedButton<String>(
                segments: const [
                  ButtonSegment(value: 'easier', label: Text('Easier')),
                  ButtonSegment(value: 'default', label: Text('Default')),
                  ButtonSegment(value: 'harder', label: Text('Harder')),
                ],
                selected: {level},
                onSelectionChanged: id.isEmpty
                    ? null
                    : (selection) {
                        final v = selection.first;
                        setState(() => _levels[id] = v);
                      },
              ),
              const SizedBox(height: AppSpacing.space16),
              FilledButton(
                onPressed: busy || id.isEmpty ? null : () => _start(id),
                child: Text(busy ? 'Starting…' : 'Start'),
              ),
            ],
          ),
        ),
      ),
    );
  }
}