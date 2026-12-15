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
            if (_loading) const StateView.loading(),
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
    final steer = scenario['steer']?.toString();
    final goals = scenario['goals'] as List<dynamic>? ?? [];
    final busy = _busyId == id;

    return Padding(
      padding: const EdgeInsets.only(bottom: StudioTokens.spaceUnit * 2),
      child: ConsolePanel(
        accentColor: StudioTokens.amber,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(title, style: Theme.of(context).textTheme.titleMedium),
            if (steer != null && steer.isNotEmpty)
              Padding(
                padding: const EdgeInsets.only(top: StudioTokens.spaceUnit),
                child: Text(steer, style: StudioTokens.prose(context, fontSize: 14)),
              ),
            const SizedBox(height: StudioTokens.spaceUnit),
            const SectionLabel('Goals'),
            ...goals.whereType<Map>().map((g) {
              final text = g['text']?.toString() ?? g['id']?.toString() ?? '';
              return Text('• $text', style: StudioTokens.prose(context, fontSize: 14));
            }),
            const SizedBox(height: StudioTokens.spaceUnit),
            DropdownButtonFormField<String>(
              value: _levels[id] ?? 'default',
              decoration: const InputDecoration(labelText: 'Level'),
              items: const [
                DropdownMenuItem(value: 'easier', child: Text('Easier')),
                DropdownMenuItem(value: 'default', child: Text('Default')),
                DropdownMenuItem(value: 'harder', child: Text('Harder')),
              ],
              onChanged: (v) {
                if (v == null) {
                  return;
                }
                setState(() => _levels[id] = v);
              },
            ),
            FilledButton(
              onPressed: busy || id.isEmpty ? null : () => _start(id),
              child: Text(busy ? 'Starting…' : 'Start scenario'),
            ),
          ],
        ),
      ),
    );
  }
}