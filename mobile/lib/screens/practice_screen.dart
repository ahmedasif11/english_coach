import 'package:flutter/material.dart';

import '../api/api_errors.dart';
import '../app_state.dart';
import '../practice/practice_teach.dart';
import 'progress_screen.dart';
import 'today_screen.dart';

class PracticeScreen extends StatefulWidget {
  const PracticeScreen({
    super.key,
    required this.appState,
    this.conceptId,
    this.observationId,
    this.recommendationId,
    this.existingRunId,
  });

  final AppState appState;
  final String? conceptId;
  final int? observationId;
  final int? recommendationId;
  final int? existingRunId;

  @override
  State<PracticeScreen> createState() => _PracticeScreenState();
}

class _PracticeScreenState extends State<PracticeScreen> {
  bool _starting = true;
  bool _needConcept = false;
  String? _error;
  int? _runId;
  Map<String, dynamic>? _step;
  Map<String, dynamic>? _status;
  String _answer = '';
  Map<String, dynamic>? _lastFeedback;
  bool _busy = false;

  @override
  void initState() {
    super.initState();
    if (widget.conceptId == null && widget.existingRunId == null) {
      _needConcept = true;
      _starting = false;
    } else {
      _boot();
    }
  }

  Future<void> _loadRun(int runId) async {
    final results = await Future.wait([
      widget.appState.api.getPracticeNext(runId),
      widget.appState.api.getPracticeRun(runId),
    ]);
    setState(() {
      _runId = runId;
      _step = Map<String, dynamic>.from(results[0] as Map);
      _status = Map<String, dynamic>.from(results[1] as Map);
      _starting = false;
      _lastFeedback = null;
      _answer = '';
    });
  }

  Future<void> _boot() async {
    try {
      if (widget.existingRunId != null) {
        await _loadRun(widget.existingRunId!);
        return;
      }
      final conceptId = widget.conceptId;
      if (conceptId == null || conceptId.isEmpty) {
        setState(() {
          _needConcept = true;
          _starting = false;
        });
        return;
      }
      final created = await widget.appState.api.createPracticeRun(
        conceptId: conceptId,
        sourceObservationId: widget.observationId,
        recommendationId: widget.recommendationId,
      );
      final runId = created['run_id'] as int;
      await _loadRun(runId);
    } catch (e) {
      setState(() {
        _starting = false;
        _error = e is ApiException ? e.message : 'Could not start practice.';
      });
    }
  }

  String? get _progressLabel {
    final status = _status;
    if (status == null) {
      return null;
    }
    final progress = status['progress'];
    if (progress is! Map) {
      return null;
    }
    final done = progress['done'];
    final total = progress['total'];
    if (done is int && total is int) {
      return '$done / $total';
    }
    return null;
  }

  Future<void> _advance(String action) async {
    final runId = _runId;
    if (runId == null) {
      return;
    }
    setState(() => _busy = true);
    try {
      final step = await widget.appState.api.advancePracticeRun(runId, action);
      final status = await widget.appState.api.getPracticeRun(runId);
      setState(() {
        _step = Map<String, dynamic>.from(step);
        _status = Map<String, dynamic>.from(status);
        _lastFeedback = null;
      });
    } catch (e) {
      setState(() {
        _error = e is ApiException ? e.message : 'Could not continue.';
      });
    } finally {
      setState(() => _busy = false);
    }
  }

  Future<void> _submitItem() async {
    final runId = _runId;
    final step = _step;
    if (runId == null || step == null || step['kind'] != 'item') {
      return;
    }
    final itemId = step['item_id'] as int;
    final choices = step['choices'];
    final hasChoices = choices is List && choices.isNotEmpty;
    final answer = _answer.trim();
    if (!hasChoices && answer.isEmpty) {
      return;
    }
    setState(() => _busy = true);
    setState(() => _lastFeedback = null);
    try {
      final result = await widget.appState.api.submitPracticeAttempt(runId, itemId, answer);
      setState(() => _lastFeedback = Map<String, dynamic>.from(result));
      if (result['next'] == 'advance') {
        await _loadRun(runId);
      }
    } catch (e) {
      setState(() {
        _error = e is ApiException ? e.message : 'Could not submit answer.';
      });
    } finally {
      setState(() => _busy = false);
    }
  }

  Future<void> _leave() async {
    final runId = _runId;
    if (runId == null) {
      return;
    }
    setState(() => _busy = true);
    try {
      await widget.appState.api.endPracticeRun(runId);
    } catch (_) {
      // Best-effort end.
    } finally {
      setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Practice')),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          if (_needConcept)
            const Text(
              'Open practice from Review or Today.',
              style: TextStyle(color: Colors.red),
            ),
          if (_starting) const Text('Status: starting…'),
          if (_error != null) Text('Error: $_error', style: const TextStyle(color: Colors.red)),
          if (!_starting && !_needConcept && _error == null && _step != null) ...[
            if (_status != null) ...[
              Text(_stageHeader()),
              if (_progressLabel != null) Text('Progress: $_progressLabel'),
              if (_status!['card_reviewed'] == false)
                const Text('Draft card', style: TextStyle(fontWeight: FontWeight.bold)),
            ],
            ..._stepBody(),
            if (_step!['kind'] != 'verdict' && _step!['kind'] != 'abandoned')
              TextButton(
                onPressed: _busy ? null : _leave,
                child: const Text('Leave practice'),
              ),
          ],
        ],
      ),
    );
  }

  String _stageHeader() {
    final stage = _status?['stage']?.toString() ?? '';
    return 'Stage: $stage';
  }

  List<Widget> _stepBody() {
    final step = _step!;
    final kind = step['kind']?.toString() ?? '';
    switch (kind) {
      case 'diagnose':
        return _diagnose(step);
      case 'teach':
        return _teach(step);
      case 'noticing':
        return _noticing(step);
      case 'item':
        return _item(step);
      case 'verdict':
        return _verdict(step);
      default:
        return [Text('Unknown step: $kind')];
    }
  }

  List<Widget> _diagnose(Map<String, dynamic> step) {
    final evidence = step['evidence'];
    final rows = evidence is List ? evidence : <dynamic>[];
    return [
      const Text('Your recent examples', style: TextStyle(fontSize: 18, fontWeight: FontWeight.bold)),
      if (rows.isEmpty)
        const Text('No confirmed examples yet — we will still teach the pattern.')
      else
        ...rows.whereType<Map>().map((row) {
          final quote = row['quote'] ?? row['text'] ?? '';
          return Text('• ${quote.toString()}');
        }),
      const SizedBox(height: 8),
      ElevatedButton(
        onPressed: _busy ? null : () => _advance('start'),
        child: const Text('Start'),
      ),
    ];
  }

  List<Widget> _teach(Map<String, dynamic> step) {
    final sectionsRaw = step['sections'];
    final sections = sectionsRaw is Map ? Map<String, dynamic>.from(sectionsRaw) : <String, dynamic>{};
    final cardReviewed = _status?['card_reviewed'] != false;
    return [
      const Text('Teach', style: TextStyle(fontSize: 18, fontWeight: FontWeight.bold)),
      PracticeTeachBlock(sections: sections, cardReviewed: cardReviewed),
      const SizedBox(height: 8),
      ElevatedButton(
        onPressed: _busy ? null : () => _advance('continue'),
        child: const Text('Continue'),
      ),
    ];
  }

  List<Widget> _noticing(Map<String, dynamic> step) {
    final pairs = step['pairs'];
    final list = pairs is List ? pairs : <dynamic>[];
    return [
      const Text('Noticing', style: TextStyle(fontSize: 18, fontWeight: FontWeight.bold)),
      ...list.whereType<Map>().expand((pair) {
        return [
          Text('You said: ${pair['original_text']}'),
          Text('Stronger: ${pair['corrected_text']}'),
          const SizedBox(height: 8),
        ];
      }),
      ElevatedButton(
        onPressed: _busy ? null : () => _advance('continue'),
        child: const Text('Continue'),
      ),
    ];
  }

  List<Widget> _item(Map<String, dynamic> step) {
    final prompt = step['prompt']?.toString() ?? '';
    final choices = step['choices'];
    final choiceList = choices is List ? choices : <dynamic>[];
    final feedbackText = _lastFeedback?['feedback'];
    String? feedback;
    if (feedbackText is Map && feedbackText['text'] is String) {
      feedback = feedbackText['text'] as String;
    }
    return [
      const Text('Exercise', style: TextStyle(fontSize: 18, fontWeight: FontWeight.bold)),
      Text(prompt),
      if (choiceList.isNotEmpty)
        ...choiceList.whereType<Map>().map((c) {
          final text = c['text']?.toString() ?? '';
          final selected = _answer == text;
          return ListTile(
            title: Text(text),
            leading: Icon(selected ? Icons.radio_button_checked : Icons.radio_button_off),
            onTap: _busy ? null : () => setState(() => _answer = text),
          );
        })
      else
        TextField(
          decoration: const InputDecoration(labelText: 'Your answer'),
          maxLines: 3,
          onChanged: (v) => _answer = v,
        ),
      if (feedback != null) Text('Feedback: $feedback'),
      const SizedBox(height: 8),
      ElevatedButton(
        onPressed: _busy || (_answer.trim().isEmpty && choiceList.isEmpty) ? null : _submitItem,
        child: const Text('Submit'),
      ),
    ];
  }

  List<Widget> _verdict(Map<String, dynamic> step) {
    final verdict = step['verdict']?.toString() == 'improving'
        ? 'Improving'
        : 'Needs more practice';
    return [
      const Text('Run complete', style: TextStyle(fontSize: 18, fontWeight: FontWeight.bold)),
      Text('Verdict: $verdict'),
      TextButton(
        onPressed: () => Navigator.of(context).pushReplacement(
          MaterialPageRoute<void>(
            builder: (_) => ProgressScreen(appState: widget.appState),
          ),
        ),
        child: const Text('View progress'),
      ),
      TextButton(
        onPressed: () => Navigator.of(context).pushReplacement(
          MaterialPageRoute<void>(
            builder: (_) => TodayScreen(appState: widget.appState),
          ),
        ),
        child: const Text('Back to Today'),
      ),
    ];
  }
}