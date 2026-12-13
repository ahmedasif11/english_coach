import 'package:flutter/material.dart';

import '../api/api_errors.dart';
import '../app_state.dart';
import 'practice_screen.dart';
import 'words_screen.dart';

class ReviewScreen extends StatefulWidget {
  const ReviewScreen({super.key, required this.appState, this.initialSessionId});

  final AppState appState;
  final int? initialSessionId;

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
    return Scaffold(
      appBar: AppBar(title: const Text('Review')),
      body: _loading
          ? const Center(child: CircularProgressIndicator())
          : _error != null
              ? Center(child: Text(_error!))
              : ListView(
                  padding: const EdgeInsets.all(16),
                  children: [
                    if (reviewV1?['summary'] is Map &&
                        (reviewV1!['summary'] as Map)['text'] is String)
                      Text((reviewV1['summary'] as Map)['text'] as String),
                    const SizedBox(height: 16),
                    ..._p4Sections(reviewV1),
                    const SizedBox(height: 16),
                    ..._focusWidgets(reviewV1),
                    const SizedBox(height: 16),
                    const Text('Positives', style: TextStyle(fontWeight: FontWeight.bold)),
                    ..._positives(reviewV1),
                  ],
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
      out.add(const Text('Word candidates', style: TextStyle(fontWeight: FontWeight.bold)));
      for (final c in candidates.whereType<Map>()) {
        final lemma = c['lemma']?.toString() ?? '';
        final source = c['source']?.toString();
        out.add(Text(
          '$lemma${source != null && source.isNotEmpty ? ' ($source)' : ''}',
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
      out.add(const SizedBox(height: 8));
    }

    final nudges = reviewV1['lexicon_nudges'];
    if (nudges is List && nudges.isNotEmpty) {
      out.add(const Text('Stretch words', style: TextStyle(fontWeight: FontWeight.bold)));
      for (final n in nudges.whereType<Map>()) {
        if (n['lemma'] is String) {
          out.add(Text(n['lemma'] as String));
        }
      }
      out.add(const SizedBox(height: 8));
    }

    final goals = reviewV1['scenario_goals'];
    if (goals is List && goals.isNotEmpty) {
      out.add(const Text('Scenario goals', style: TextStyle(fontWeight: FontWeight.bold)));
      for (final g in goals.whereType<Map>()) {
        final id = g['id']?.toString() ?? '';
        final met = g['met'] == true;
        final quote = g['quote']?.toString();
        out.add(Text(
          '${met ? 'Met' : 'Not met'}: $id${quote != null && quote.isNotEmpty ? ' — "$quote"' : ''}',
        ));
      }
      out.add(const SizedBox(height: 8));
    }

    final markers = reviewV1['markers'];
    if (markers is List && markers.isNotEmpty) {
      out.add(const Text('Talk markers', style: TextStyle(fontWeight: FontWeight.bold)));
      for (final m in markers.whereType<Map>()) {
        final id = m['id']?.toString() ?? '';
        final present = m['present'] == true;
        final quote = m['quote']?.toString();
        out.add(Text(
          '$id: ${present ? 'present' : 'absent'}${quote != null && quote.isNotEmpty ? ' — "$quote"' : ''}',
        ));
      }
      out.add(const SizedBox(height: 8));
    }

    final retell = reviewV1['retell_delta'];
    if (retell is Map) {
      out.add(const Text('Retell change', style: TextStyle(fontWeight: FontWeight.bold)));
      if (retell['word_count'] != null) {
        out.add(Text('Word count change: ${retell['word_count']}'));
      }
      if (retell['fillers_per_100'] != null) {
        out.add(Text('Fillers per 100 change: ${retell['fillers_per_100']}'));
      }
      final gained = retell['markers_gained'];
      if (gained is List) {
        final labels = gained.map((e) => e.toString()).toList();
        out.add(Text('Markers gained: ${labels.isEmpty ? 'none' : labels.join(', ')}'));
      }
      out.add(const SizedBox(height: 8));
    }

    return out;
  }

  List<Widget> _focusWidgets(Map<String, dynamic>? reviewV1) {
    final focus = reviewV1?['focus'];
    if (focus is! List) {
      return [];
    }
    final out = <Widget>[];
    for (final item in focus) {
      if (item is! Map) {
        continue;
      }
      if (item['label'] is String) {
        out.add(Text(item['label'] as String, style: const TextStyle(fontWeight: FontWeight.bold)));
      }
      final examples = item['examples'];
      if (examples is List) {
        for (final ex in examples) {
          if (ex is! Map) {
            continue;
          }
          if (ex['sentence'] is String) {
            out.add(Text('Sentence: ${ex['sentence']}'));
          }
          final obs = ex['observation_id'];
          if (obs is int) {
            out.add(TextButton(
              onPressed: () => _dispute(obs),
              child: const Text('Not an error?'),
            ));
          }
        }
      }
      final practise = item['practise'];
      if (practise is Map && practise['concept_id'] is String) {
        final conceptId = practise['concept_id'] as String;
        final observationId = practise['observation_id'] as int?;
        out.add(TextButton(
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
        ));
      }
    }
    return out;
  }

  List<Widget> _positives(Map<String, dynamic>? reviewV1) {
    final positives = reviewV1?['positives'];
    if (positives is! List) {
      return [];
    }
    return positives
        .whereType<Map>()
        .where((p) => p['text'] is String)
        .map((p) => Text(p['text'] as String))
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