import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import '../api/api_errors.dart';
import '../app_state.dart';
import '../audio/wav.dart';
import '../practice/practice_teach.dart';
import '../theme/tokens.dart';
import '../widgets/reed.dart';
import '../widgets/state_view.dart';
import 'progress_screen.dart';
import 'today_screen.dart';

const int _maxPracticePcmBytes = 960000;
const String _headphonesNotice =
    'Use headphones so the coach\'s voice is not picked up by the microphone.';

class PracticeScreen extends StatefulWidget {
  const PracticeScreen({
    super.key,
    required this.appState,
    this.conceptId,
    this.lexiconItemId,
    this.observationId,
    this.recommendationId,
    this.existingRunId,
  });

  final AppState appState;
  final String? conceptId;
  final int? lexiconItemId;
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
  bool _isRecording = false;
  bool _captureActive = false;
  String? _captureError;
  List<int>? _recordedWav;
  final List<int> _pcmBuffer = [];

  @override
  void initState() {
    super.initState();
    if (widget.conceptId == null &&
        widget.lexiconItemId == null &&
        widget.existingRunId == null) {
      _needConcept = true;
      _starting = false;
    } else {
      _boot();
    }
  }

  @override
  void dispose() {
    unawaited(_releaseMicInProgress());
    super.dispose();
  }

  void _resetCaptureState() {
    _captureActive = false;
    _pcmBuffer.clear();
    _isRecording = false;
    _recordedWav = null;
    _captureError = null;
  }

  Future<void> _releaseMicInProgress() async {
    if (_captureActive || _isRecording) {
      _captureActive = false;
      await widget.appState.capture.stop();
    }
    _isRecording = false;
  }

  void _onPcmFrame(List<int> frame) {
    if (!_captureActive || _pcmBuffer.length >= _maxPracticePcmBytes) {
      return;
    }
    final room = _maxPracticePcmBytes - _pcmBuffer.length;
    if (frame.length > room) {
      _pcmBuffer.addAll(frame.sublist(0, room));
    } else {
      _pcmBuffer.addAll(frame);
    }
    if (_pcmBuffer.length >= _maxPracticePcmBytes) {
      unawaited(_finishRecording());
    }
  }

  Future<void> _finishRecording() async {
    if (!_captureActive && !_isRecording) {
      return;
    }
    _captureActive = false;
    await widget.appState.capture.stop();
    if (!mounted) {
      return;
    }
    setState(() {
      _isRecording = false;
      if (_pcmBuffer.isNotEmpty) {
        _recordedWav = pcm16ToWav(_pcmBuffer);
      } else {
        _recordedWav = null;
      }
    });
  }

  Future<void> _startRecord() async {
    await _releaseMicInProgress();
    setState(() {
      _captureError = null;
      _recordedWav = null;
      _pcmBuffer.clear();
      _isRecording = true;
    });
    _captureActive = true;
    unawaited(HapticFeedback.mediumImpact());
    final ok = await widget.appState.capture.start(onFrame: _onPcmFrame);
    if (!mounted) {
      return;
    }
    if (!ok) {
      _captureActive = false;
      setState(() {
        _isRecording = false;
        _captureError = 'Microphone blocked or unavailable.';
      });
      return;
    }
    if (!_captureActive) {
      setState(() => _isRecording = false);
      return;
    }
  }

  Future<void> _stopRecord() async {
    unawaited(HapticFeedback.lightImpact());
    await _finishRecording();
  }

  int get _recordPercent =>
      (_pcmBuffer.length / _maxPracticePcmBytes * 100).clamp(0, 100).round();

  Future<void> _loadRun(int runId) async {
    await _releaseMicInProgress();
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
      _resetCaptureState();
    });
  }

  Future<void> _boot() async {
    try {
      if (widget.existingRunId != null) {
        await _loadRun(widget.existingRunId!);
        return;
      }
      final conceptId = widget.conceptId;
      final lexiconItemId = widget.lexiconItemId;
      if ((conceptId == null || conceptId.isEmpty) && lexiconItemId == null) {
        setState(() {
          _needConcept = true;
          _starting = false;
        });
        return;
      }
      final created = await widget.appState.api.createPracticeRun(
        conceptId: conceptId,
        lexiconItemId: lexiconItemId,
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
    final spoken = step['spoken'] == true;
    final choices = step['choices'];
    final hasChoices = choices is List && choices.isNotEmpty;
    final answer = _answer.trim();
    final recordedWav = _recordedWav;
    if (spoken) {
      if (recordedWav == null && answer.isEmpty) {
        setState(() {
          _captureError = 'Add a short recording or type your answer.';
        });
        return;
      }
    } else if (!hasChoices && answer.isEmpty) {
      return;
    }
    setState(() => _busy = true);
    setState(() {
      _lastFeedback = null;
      _captureError = null;
    });
    try {
      final Map<String, dynamic> result;
      if (spoken && recordedWav != null) {
        result = await widget.appState.api.submitPracticeAttemptAudio(
          runId,
          itemId,
          recordedWav,
        );
      } else {
        result = await widget.appState.api.submitPracticeAttempt(runId, itemId, answer);
      }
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
    await _releaseMicInProgress();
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
    final showLeave = !_starting &&
        !_needConcept &&
        _error == null &&
        _step != null &&
        _step!['kind'] != 'verdict' &&
        _step!['kind'] != 'abandoned';

    return Scaffold(
      appBar: AppBar(
        title: const Text('Practice'),
        actions: [
          if (showLeave)
            TextButton(
              onPressed: _busy ? null : _leave,
              child: const Text('Leave practice'),
            ),
        ],
      ),
      body: StudioContent(
        child: ListView(
          children: [
            if (_needConcept)
              StateView.empty(
                emptyMessage: 'Open practice from Review or Today.',
                emptyActionLabel: 'Back to Today',
                onEmptyAction: () => Navigator.of(context).pushReplacement(
                  MaterialPageRoute<void>(
                    builder: (_) => TodayScreen(appState: widget.appState),
                  ),
                ),
              ),
            if (_starting) const StateView.loading(),
            if (_error != null) StateView.error(errorMessage: _error, onRetry: _boot),
            if (!_starting && !_needConcept && _error == null && _step != null) ...[
              if (_status != null) ...[
                ConsolePanel(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(_stageHeader(), style: StudioTokens.mono(context, color: StudioTokens.text)),
                      if (_progressLabel != null)
                        Text('Progress: $_progressLabel', style: StudioTokens.mono(context)),
                      if (_status!['card_reviewed'] == false)
                        Text('Draft card', style: StudioTokens.mono(context, color: StudioTokens.amber)),
                    ],
                  ),
                ),
                const SizedBox(height: StudioTokens.spaceUnit * 2),
              ],
              ..._stepBody(),
            ],
          ],
        ),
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
      const SectionLabel('Teach'),
      ConsolePanel(
        accentColor: StudioTokens.muted,
        child: IgnorePointer(
          child: PracticeTeachBlock(sections: sections, cardReviewed: cardReviewed),
        ),
      ),
      const SizedBox(height: StudioTokens.spaceUnit * 2),
      FilledButton(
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
    final spoken = step['spoken'] == true;
    final choices = step['choices'];
    final choiceList = choices is List ? choices : <dynamic>[];
    final feedbackText = _lastFeedback?['feedback'];
    String? feedback;
    if (feedbackText is Map && feedbackText['text'] is String) {
      feedback = feedbackText['text'] as String;
    }
    final answer = _answer.trim();
    final canSubmit = spoken
        ? !_isRecording && (_recordedWav != null || answer.isNotEmpty)
        : answer.isNotEmpty;
    return [
      SectionLabel(spoken ? 'Spoken' : 'Check'),
      ConsolePanel(
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(prompt, style: StudioTokens.prose(context)),
          ],
        ),
      ),
      const SizedBox(height: StudioTokens.spaceUnit * 2),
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
      else if (!spoken)
        TextField(
          decoration: const InputDecoration(labelText: 'Your answer'),
          maxLines: 3,
          onChanged: (v) => setState(() => _answer = v),
        ),
      if (spoken) ...[
        Text(_headphonesNotice, style: StudioTokens.prose(context, fontSize: 14)),
        const SizedBox(height: StudioTokens.spaceUnit),
        Reed(serverState: _isRecording ? 'listening' : 'idle'),
        Text(
          '30 s max · $_recordPercent%',
          style: StudioTokens.mono(context, color: StudioTokens.text),
        ),
        const SizedBox(height: StudioTokens.spaceUnit),
        if (!_isRecording)
          FilledButton(
            onPressed: _busy ? null : () async => _startRecord(),
            child: const Text('Record'),
          )
        else
          FilledButton(
            onPressed: _busy ? null : () async => _stopRecord(),
            child: const Text('Stop'),
          ),
        if (_recordedWav != null)
          Text('Recording ready', style: StudioTokens.mono(context, color: StudioTokens.successSage)),
        if (_captureError != null)
          Padding(
            padding: const EdgeInsets.only(top: StudioTokens.spaceUnit),
            child: Text(
              _captureError!,
              style: StudioTokens.mono(context, color: StudioTokens.errorClay),
            ),
          ),
        const SizedBox(height: StudioTokens.spaceUnit),
        TextField(
          decoration: const InputDecoration(labelText: 'Or type your answer'),
          maxLines: 2,
          onChanged: (v) => setState(() => _answer = v),
        ),
      ],
      if (feedback != null) Text('Feedback: $feedback'),
      const SizedBox(height: 8),
      ElevatedButton(
        onPressed: _busy || !canSubmit ? null : _submitItem,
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