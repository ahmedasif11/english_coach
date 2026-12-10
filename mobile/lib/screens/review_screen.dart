import 'package:flutter/material.dart';

import '../api/api_errors.dart';
import '../app_state.dart';
import 'practice_screen.dart';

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
                    ..._focusWidgets(reviewV1),
                    const SizedBox(height: 16),
                    const Text('Positives', style: TextStyle(fontWeight: FontWeight.bold)),
                    ..._positives(reviewV1),
                  ],
                ),
    );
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