import 'package:flutter/material.dart';

import '../api/api_errors.dart';
import '../app_state.dart';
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
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          if (_loading) const Text('Status: loading…'),
          if (_error != null) Text('Error: $_error', style: const TextStyle(color: Colors.red)),
          if (_startError != null)
            Text('Error: $_startError', style: const TextStyle(color: Colors.red)),
          if (!_loading && _error == null) ..._scenarios.map(_scenarioBlock),
        ],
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
      padding: const EdgeInsets.only(bottom: 24),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(title, style: Theme.of(context).textTheme.titleMedium),
          if (steer != null && steer.isNotEmpty) Text(steer),
          const Text('Goals', style: TextStyle(fontWeight: FontWeight.bold)),
          ...goals.whereType<Map>().map((g) {
            final text = g['text']?.toString() ?? g['id']?.toString() ?? '';
            return Text('• $text');
          }),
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
    );
  }
}