import 'package:flutter/material.dart';

import '../api/api_errors.dart';
import '../app_state.dart';
import 'practice_screen.dart';
import 'scenarios_screen.dart';
import 'talk_screen.dart';
import 'week_screen.dart';
import 'words_screen.dart';

class TodayScreen extends StatefulWidget {
  const TodayScreen({super.key, required this.appState});

  final AppState appState;

  @override
  State<TodayScreen> createState() => _TodayScreenState();
}

class _TodayScreenState extends State<TodayScreen> {
  bool _loading = true;
  String? _error;
  String? _actionError;
  Map<String, dynamic>? _plan;
  int? _busyId;

  @override
  void initState() {
    super.initState();
    _reload();
  }

  Future<void> _reload() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final plan = await widget.appState.api.getPlanToday();
      if (mounted) {
        setState(() {
          _plan = plan;
          _loading = false;
        });
      }
    } catch (e) {
      if (mounted) {
        setState(() {
          _loading = false;
          _error = e is ApiException ? e.message : 'Could not load today\'s plan.';
        });
      }
    }
  }

  Future<void> _skip(int itemId) async {
    setState(() {
      _busyId = itemId;
      _actionError = null;
    });
    try {
      await widget.appState.api.skipPlanItem(itemId);
      await _reload();
    } catch (e) {
      setState(() {
        _actionError = e is ApiException ? e.message : 'Could not skip item.';
      });
    } finally {
      setState(() => _busyId = null);
    }
  }

  Future<void> _accept(int itemId) async {
    setState(() {
      _busyId = itemId;
      _actionError = null;
    });
    try {
      await widget.appState.api.acceptPlanItem(itemId);
      await _reload();
    } catch (e) {
      setState(() {
        _actionError = e is ApiException ? e.message : 'Could not accept item.';
      });
    } finally {
      setState(() => _busyId = null);
    }
  }

  void _openPractice(String conceptId, int recommendationId) {
    Navigator.of(context).push(
      MaterialPageRoute<void>(
        builder: (_) => PracticeScreen(
          appState: widget.appState,
          conceptId: conceptId,
          recommendationId: recommendationId,
        ),
      ),
    );
  }

  void _openLexiconPractice(int lexiconItemId, int recommendationId) {
    Navigator.of(context).push(
      MaterialPageRoute<void>(
        builder: (_) => PracticeScreen(
          appState: widget.appState,
          lexiconItemId: lexiconItemId,
          recommendationId: recommendationId,
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final items = _plan?['items'] as List<dynamic>? ?? [];
    return Scaffold(
      appBar: AppBar(title: const Text('Today')),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          Wrap(
            spacing: 8,
            runSpacing: 4,
            children: [
              TextButton(
                onPressed: () => Navigator.of(context).push(
                  MaterialPageRoute<void>(
                    builder: (_) => WordsScreen(appState: widget.appState),
                  ),
                ),
                child: const Text('Words'),
              ),
              TextButton(
                onPressed: () => Navigator.of(context).push(
                  MaterialPageRoute<void>(
                    builder: (_) => ScenariosScreen(appState: widget.appState),
                  ),
                ),
                child: const Text('Scenarios'),
              ),
              TextButton(
                onPressed: () => Navigator.of(context).push(
                  MaterialPageRoute<void>(
                    builder: (_) => WeekScreen(appState: widget.appState),
                  ),
                ),
                child: const Text('Week'),
              ),
              TextButton(
                onPressed: () => Navigator.of(context).push(
                  MaterialPageRoute<void>(
                    builder: (_) => TalkScreen(
                      appState: widget.appState,
                      timedTalk: true,
                    ),
                  ),
                ),
                child: const Text('Timed talk'),
              ),
            ],
          ),
          const SizedBox(height: 8),
          if (_loading) const Text('Status: loading…'),
          if (_error != null) Text('Error: $_error', style: const TextStyle(color: Colors.red)),
          if (_actionError != null)
            Text('Error: $_actionError', style: const TextStyle(color: Colors.red)),
          if (!_loading && _error == null) ...[
            if (_plan?['plan_date'] is String) Text('Plan date: ${_plan!['plan_date']}'),
            if (items.isEmpty)
              const Text('No items in today\'s plan yet.')
            else
              ...items.whereType<Map>().map(_itemTile),
          ],
        ],
      ),
    );
  }

  Widget _itemTile(Map<dynamic, dynamic> raw) {
    final item = Map<String, dynamic>.from(raw);
    final id = item['id'] as int?;
    final title = item['title']?.toString() ?? '';
    final activity = item['activity']?.toString() ?? '';
    final estMin = item['est_min'];
    final status = item['status']?.toString() ?? '';
    final conceptId = item['concept_id']?.toString();
    final lexiconItemId = item['lexicon_item_id'] as int?;
    final reason = item['reason'];
    String? reasonText;
    if (reason is Map && reason['text'] is String) {
      reasonText = reason['text'] as String;
    }
    final practiceOk = activity == 'practice' && conceptId != null && conceptId.isNotEmpty;
    final lexiconPracticeOk = activity == 'lexicon' && lexiconItemId != null && id != null;
    final busy = id != null && _busyId == id;

    return Padding(
      padding: const EdgeInsets.only(bottom: 16),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text('$title ($activity, $estMin min, $status)', style: const TextStyle(fontWeight: FontWeight.bold)),
          if (reasonText != null) Text('Reason: $reasonText'),
          if (activity == 'conversation')
            TextButton(
              onPressed: () => Navigator.of(context).push(
                MaterialPageRoute<void>(
                  builder: (_) => TalkScreen(appState: widget.appState),
                ),
              ),
              child: const Text('Start conversation'),
            ),
          if (practiceOk && id != null)
            TextButton(
              onPressed: () => _openPractice(conceptId, id),
              child: const Text('Start practice'),
            ),
          if (lexiconPracticeOk)
            TextButton(
              onPressed: () => _openLexiconPractice(lexiconItemId, id!),
              child: const Text('Start practice'),
            ),
          if (status == 'open' || status == 'accepted')
            Wrap(
              spacing: 8,
              children: [
                if (status == 'open' && id != null)
                  ElevatedButton(
                    onPressed: busy ? null : () => _accept(id),
                    child: const Text('Accept'),
                  ),
                if (id != null)
                  OutlinedButton(
                    onPressed: busy ? null : () => _skip(id),
                    child: const Text('Skip'),
                  ),
              ],
            ),
        ],
      ),
    );
  }
}