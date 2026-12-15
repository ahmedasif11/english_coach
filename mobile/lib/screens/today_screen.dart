import 'package:flutter/material.dart';

import '../api/api_errors.dart';
import '../app_state.dart';
import '../theme/tokens.dart';
import '../widgets/state_view.dart';
import 'account_screen.dart';
import 'history_screen.dart';
import 'practice_screen.dart';
import 'progress_screen.dart';
import 'scenarios_screen.dart';
import 'talk_screen.dart';
import 'week_screen.dart';
import 'words_screen.dart';

class TodayScreen extends StatefulWidget {
  const TodayScreen({super.key, required this.appState, this.embedded = false});

  final AppState appState;
  final bool embedded;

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

  void _push(Widget screen) {
    Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => screen));
  }

  @override
  Widget build(BuildContext context) {
    final items = _plan?['items'] as List<dynamic>? ?? [];
    final planItems = items.whereType<Map>().take(3).toList();

    return Scaffold(
      appBar: AppBar(
        title: const Text('Today'),
        actions: [
          if (widget.embedded)
            TextButton(
              onPressed: () async {
                await widget.appState.api.logout();
                widget.appState.signedOut();
              },
              child: const Text('Log out'),
            ),
        ],
      ),
      body: StudioContent(
        child: ListView(
          children: [
            const SectionLabel('More'),
            Wrap(
              spacing: StudioTokens.spaceUnit,
              runSpacing: StudioTokens.spaceUnit,
              children: [
                _linkChip('Words', () => _push(WordsScreen(appState: widget.appState))),
                _linkChip('Scenarios', () => _push(ScenariosScreen(appState: widget.appState))),
                _linkChip('Timed talk', () => _push(TalkScreen(appState: widget.appState, timedTalk: true))),
                _linkChip('Week', () => _push(WeekScreen(appState: widget.appState))),
                _linkChip('History', () => _push(HistoryScreen(appState: widget.appState))),
                _linkChip('Progress', () => _push(ProgressScreen(appState: widget.appState))),
                _linkChip('Settings', () => _push(AccountScreen(appState: widget.appState))),
              ],
            ),
            const SizedBox(height: StudioTokens.spaceUnit * 2),
            const SectionLabel('Plan'),
            if (_loading) const StateView.loading(),
            if (_error != null)
              StateView.error(errorMessage: _error, onRetry: _reload),
            if (_actionError != null)
              Padding(
                padding: const EdgeInsets.only(bottom: StudioTokens.spaceUnit),
                child: StateView.error(errorMessage: _actionError),
              ),
            if (!_loading && _error == null) ...[
              if (_plan?['plan_date'] is String)
                Text(
                  'PLAN DATE ${_plan!['plan_date']}',
                  style: StudioTokens.mono(context, color: StudioTokens.muted),
                ),
              const SizedBox(height: StudioTokens.spaceUnit),
              if (planItems.isEmpty)
                StateView.empty(
                  emptyMessage: 'No items in today\'s plan yet.',
                  emptyActionLabel: 'Start a conversation',
                  onEmptyAction: () => _push(TalkScreen(appState: widget.appState)),
                )
              else
                ...planItems.map(_itemTile),
            ],
          ],
        ),
      ),
    );
  }

  Widget _linkChip(String label, VoidCallback onTap) {
    return SizedBox(
      height: StudioTokens.minTapTarget,
      child: OutlinedButton(
        onPressed: onTap,
        child: Text(label.toUpperCase(), style: StudioTokens.mono(context, fontSize: 11)),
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
      padding: const EdgeInsets.only(bottom: StudioTokens.spaceUnit * 2),
      child: ConsolePanel(
        accentColor: StudioTokens.amber,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(title, style: Theme.of(context).textTheme.titleLarge),
            const SizedBox(height: StudioTokens.spaceUnit),
            Text(
              '$activity · ${estMin}m · $status'.toUpperCase(),
              style: StudioTokens.mono(context, color: StudioTokens.muted),
            ),
            if (reasonText != null) ...[
              const SizedBox(height: StudioTokens.spaceUnit),
              Text('Reason: $reasonText', style: StudioTokens.mono(context)),
            ],
            const SizedBox(height: StudioTokens.spaceUnit),
            if (activity == 'conversation')
              FilledButton(
                onPressed: () => _push(TalkScreen(appState: widget.appState)),
                child: const Text('Talk'),
              ),
            if (practiceOk && id != null)
              FilledButton(
                onPressed: () => _openPractice(conceptId, id),
                child: const Text('Start practice'),
              ),
            if (lexiconPracticeOk)
              FilledButton(
                onPressed: () => _openLexiconPractice(lexiconItemId, id),
                child: const Text('Start practice'),
              ),
            if (status == 'open' || status == 'accepted')
              Padding(
                padding: const EdgeInsets.only(top: StudioTokens.spaceUnit),
                child: Wrap(
                  spacing: StudioTokens.spaceUnit,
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
              ),
          ],
        ),
      ),
    );
  }
}