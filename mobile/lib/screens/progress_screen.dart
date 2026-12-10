import 'package:flutter/material.dart';

import '../api/api_errors.dart';
import '../app_state.dart';
import '../mastery_labels.dart';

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
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          const Text('States', style: TextStyle(fontSize: 18, fontWeight: FontWeight.bold)),
          ...masteryStateLabels.values.map((label) => Text(label)),
          const SizedBox(height: 16),
          if (_loading) const Text('Status: loading…'),
          if (_error != null) Text('Error: $_error', style: const TextStyle(color: Colors.red)),
          if (!_loading && _error == null) ...[
            const Text('Last 30 days', style: TextStyle(fontSize: 18, fontWeight: FontWeight.bold)),
            Text('Practice minutes: ${_metrics?['practice_minutes'] ?? 0}'),
            if (sessions.isEmpty)
              const Text('No conversation days recorded yet.')
            else
              DataTable(
                columns: const [
                  DataColumn(label: Text('Date')),
                  DataColumn(label: Text('Words')),
                  DataColumn(label: Text('Minutes')),
                  DataColumn(label: Text('Errors / 100w')),
                ],
                rows: sessions.whereType<Map>().map((row) {
                  return DataRow(cells: [
                    DataCell(Text(row['date']?.toString() ?? '')),
                    DataCell(Text('${row['words'] ?? ''}')),
                    DataCell(Text('${row['minutes'] ?? ''}')),
                    DataCell(Text('${row['errors_per_100w'] ?? ''}')),
                  ]);
                }).toList(),
              ),
            const SizedBox(height: 16),
            const Text('Concepts', style: TextStyle(fontSize: 18, fontWeight: FontWeight.bold)),
            ..._mastery.whereType<Map>().map((raw) {
              final row = Map<String, dynamic>.from(raw);
              final title = row['title']?.toString() ?? row['concept_id']?.toString() ?? '';
              final state = masteryStateLabel(row['state']?.toString() ?? '');
              final regressed = row['regressed'] == true ? ' (regressed)' : '';
              final draft = row['card_reviewed'] == false ? ' Draft card' : '';
              return Text('$title: $state$regressed$draft');
            }),
          ],
        ],
      ),
    );
  }
}