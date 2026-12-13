import 'package:flutter/material.dart';

import '../api/api_errors.dart';
import '../app_state.dart';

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

    return Scaffold(
      appBar: AppBar(title: const Text('Weekly summary')),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          TextField(
            controller: _weekStartController,
            decoration: const InputDecoration(
              labelText: 'Week start (optional, YYYY-MM-DD)',
            ),
            onSubmitted: (_) => _reload(),
          ),
          TextButton(onPressed: _reload, child: const Text('Load')),
          const SizedBox(height: 16),
          if (_loading) const Text('Status: loading…'),
          if (_error != null) Text('Error: $_error', style: const TextStyle(color: Colors.red)),
          if (!_loading && _error == null && _summary != null) ...[
            if (_summary!['week_start'] is String)
              Text('Week starting: ${_summary!['week_start']}'),
            const SizedBox(height: 16),
            const Text('Facts', style: TextStyle(fontWeight: FontWeight.bold, fontSize: 18)),
            if (facts != null) ...[
              Text('Minutes: ${facts['minutes']}'),
              Text('Sessions: ${facts['sessions']}'),
              Text('Words: ${facts['words']}'),
              if (facts['lexicon_kept'] is Map)
                Text(
                  'Words kept: ${(facts['lexicon_kept'] as Map)['count']}',
                ),
              if (facts['lexicon_established'] is Map)
                Text(
                  'Words established: ${(facts['lexicon_established'] as Map)['count']}',
                ),
              if (facts['top_grammar_category'] is Map) ...[
                Builder(
                  builder: (context) {
                    final top = facts['top_grammar_category'] as Map;
                    return Text(
                      'Top grammar focus: ${top['category_id']} (${top['count']})',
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
                    );
                  },
                ),
              ],
            ],
            const SizedBox(height: 16),
            const Text('Summary', style: TextStyle(fontWeight: FontWeight.bold, fontSize: 18)),
            Text(
              '${_summary!['prose'] ?? ''}'
              '${_summary?['prose_source'] == 'template' ? ' (template)' : ''}',
            ),
          ],
        ],
      ),
    );
  }
}