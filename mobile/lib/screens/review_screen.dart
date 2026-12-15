import 'package:flutter/material.dart';

import '../api/api_errors.dart';
import '../app_state.dart';
import '../theme/tokens.dart';
import '../widgets/state_view.dart';
import '../widgets/status_chip.dart';
import 'practice_screen.dart';
import 'words_screen.dart';

class ReviewScreen extends StatefulWidget {
  const ReviewScreen({
    super.key,
    required this.appState,
    this.initialSessionId,
    this.embedded = false,
  });

  final AppState appState;
  final int? initialSessionId;
  final bool embedded;

  @override
  State<ReviewScreen> createState() => _ReviewScreenState();
}

class _ReviewScreenState extends State<ReviewScreen> {
  bool _loading = true;
  String? _error;
  Map<String, dynamic>? _review;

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
      int? sid = widget.initialSessionId;
      if (sid == null) {
        final list = await widget.appState.api.listSessions(limit: 1);
        final sessions = list['sessions'] as List<dynamic>? ?? [];
        if (sessions.isEmpty) {
          setState(() {
            _loading = false;
            _error = 'No sessions yet.';
          });
          return;
        }
        sid = (sessions.first as Map)['id'] as int;
      }
      while (mounted) {
        final result = await widget.appState.api.fetchReview(sid);
        if (result.state == 'ready') {
          setState(() {
            _review = result.review;
            _loading = false;
          });
          return;
        }
        final status = result.sessionStatus;
        if (status == 'failed' || status == 'cancelled') {
          setState(() {
            _loading = false;
            _error = 'Review job $status.';
          });
          return;
        }
        setState(() => _loading = true);
        await Future<void>.delayed(const Duration(seconds: 2));
      }
    } catch (e) {
      setState(() {
        _loading = false;
        _error = e is ApiException ? e.message : e.toString();
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    final content = _review?['content'];
    final reviewV1 = content is Map<String, dynamic> ? content : null;
    final summary = reviewV1?['summary'];
    String summaryText = '';
    String? summarySource;
    if (summary is Map && summary['text'] is String) {
      summaryText = summary['text'] as String;
      summarySource = summary['source']?.toString();
    }

    return Scaffold(
      appBar: AppBar(
        title: const Text('Review'),
        automaticallyImplyLeading: !widget.embedded || Navigator.of(context).canPop(),
      ),
      body: StudioContent(
        child: _loading
            ? const StateView.jobRunning()
            : _error != null
                ? StateView.error(errorMessage: _error, onRetry: _load)
                : ListView(
                    children: [
                      if (summaryText.isNotEmpty) ...[
                        const SectionLabel('Summary'),
                        ConsolePanel(
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Text(summaryText, style: StudioTokens.prose(context)),
                              if (summarySource != null && summarySource.isNotEmpty)
                                Padding(
                                  padding: const EdgeInsets.only(top: StudioTokens.spaceUnit),
                                  child: StatusChip(
                                    label: 'source $summarySource',
                                    confirmed: true,
                                    accentColor: StudioTokens.muted,
                                  ),
                                ),
                            ],
                          ),
                        ),
                        const SizedBox(height: StudioTokens.spaceUnit * 2),
                      ],
                      if (reviewV1?['suspected_count'] is int)
                        Padding(
                          padding: const EdgeInsets.only(bottom: StudioTokens.spaceUnit * 2),
                          child: StatusChip(
                            label: 'suspected ${reviewV1!['suspected_count']}',
                            confirmed: false,
                          ),
                        ),
                      ..._p4Sections(reviewV1),
                      const SizedBox(height: StudioTokens.spaceUnit * 2),
                      ..._focusWidgets(reviewV1),
                      const SizedBox(height: StudioTokens.spaceUnit * 2),
                      const SectionLabel('Positives'),
                      ..._positives(reviewV1),
                    ],
                  ),
      ),
    );
  }

  List<Widget> _p4Sections(Map<String, dynamic>? reviewV1) {
    if (reviewV1 == null) {
      return [];
    }
    final out = <Widget>[];

    final candidates = reviewV1['lexicon_candidates'];
    if (candidates is List && candidates.isNotEmpty) {
      out.add(const SectionLabel('Word candidates'));
      for (final c in candidates.whereType<Map>()) {
        final lemma = c['lemma']?.toString() ?? '';
        final source = c['source']?.toString();
        out.add(Text(
          '$lemma${source != null && source.isNotEmpty ? ' ($source)' : ''}',
          style: StudioTokens.mono(context),
        ));
      }
      out.add(TextButton(
        onPressed: () => Navigator.of(context).push(
          MaterialPageRoute<void>(
            builder: (_) => WordsScreen(appState: widget.appState),
          ),
        ),
        child: const Text('Review on Words'),
      ));
      out.add(const SizedBox(height: StudioTokens.spaceUnit));
    }

    final nudges = reviewV1['lexicon_nudges'];
    if (nudges is List && nudges.isNotEmpty) {
      out.add(const SectionLabel('Stretch words'));
      for (final n in nudges.whereType<Map>()) {
        if (n['lemma'] is String) {
          out.add(Text(n['lemma'] as String, style: StudioTokens.mono(context)));
        }
      }
      out.add(const SizedBox(height: StudioTokens.spaceUnit));
    }

    final goals = reviewV1['scenario_goals'];
    if (goals is List && goals.isNotEmpty) {
      out.add(const SectionLabel('Scenario goals'));
      for (final g in goals.whereType<Map>()) {
        final id = g['id']?.toString() ?? '';
        final met = g['met'] == true;
        final quote = g['quote']?.toString();
        out.add(StatusChip(label: met ? 'met' : 'not met', confirmed: met));
        out.add(Text(
          '$id${quote != null && quote.isNotEmpty ? ' — "$quote"' : ''}',
          style: StudioTokens.prose(context, fontSize: 14),
        ));
      }
      out.add(const SizedBox(height: StudioTokens.spaceUnit));
    }

    final markers = reviewV1['markers'];
    if (markers is List && markers.isNotEmpty) {
      out.add(const SectionLabel('Talk markers'));
      for (final m in markers.whereType<Map>()) {
        final id = m['id']?.toString() ?? '';
        final present = m['present'] == true;
        final quote = m['quote']?.toString();
        out.add(Text(
          '$id: ${present ? 'present' : 'absent'}${quote != null && quote.isNotEmpty ? ' — "$quote"' : ''}',
          style: StudioTokens.mono(context),
        ));
      }
      out.add(const SizedBox(height: StudioTokens.spaceUnit));
    }

    final retell = reviewV1['retell_delta'];
    if (retell is Map) {
      out.add(const SectionLabel('Retell change'));
      if (retell['word_count'] != null) {
        out.add(Text('Word count change: ${retell['word_count']}', style: StudioTokens.mono(context)));
      }
      if (retell['fillers_per_100'] != null) {
        out.add(Text(
          'Fillers per 100 change: ${retell['fillers_per_100']}',
          style: StudioTokens.mono(context),
        ));
      }
      final gained = retell['markers_gained'];
      if (gained is List) {
        final labels = gained.map((e) => e.toString()).toList();
        out.add(Text(
          'Markers gained: ${labels.isEmpty ? 'none' : labels.join(', ')}',
          style: StudioTokens.mono(context),
        ));
      }
      out.add(const SizedBox(height: StudioTokens.spaceUnit));
    }

    return out;
  }

  List<Widget> _focusWidgets(Map<String, dynamic>? reviewV1) {
    final focus = reviewV1?['focus'];
    if (focus is! List || focus.isEmpty) {
      return [];
    }
    final out = <Widget>[const SectionLabel('Focus')];
    var shown = 0;
    for (final item in focus) {
      if (shown >= 3) {
        break;
      }
      if (item is! Map) {
        continue;
      }
      shown++;
      out.add(
        Padding(
          padding: const EdgeInsets.only(bottom: StudioTokens.spaceUnit * 2),
          child: ConsolePanel(
            accentColor: StudioTokens.amber,
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                if (item['label'] is String)
                  Text(item['label'] as String, style: Theme.of(context).textTheme.titleMedium),
                const SizedBox(height: StudioTokens.spaceUnit),
                const StatusChip(label: 'confirmed', confirmed: true),
                if (item['why'] is String) ...[
                  const SizedBox(height: StudioTokens.spaceUnit),
                  Text('Why:', style: StudioTokens.mono(context, color: StudioTokens.muted)),
                  Text(item['why'] as String, style: StudioTokens.prose(context, fontSize: 14)),
                ],
                ..._exampleBlocks(item),
                if (item['practise'] is Map && item['practise']['concept_id'] is String)
                  _practiseLink(item['practise'] as Map),
              ],
            ),
          ),
        ),
      );
    }
    return out;
  }

  List<Widget> _exampleBlocks(Map item) {
    final examples = item['examples'];
    if (examples is! List) {
      return [];
    }
    final out = <Widget>[];
    for (final ex in examples) {
      if (ex is! Map) {
        continue;
      }
      final status = ex['status']?.toString() ?? ex['tier']?.toString();
      final confidence = ex['confidence'];
      if (status != null && status.isNotEmpty) {
        out.add(StatusChip(
          label: status,
          confirmed: status == 'confirmed',
        ));
      }
      if (confidence is num) {
        out.add(StatusChip(
          label: '${(confidence * 100).round()}% conf',
          confirmed: confidence >= 0.7,
          accentColor: StudioTokens.amberDim,
        ));
      }
      if (ex['sentence'] is String) {
        out.add(Text('Sentence: ${ex['sentence']}', style: StudioTokens.mono(context)));
      }
      final obs = ex['observation_id'];
      if (obs is int) {
        out.add(TextButton(
          onPressed: () => _dispute(obs),
          child: const Text('Not an error?'),
        ));
      }
    }
    return out;
  }

  Widget _practiseLink(Map practise) {
    final conceptId = practise['concept_id'] as String;
    final observationId = practise['observation_id'] as int?;
    return TextButton(
      onPressed: () => Navigator.of(context).push(
        MaterialPageRoute<void>(
          builder: (_) => PracticeScreen(
            appState: widget.appState,
            conceptId: conceptId,
            observationId: observationId,
          ),
        ),
      ),
      child: const Text('Practise this'),
    );
  }

  List<Widget> _positives(Map<String, dynamic>? reviewV1) {
    final positives = reviewV1?['positives'];
    if (positives is! List) {
      return [Text('None listed.', style: StudioTokens.prose(context, fontSize: 14))];
    }
    return positives
        .whereType<Map>()
        .where((p) => p['text'] is String)
        .map(
          (p) => Padding(
            padding: const EdgeInsets.only(bottom: StudioTokens.spaceUnit),
            child: Text(p['text'] as String, style: StudioTokens.prose(context)),
          ),
        )
        .toList();
  }

  Future<void> _dispute(int observationId) async {
    try {
      await widget.appState.api.disputeObservation(
        observationId,
        reason: 'not_an_error',
      );
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(content: Text('Dispute recorded')),
        );
      }
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text(e.toString())),
        );
      }
    }
  }
}