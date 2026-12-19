import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import '../api/api_errors.dart';
import '../session_active.dart';
import '../app_state.dart';
import '../audio/wav.dart';
import '../practice/practice_teach.dart';
import '../theme/app_theme.dart';
import '../theme/tokens.dart';
import '../widgets/state_view.dart';
import 'progress_screen.dart';
import 'talk_screen.dart';
import 'today_screen.dart';

const int _maxPracticePcmBytes = 960000;
const int _practiceSampleBytesPerSecond = 32000;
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
  String? _conceptTitle;
  String _answer = '';
  final Map<int, TextEditingController> _answerControllers = {};
  int? _activeItemId;
  String? _itemError;
  Map<String, dynamic>? _lastFeedback;
  bool _busy = false;
  bool _leftRun = false;
  bool _isRecording = false;
  bool _captureActive = false;
  String? _captureError;
  List<int>? _recordedWav;
  final List<int> _pcmBuffer = [];
  Timer? _recordTick;
  DateTime? _recordStartedAt;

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
    _recordTick?.cancel();
    unawaited(_releaseMicInProgress());
    for (final c in _answerControllers.values) {
      c.dispose();
    }
    super.dispose();
  }

  TextEditingController _textControllerForItem(int itemId) {
    if (_activeItemId != itemId) {
      for (final c in _answerControllers.values) {
        c.dispose();
      }
      _answerControllers.clear();
      _activeItemId = itemId;
    }
    final existing = _answerControllers[itemId];
    if (existing != null) {
      return existing;
    }
    final controller = TextEditingController();
    _answerControllers[itemId] = controller;
    return controller;
  }

  bool get _canGoBack {
    if (_leftRun || _status == null || _step == null) {
      return false;
    }
    return _status!['can_go_back'] == true;
  }

  void _resetCaptureState() {
    _captureActive = false;
    _pcmBuffer.clear();
    _isRecording = false;
    _recordedWav = null;
    _captureError = null;
    _recordStartedAt = null;
    _recordTick?.cancel();
    _recordTick = null;
  }

  Future<void> _releaseMicInProgress() async {
    if (_captureActive || _isRecording) {
      _captureActive = false;
      await widget.appState.capture.stop();
    }
    _isRecording = false;
    _recordTick?.cancel();
    _recordTick = null;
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

  int get _recordElapsedSeconds {
    if (_recordStartedAt != null && _isRecording) {
      return DateTime.now().difference(_recordStartedAt!).inSeconds.clamp(0, 30);
    }
    if (_pcmBuffer.isNotEmpty) {
      return (_pcmBuffer.length / _practiceSampleBytesPerSecond).floor().clamp(0, 30);
    }
    return 0;
  }

  Future<void> _finishRecording() async {
    if (!_captureActive && !_isRecording) {
      return;
    }
    _captureActive = false;
    _recordTick?.cancel();
    _recordTick = null;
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
      _recordStartedAt = DateTime.now();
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
        _recordStartedAt = null;
        _captureError = 'Microphone blocked or unavailable.';
      });
      return;
    }
    if (!_captureActive) {
      setState(() => _isRecording = false);
      return;
    }
    _recordTick?.cancel();
    _recordTick = Timer.periodic(const Duration(seconds: 1), (_) {
      if (mounted && _isRecording) {
        setState(() {});
      }
    });
  }

  Future<void> _stopRecord() async {
    unawaited(HapticFeedback.lightImpact());
    await _finishRecording();
  }

  int get _recordPercent =>
      (_pcmBuffer.length / _maxPracticePcmBytes * 100).clamp(0, 100).round();

  void _rememberConceptTitle(Map<String, dynamic> step) {
    final sections = step['sections'];
    if (sections is Map) {
      final explain = sections['explain'];
      if (explain is Map && explain['what'] is String) {
        _conceptTitle = explain['what'] as String;
        return;
      }
    }
    final conceptId = step['concept_id']?.toString();
    if (conceptId != null && conceptId.isNotEmpty && _conceptTitle == null) {
      _conceptTitle = conceptId;
    }
  }

  Future<void> _loadRun(int runId) async {
    await _releaseMicInProgress();
    final results = await Future.wait([
      widget.appState.api.getPracticeNext(runId),
      widget.appState.api.getPracticeRun(runId),
    ]);
    final step = Map<String, dynamic>.from(results[0] as Map);
    setState(() {
      _runId = runId;
      _step = step;
      _status = Map<String, dynamic>.from(results[1] as Map);
      _starting = false;
      _lastFeedback = null;
      _answer = '';
      _itemError = null;
      _leftRun = false;
      _resetCaptureState();
      if (step['kind'] == 'item' && step['item_id'] is int) {
        final itemId = step['item_id'] as int;
        final controller = _textControllerForItem(itemId);
        controller.text = '';
        _answer = '';
      }
      if (step['kind'] == 'teach') {
        _rememberConceptTitle(step);
      }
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
      final created = await _createOrResumeRun(
        conceptId: conceptId,
        lexiconItemId: lexiconItemId,
      );
      if (created == null) {
        return;
      }
      await _loadRun(created);
    } catch (e) {
      setState(() {
        _starting = false;
        _error = e is ApiException ? e.message : 'Could not start practice.';
      });
    }
  }

  Future<int?> _createOrResumeRun({
    String? conceptId,
    int? lexiconItemId,
    String? replaceActive,
  }) async {
    try {
      final created = await widget.appState.api.createPracticeRun(
        conceptId: conceptId,
        lexiconItemId: lexiconItemId,
        sourceObservationId: widget.observationId,
        recommendationId: widget.recommendationId,
        replaceActive: replaceActive,
      );
      return created['run_id'] as int;
    } on ApiException catch (e) {
      if (e.status != 409 || e.code != 'SESSION_ACTIVE') {
        rethrow;
      }
      if (replaceActive != null) {
        rethrow;
      }
      final extras = e.extras ?? {};
      final mode = extras['mode']?.toString() ?? '';
      final runId = runIdFromExtras(extras);
      final activeConcept = conceptIdFromExtras(extras);
      if (mode == 'practice' &&
          runId != null &&
          conceptId != null &&
          activeConcept == conceptId) {
        return runId;
      }
      if (!mounted) {
        return null;
      }
      final startInstead = await showSessionActiveSheet(context);
      if (!mounted) {
        return null;
      }
      if (startInstead) {
        return _createOrResumeRun(
          conceptId: conceptId,
          lexiconItemId: lexiconItemId,
          replaceActive: 'abandon',
        );
      }
      final resumeRun = runIdFromExtras(extras);
      if (mode == 'practice' && resumeRun != null) {
        return resumeRun;
      }
      final sid = sessionIdFromExtras(extras);
      if (sid != null && mode != 'practice') {
        if (mounted) {
          await Navigator.of(context).push(
            MaterialPageRoute<void>(
              builder: (_) => TalkScreen(
                appState: widget.appState,
                pendingSession: {
                  'id': sid,
                  'ws_url': '/ws/v1/session/$sid',
                },
              ),
            ),
          );
        }
        return null;
      }
      setState(() {
        _starting = false;
        _error = 'Could not start practice.';
      });
      return null;
    }
  }

  double? get _progressFraction {
    final progress = _status?['progress'];
    if (progress is! Map) {
      return null;
    }
    final done = progress['done'];
    final total = progress['total'];
    if (done is int && total is int && total > 0) {
      return (done / total).clamp(0.0, 1.0);
    }
    return null;
  }

  String? get _progressLabel {
    final progress = _status?['progress'];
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

  Future<void> _advanceBack() async => _advance('back');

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
        _itemError = null;
        if (_step!['kind'] == 'item' && _step!['item_id'] is int) {
          final itemId = _step!['item_id'] as int;
          final controller = _textControllerForItem(itemId);
          controller.text = '';
          _answer = '';
        }
        if (_step!['kind'] == 'teach') {
          _rememberConceptTitle(_step!);
        }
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
    final controller =
        step['item_id'] is int ? _textControllerForItem(step['item_id'] as int) : null;
    final answer = hasChoices
        ? _answer.trim()
        : (controller?.text ?? _answer).trim();
    final recordedWav = _recordedWav;
    if (spoken) {
      if (recordedWav == null && answer.isEmpty) {
        setState(() {
          _captureError = 'Add a short recording or type your answer.';
          _itemError = null;
        });
        return;
      }
    } else if (answer.isEmpty) {
      setState(() {
        _itemError = hasChoices ? 'Choose an answer before continuing.' : 'Enter an answer before submitting.';
        _captureError = null;
      });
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

  void _clearItemForRetry() {
    setState(() {
      _lastFeedback = null;
      _answer = '';
      _itemError = null;
      if (_activeItemId != null) {
        _answerControllers[_activeItemId!]?.clear();
      }
      _resetCaptureState();
    });
  }

  Future<void> _leave({bool popAfter = false}) async {
    final runId = _runId;
    if (runId == null || _leftRun) {
      if (popAfter && mounted) {
        Navigator.of(context).pop();
      }
      return;
    }
    await _releaseMicInProgress();
    setState(() => _busy = true);
    try {
      await widget.appState.api.endPracticeRun(runId);
      if (!mounted) {
        return;
      }
      setState(() {
        _leftRun = true;
        _step = {'kind': 'abandoned'};
        _status = {
          ...?_status,
          'stage': 'abandoned',
        };
        _lastFeedback = null;
        _itemError = null;
      });
      if (popAfter && mounted) {
        Navigator.of(context).pop();
      }
    } catch (_) {
      if (mounted) {
        setState(() {
          _error = 'Could not end practice. Try again.';
        });
      }
    } finally {
      if (mounted) {
        setState(() => _busy = false);
      }
    }
  }

  Future<void> _onSystemBack() async {
    final showLeave = !_starting &&
        !_needConcept &&
        _error == null &&
        _step != null &&
        _step!['kind'] != 'verdict' &&
        _step!['kind'] != 'abandoned' &&
        !_leftRun;
    if (showLeave) {
      await _leave(popAfter: true);
    } else if (mounted) {
      Navigator.of(context).pop();
    }
  }

  String _stageDisplayName(String? stage) {
    switch (stage) {
      case 'diagnose':
        return 'Warm-up';
      case 'teach':
        return 'Teach';
      case 'noticing':
        return 'Noticing';
      case 'controlled':
      case 'guided':
      case 'transfer':
        return 'Practice';
      case 'verdict':
        return 'Summary';
      case 'abandoned':
        return 'Ended';
      default:
        return stage?.isNotEmpty == true ? stage! : 'Practice';
    }
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final showLeave = !_starting &&
        !_needConcept &&
        _error == null &&
        _step != null &&
        _step!['kind'] != 'verdict' &&
        _step!['kind'] != 'abandoned';

    return PopScope(
      canPop: false,
      onPopInvokedWithResult: (didPop, result) {
        if (!didPop) {
          unawaited(_onSystemBack());
        }
      },
      child: Scaffold(
      appBar: AppBar(
        title: const Text('Practice'),
        automaticallyImplyLeading: true,
        leading: BackButton(
          onPressed: _busy ? null : _onSystemBack,
        ),
        actions: [
          if (showLeave)
            TextButton(
              onPressed: _busy ? null : () => _leave(popAfter: true),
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
              _PracticeRunHeader(
                conceptTitle: _conceptTitle,
                stageLabel: _stageDisplayName(_status?['stage']?.toString()),
                progressLabel: _progressLabel,
                progressValue: _progressFraction,
                cardReviewed: _status?['card_reviewed'] != false,
              ),
              const SizedBox(height: AppSpacing.space24),
              ..._stepBody(theme),
            ],
          ],
        ),
      ),
    ),
    );
  }

  Widget? _previousButton() {
    if (!_canGoBack || _busy) {
      return null;
    }
    return Padding(
      padding: const EdgeInsets.only(bottom: AppSpacing.space16),
      child: Align(
        alignment: Alignment.centerLeft,
        child: TextButton(
          onPressed: _advanceBack,
          child: const Text('Previous'),
        ),
      ),
    );
  }

  List<Widget> _stepBody(ThemeData theme) {
    final step = _step!;
    final kind = step['kind']?.toString() ?? '';
    switch (kind) {
      case 'diagnose':
        return _diagnose(theme, step);
      case 'teach':
        return _teach(theme, step);
      case 'noticing':
        return _noticing(theme, step);
      case 'item':
        return _item(theme, step);
      case 'verdict':
        return _verdict(theme, step);
      case 'abandoned':
        return _abandoned(theme);
      default:
        return [Text('Unknown step: $kind')];
    }
  }

  List<Widget> _diagnose(ThemeData theme, Map<String, dynamic> step) {
    final evidence = step['evidence'];
    final rows = evidence is List ? evidence : <dynamic>[];
    final message = step['message']?.toString();
    return [
      Text(
        'What we will practise',
        style: theme.textTheme.headlineSmall,
      ),
      const SizedBox(height: AppSpacing.space12),
      Text(
        message ??
            'A short, focused round on one pattern — one step at a time.',
        style: theme.textTheme.bodyLarge?.copyWith(color: AppColors.inkMuted),
      ),
      if (rows.isNotEmpty) ...[
        const SizedBox(height: AppSpacing.space24),
        Text(
          'YOUR RECENT EXAMPLES',
          style: theme.textTheme.labelMedium?.copyWith(
            letterSpacing: 0.6,
            fontWeight: FontWeight.w600,
            color: AppColors.inkMuted,
          ),
        ),
        const SizedBox(height: AppSpacing.space12),
        ...rows.whereType<Map>().map((row) {
          final quote = row['quote'] ?? row['text'] ?? '';
          return Padding(
            padding: const EdgeInsets.only(bottom: AppSpacing.space12),
            child: Container(
              width: double.infinity,
              padding: const EdgeInsets.all(AppSpacing.space16),
              decoration: BoxDecoration(
                color: AppColors.surface,
                borderRadius: BorderRadius.circular(AppRadius.radiusMd),
                border: Border.all(color: AppColors.hairline),
              ),
              child: Text(quote.toString(), style: AppTheme.quoteStyle()),
            ),
          );
        }),
      ] else ...[
        const SizedBox(height: AppSpacing.space16),
        Text(
          'No confirmed examples yet — we will still teach the pattern.',
          style: theme.textTheme.bodyMedium,
        ),
      ],
      const SizedBox(height: AppSpacing.space32),
      SizedBox(
        width: double.infinity,
        child: FilledButton(
          onPressed: _busy ? null : () => _advance('start'),
          child: const Text('Continue'),
        ),
      ),
    ];
  }

  List<Widget> _teach(ThemeData theme, Map<String, dynamic> step) {
    final sectionsRaw = step['sections'];
    final sections = sectionsRaw is Map ? Map<String, dynamic>.from(sectionsRaw) : <String, dynamic>{};
    final cardReviewed = _status?['card_reviewed'] != false;
    return [
      Text('Teach', style: theme.textTheme.headlineSmall),
      const SizedBox(height: AppSpacing.space8),
      Text(
        'Correct models only — read these before you practise.',
        style: theme.textTheme.bodyMedium?.copyWith(color: AppColors.inkMuted),
      ),
      const SizedBox(height: AppSpacing.space16),
      PracticeTeachBlock(sections: sections, cardReviewed: cardReviewed),
      if (_previousButton() != null) ...[
        const SizedBox(height: AppSpacing.space24),
        _previousButton()!,
      ],
      const SizedBox(height: AppSpacing.space32),
      SizedBox(
        width: double.infinity,
        child: FilledButton(
          onPressed: _busy ? null : () => _advance('continue'),
          child: const Text('Continue'),
        ),
      ),
    ];
  }

  List<Widget> _noticing(ThemeData theme, Map<String, dynamic> step) {
    final pairs = step['pairs'];
    final list = pairs is List ? pairs : <dynamic>[];
    return [
      Text('Noticing', style: theme.textTheme.headlineSmall),
      const SizedBox(height: AppSpacing.space12),
      Text(
        'Compare what you said with a stronger form.',
        style: theme.textTheme.bodyLarge?.copyWith(color: AppColors.inkMuted),
      ),
      const SizedBox(height: AppSpacing.space24),
      ...list.whereType<Map>().expand((pair) {
        return [
          Container(
            width: double.infinity,
            margin: const EdgeInsets.only(bottom: AppSpacing.space16),
            padding: const EdgeInsets.all(AppSpacing.space16),
            decoration: BoxDecoration(
              color: AppColors.surface,
              borderRadius: BorderRadius.circular(AppRadius.radiusMd),
              border: Border.all(color: AppColors.hairline),
            ),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  'YOU SAID',
                  style: theme.textTheme.labelSmall?.copyWith(letterSpacing: 0.5),
                ),
                const SizedBox(height: AppSpacing.space8),
                Text(
                  pair['original_text']?.toString() ?? '',
                  style: AppTheme.quoteStyle(color: AppColors.inkMuted),
                ),
                const SizedBox(height: AppSpacing.space16),
                Divider(color: AppColors.hairline),
                const SizedBox(height: AppSpacing.space12),
                Text(
                  'STRONGER',
                  style: theme.textTheme.labelSmall?.copyWith(
                    letterSpacing: 0.5,
                    color: StatusColors.positive,
                  ),
                ),
                const SizedBox(height: AppSpacing.space8),
                Text(
                  pair['corrected_text']?.toString() ?? '',
                  style: AppTheme.quoteStyle(color: AppColors.ink),
                ),
              ],
            ),
          ),
        ];
      }),
      if (_previousButton() != null) ...[
        const SizedBox(height: AppSpacing.space16),
        _previousButton()!,
      ],
      const SizedBox(height: AppSpacing.space16),
      SizedBox(
        width: double.infinity,
        child: FilledButton(
          onPressed: _busy ? null : () => _advance('continue'),
          child: const Text('Continue'),
        ),
      ),
    ];
  }

  List<Widget> _item(ThemeData theme, Map<String, dynamic> step) {
    final prompt = step['prompt']?.toString() ?? '';
    final instructions = step['instructions']?.toString();
    final incorrectSentence = step['incorrect_sentence']?.toString();
    final spoken = step['spoken'] == true;
    final choices = step['choices'];
    final choiceList = choices is List ? choices : <dynamic>[];
    final feedbackMap = _lastFeedback?['feedback'];
    String? feedbackText;
  String? feedbackKind;
    if (feedbackMap is Map) {
      if (feedbackMap['text'] is String) {
        final rawText = feedbackMap['text'] as String;
        if (rawText.trim().isNotEmpty) {
          feedbackText = rawText;
        }
      }
      feedbackKind = feedbackMap['kind']?.toString();
    }
    final youSaid = _lastFeedback?['you_said']?.toString();
    final outcome = _lastFeedback?['outcome']?.toString();
    final nextAction = _lastFeedback?['next']?.toString();
    final itemId = step['item_id'] as int;
    final textController = _textControllerForItem(itemId);
    final answer = (choiceList.isNotEmpty ? _answer : textController.text).trim();
    final canSubmit = spoken
        ? !_isRecording && (_recordedWav != null || textController.text.trim().isNotEmpty)
        : true;
    final micBlocked = _captureError != null &&
        _captureError!.toLowerCase().contains('unavailable');

    return [
      Text(
        prompt,
        style: theme.textTheme.headlineSmall?.copyWith(
          fontSize: AppTypography.titleSize,
          height: AppTypography.lineHeight,
        ),
      ),
      if (incorrectSentence != null && incorrectSentence.isNotEmpty) ...[
        const SizedBox(height: AppSpacing.space16),
        Container(
          width: double.infinity,
          padding: const EdgeInsets.all(AppSpacing.space16),
          decoration: BoxDecoration(
            color: AppColors.surface,
            borderRadius: BorderRadius.circular(AppRadius.radiusMd),
            border: Border.all(color: AppColors.hairline),
          ),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                'FIX THIS SENTENCE',
                style: theme.textTheme.labelMedium?.copyWith(
                  letterSpacing: 0.6,
                  fontWeight: FontWeight.w600,
                  color: AppColors.inkMuted,
                ),
              ),
              const SizedBox(height: AppSpacing.space8),
              Text(incorrectSentence, style: AppTheme.quoteStyle()),
            ],
          ),
        ),
      ],
      if (instructions != null && instructions.isNotEmpty) ...[
        const SizedBox(height: AppSpacing.space16),
        Text(
          instructions,
          style: theme.textTheme.bodyLarge?.copyWith(color: AppColors.inkMuted),
        ),
      ],
      const SizedBox(height: AppSpacing.space24),
      if (choiceList.isNotEmpty)
        ...choiceList.whereType<Map>().map((c) {
          final text = c['text']?.toString() ?? '';
          final selected = _answer == text;
          return Padding(
            padding: const EdgeInsets.only(bottom: AppSpacing.space8),
            child: Material(
              color: selected ? StatusColors.infoTint() : AppColors.surface,
              borderRadius: BorderRadius.circular(AppRadius.radiusMd),
              child: InkWell(
                borderRadius: BorderRadius.circular(AppRadius.radiusMd),
                onTap: _busy
                    ? null
                    : () => setState(() {
                          _answer = text;
                          _itemError = null;
                        }),
                child: Container(
                  width: double.infinity,
                  padding: const EdgeInsets.symmetric(
                    horizontal: AppSpacing.space16,
                    vertical: AppSpacing.space12,
                  ),
                  decoration: BoxDecoration(
                    borderRadius: BorderRadius.circular(AppRadius.radiusMd),
                    border: Border.all(
                      color: selected ? StatusColors.info : AppColors.hairline,
                      width: selected ? 2 : 1,
                    ),
                  ),
                  child: Row(
                    children: [
                      Icon(
                        selected ? Icons.radio_button_checked : Icons.radio_button_off,
                        color: selected ? AppColors.accent : AppColors.inkMuted,
                      ),
                      const SizedBox(width: AppSpacing.space12),
                      Expanded(child: Text(text, style: theme.textTheme.bodyLarge)),
                    ],
                  ),
                ),
              ),
            ),
          );
        })
      else if (!spoken)
        TextField(
          controller: textController,
          decoration: const InputDecoration(labelText: 'Your answer'),
          maxLines: 3,
          onChanged: (v) => setState(() {
            _answer = v;
            _itemError = null;
          }),
        ),
      if (spoken) ...[
        Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            const Icon(Icons.headphones_outlined, size: 20, color: AppColors.inkMuted),
            const SizedBox(width: AppSpacing.space8),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(_headphonesNotice, style: theme.textTheme.bodySmall),
                  if (!micBlocked)
                    Padding(
                      padding: const EdgeInsets.only(top: AppSpacing.space4),
                      child: Text(
                        'Up to 30 seconds per recording.',
                        style: theme.textTheme.bodySmall,
                      ),
                    )
                  else
                    Padding(
                      padding: const EdgeInsets.only(top: AppSpacing.space4),
                      child: Text(
                        'Type your answer below.',
                        style: theme.textTheme.bodySmall?.copyWith(
                          color: StatusColors.attention,
                        ),
                      ),
                    ),
                ],
              ),
            ),
          ],
        ),
        const SizedBox(height: AppSpacing.space16),
        if (!micBlocked) ...[
          Container(
            width: double.infinity,
            padding: const EdgeInsets.all(AppSpacing.space16),
            decoration: BoxDecoration(
              color: _isRecording ? StatusColors.errorTint(0.08) : AppColors.surfaceRaised,
              borderRadius: BorderRadius.circular(AppRadius.radiusLg),
              border: Border.all(
                color: _isRecording ? StatusColors.error.withValues(alpha: 0.35) : AppColors.hairline,
              ),
            ),
            child: Column(
              children: [
                Icon(
                  _isRecording ? Icons.mic : Icons.mic_none_outlined,
                  size: 36,
                  color: _isRecording ? StatusColors.error : AppColors.accent,
                  semanticLabel: _isRecording ? 'Recording' : 'Not recording',
                ),
                const SizedBox(height: AppSpacing.space8),
                Text(
                  _isRecording
                      ? 'Recording · $_recordElapsedSeconds s / 30 s'
                      : (_recordedWav != null
                          ? 'Recording ready · $_recordElapsedSeconds s'
                          : 'Tap record when you are ready'),
                  style: theme.textTheme.labelLarge,
                  textAlign: TextAlign.center,
                ),
                if (_isRecording || _recordedWav != null) ...[
                  const SizedBox(height: AppSpacing.space12),
                  ClipRRect(
                    borderRadius: BorderRadius.circular(AppRadius.radiusPill),
                    child: LinearProgressIndicator(
                      value: _isRecording ? null : _recordPercent / 100,
                      minHeight: 4,
                      backgroundColor: AppColors.hairline,
                      color: _isRecording ? StatusColors.error : StatusColors.positive,
                    ),
                  ),
                ],
              ],
            ),
          ),
          const SizedBox(height: AppSpacing.space16),
          SizedBox(
            width: double.infinity,
            child: FilledButton.icon(
              onPressed: _busy
                  ? null
                  : () async {
                      if (_isRecording) {
                        await _stopRecord();
                      } else {
                        await _startRecord();
                      }
                    },
              icon: Icon(_isRecording ? Icons.stop_rounded : Icons.mic),
              label: Text(_isRecording ? 'Stop' : 'Record'),
            ),
          ),
          const SizedBox(height: AppSpacing.space16),
        ],
        TextField(
          controller: textController,
          decoration: InputDecoration(
            labelText: micBlocked ? 'Your answer (typed)' : 'Or type your answer',
          ),
          maxLines: 2,
          onChanged: (v) => setState(() {
            _answer = v;
            _itemError = null;
          }),
        ),
        if (_captureError != null)
          Padding(
            padding: const EdgeInsets.only(top: AppSpacing.space12),
            child: Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const Icon(Icons.mic_off_outlined, size: 18, color: StatusColors.attention),
                const SizedBox(width: AppSpacing.space8),
                Expanded(
                  child: Text(
                    _captureError!,
                    style: theme.textTheme.bodySmall?.copyWith(color: StatusColors.attention),
                  ),
                ),
              ],
            ),
          ),
      ],
      if (feedbackText != null) ...[
        const SizedBox(height: AppSpacing.space24),
        _AttemptFeedbackCard(
          outcome: outcome,
          feedbackKind: feedbackKind,
          feedbackText: feedbackText,
          youSaid: youSaid,
        ),
        if (nextAction == 'retry') ...[
          const SizedBox(height: AppSpacing.space16),
          SizedBox(
            width: double.infinity,
            child: OutlinedButton(
              onPressed: _busy ? null : _clearItemForRetry,
              child: const Text('Clear answer'),
            ),
          ),
        ],
      ],
      if (_itemError != null)
        Padding(
          padding: const EdgeInsets.only(top: AppSpacing.space12),
          child: Text(
            _itemError!,
            style: theme.textTheme.bodySmall?.copyWith(color: StatusColors.attention),
          ),
        ),
      if (_previousButton() != null) ...[
        const SizedBox(height: AppSpacing.space16),
        _previousButton()!,
      ],
      const SizedBox(height: AppSpacing.space24),
      SizedBox(
        width: double.infinity,
        child: ElevatedButton(
          onPressed: _busy || !canSubmit ? null : _submitItem,
          child: Text(choiceList.isNotEmpty ? 'Continue' : 'Submit'),
        ),
      ),
    ];
  }

  List<Widget> _verdict(ThemeData theme, Map<String, dynamic> step) {
    final improving = step['verdict']?.toString() == 'improving';
    final label = improving ? 'Improving' : 'Needs more';
    final evidence = step['evidence'];
    final lines = evidence is List ? evidence.whereType<String>().toList() : <String>[];
    final icon = improving ? Icons.trending_up_rounded : Icons.loop_rounded;
    final color = improving ? StatusColors.positive : StatusColors.attention;
    final tint = improving ? StatusColors.positiveTint() : StatusColors.attentionTint();

    return [
      Container(
        width: double.infinity,
        padding: const EdgeInsets.all(AppSpacing.space24),
        decoration: BoxDecoration(
          color: AppColors.surface,
          borderRadius: BorderRadius.circular(AppRadius.radiusLg),
          border: Border.all(color: AppColors.hairline),
        ),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Container(
              padding: const EdgeInsets.symmetric(
                horizontal: AppSpacing.space12,
                vertical: AppSpacing.space8,
              ),
              decoration: BoxDecoration(
                color: tint,
                borderRadius: BorderRadius.circular(AppRadius.radiusMd),
                border: Border.all(color: color.withValues(alpha: 0.35)),
              ),
              child: Row(
                mainAxisSize: MainAxisSize.min,
                children: [
                  Icon(icon, size: 20, color: color, semanticLabel: label),
                  const SizedBox(width: AppSpacing.space8),
                  Text(
                    label,
                    style: theme.textTheme.labelLarge?.copyWith(
                      color: color,
                      fontWeight: FontWeight.w600,
                    ),
                  ),
                ],
              ),
            ),
            const SizedBox(height: AppSpacing.space16),
            Text('Run complete', style: theme.textTheme.headlineSmall),
            if (lines.isNotEmpty) ...[
              const SizedBox(height: AppSpacing.space12),
              ...lines.map(
                (line) => Padding(
                  padding: const EdgeInsets.only(bottom: AppSpacing.space8),
                  child: Text(line, style: theme.textTheme.bodyMedium),
                ),
              ),
            ],
          ],
        ),
      ),
      const SizedBox(height: AppSpacing.space32),
      SizedBox(
        width: double.infinity,
        child: FilledButton(
          onPressed: () => Navigator.of(context).pop(),
          child: const Text('Done'),
        ),
      ),
      const SizedBox(height: AppSpacing.space8),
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

  List<Widget> _abandoned(ThemeData theme) {
    return [
      ConsolePanel(
        accentColor: StatusColors.info,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                const Icon(Icons.pause_circle_outline, color: StatusColors.info),
                const SizedBox(width: AppSpacing.space8),
                Text(
                  'Practice ended',
                  style: theme.textTheme.titleMedium,
                ),
              ],
            ),
            const SizedBox(height: AppSpacing.space12),
            Text(
              'You left this run. You can start again from Today when you are ready.',
              style: theme.textTheme.bodyMedium,
            ),
          ],
        ),
      ),
      const SizedBox(height: AppSpacing.space24),
      SizedBox(
        width: double.infinity,
        child: FilledButton(
          onPressed: () => Navigator.of(context).pop(),
          child: const Text('Done'),
        ),
      ),
    ];
  }
}

class _PracticeRunHeader extends StatelessWidget {
  const _PracticeRunHeader({
    required this.conceptTitle,
    required this.stageLabel,
    required this.progressLabel,
    required this.progressValue,
    required this.cardReviewed,
  });

  final String? conceptTitle;
  final String stageLabel;
  final String? progressLabel;
  final double? progressValue;
  final bool cardReviewed;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        if (conceptTitle != null && conceptTitle!.isNotEmpty)
          Text(
            conceptTitle!,
            style: theme.textTheme.titleLarge?.copyWith(
              fontWeight: AppTypography.titleWeight,
            ),
          ),
        const SizedBox(height: AppSpacing.space8),
        Row(
          children: [
            Text(
              stageLabel,
              style: theme.textTheme.labelMedium?.copyWith(
                letterSpacing: 0.2,
                color: AppColors.accent,
                fontWeight: FontWeight.w600,
              ),
            ),
            if (progressLabel != null) ...[
              const Spacer(),
              Text(
                progressLabel!,
                style: theme.textTheme.labelMedium?.copyWith(
                  color: AppColors.inkMuted,
                  fontFeatures: const [FontFeature.tabularFigures()],
                ),
              ),
            ],
          ],
        ),
        if (progressValue != null) ...[
          const SizedBox(height: AppSpacing.space12),
          ClipRRect(
            borderRadius: BorderRadius.circular(AppRadius.radiusPill),
            child: LinearProgressIndicator(
              value: progressValue,
              minHeight: 6,
              backgroundColor: AppColors.hairline,
              color: AppColors.accent,
            ),
          ),
        ],
        if (!cardReviewed) ...[
          const SizedBox(height: AppSpacing.space12),
          Text(
            'Draft teaching card',
            style: theme.textTheme.bodySmall?.copyWith(color: StatusColors.attention),
          ),
        ],
      ],
    );
  }
}

class _AttemptFeedbackCard extends StatelessWidget {
  const _AttemptFeedbackCard({
    required this.outcome,
    required this.feedbackKind,
    required this.feedbackText,
    required this.youSaid,
  });

  final String? outcome;
  final String? feedbackKind;
  final String feedbackText;
  final String? youSaid;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final status = _feedbackStatus(outcome, feedbackKind);
    return Container(
      width: double.infinity,
      padding: const EdgeInsets.all(AppSpacing.space16),
      decoration: BoxDecoration(
        color: status.tint,
        borderRadius: BorderRadius.circular(AppRadius.radiusMd),
        border: Border.all(color: status.color.withValues(alpha: 0.35)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Icon(status.icon, size: 20, color: status.color, semanticLabel: status.label),
              const SizedBox(width: AppSpacing.space8),
              Text(
                status.label,
                style: theme.textTheme.labelLarge?.copyWith(
                  color: status.color,
                  fontWeight: FontWeight.w600,
                ),
              ),
            ],
          ),
          const SizedBox(height: AppSpacing.space12),
          Text(feedbackText, style: theme.textTheme.bodyLarge),
          if (youSaid != null && youSaid!.isNotEmpty) ...[
            const SizedBox(height: AppSpacing.space16),
            Text(
              'YOU SAID',
              style: theme.textTheme.labelSmall?.copyWith(letterSpacing: 0.5),
            ),
            const SizedBox(height: AppSpacing.space8),
            Text(youSaid!, style: AppTheme.quoteStyle()),
          ],
        ],
      ),
    );
  }

  static _FeedbackStatus _feedbackStatus(String? outcome, String? kind) {
    if (outcome == 'correct') {
      return _FeedbackStatus(
        label: 'Correct',
        icon: Icons.check_circle_outline,
        color: StatusColors.positive,
        tint: StatusColors.positiveTint(),
      );
    }
    if (kind == 'hint') {
      return _FeedbackStatus(
        label: 'Hint',
        icon: Icons.lightbulb_outline,
        color: StatusColors.info,
        tint: StatusColors.infoTint(),
      );
    }
    if (outcome == 'incorrect') {
      return _FeedbackStatus(
        label: 'Not quite',
        icon: Icons.info_outline,
        color: StatusColors.attention,
        tint: StatusColors.attentionTint(),
      );
    }
    return _FeedbackStatus(
      label: 'Feedback',
      icon: Icons.chat_bubble_outline,
      color: StatusColors.info,
      tint: StatusColors.infoTint(),
    );
  }
}

class _FeedbackStatus {
  const _FeedbackStatus({
    required this.label,
    required this.icon,
    required this.color,
    required this.tint,
  });

  final String label;
  final IconData icon;
  final Color color;
  final Color tint;
}