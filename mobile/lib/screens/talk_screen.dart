import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:record/record.dart';

import '../app_state.dart';
import '../api/api_errors.dart';
import '../session_active.dart';
import '../talk/talk_session.dart';
import '../theme/app_theme.dart';
import '../theme/tokens.dart';
import '../widgets/reed.dart';
import 'review_screen.dart';
import 'scenarios_screen.dart';

const _minTapTarget = 48.0;

const _timedTalkPrompts = [
  (id: 'tt.opinion', text: 'Should people keep cameras off in online meetings?'),
  (id: 'tt.process', text: 'How do you get ready for work in the morning?'),
  (id: 'tt.event', text: 'Tell me about a time you were late.'),
];

class TalkScreen extends StatefulWidget {
  const TalkScreen({
    super.key,
    required this.appState,
    this.timedTalk = false,
    this.guidedTalk = false,
    this.pendingSession,
    this.embedded = false,
  });

  final AppState appState;
  final bool timedTalk;
  final bool guidedTalk;
  final Map<String, dynamic>? pendingSession;
  final bool embedded;

  @override
  State<TalkScreen> createState() => _TalkScreenState();
}

class _TalkScreenState extends State<TalkScreen> {
  TalkSession? _session;
  final _typedController = TextEditingController();
  bool _starting = false;
  String _timedPromptId = _timedTalkPrompts.first.id;
  int _timedDuration = 90;
  bool _launchTimedSetup = false;
  bool _startAsTimedTalk = false;
  bool _startAsGuidedTalk = false;
  bool _micPermissionDenied = false;
  bool _typedInputOpen = false;
  DateTime? _timedDeadline;
  Timer? _timedUiTimer;
  final _captionScroll = ScrollController();

  bool get _activeTimedTalk => widget.timedTalk || _startAsTimedTalk;
  bool get _activeGuidedTalk => widget.guidedTalk || _startAsGuidedTalk;

  @override
  void initState() {
    super.initState();
    _launchTimedSetup = widget.timedTalk;
    _startAsTimedTalk = widget.timedTalk;
    _startAsGuidedTalk = widget.guidedTalk;
  }

  @override
  void dispose() {
    _timedUiTimer?.cancel();
    _detachSession();
    _session?.dispose();
    _typedController.dispose();
    _captionScroll.dispose();
    super.dispose();
  }

  void _detachSession() {
    final talk = _session;
    if (talk != null) {
      talk.removeListener(_onSessionUpdate);
    }
  }

  void _attachSession(TalkSession talk) {
    talk.addListener(_onSessionUpdate);
  }

  void _onSessionUpdate() {
    final talk = _session;
    if (talk != null &&
        _activeTimedTalk &&
        talk.helloOk &&
        _timedDeadline == null &&
        !talk.userEnded) {
      _timedDeadline = DateTime.now().add(Duration(seconds: _timedDuration));
      _timedUiTimer ??= Timer.periodic(const Duration(seconds: 1), (_) {
        if (mounted) {
          setState(() {});
        }
      });
    }
    if (mounted) {
      setState(() {});
      WidgetsBinding.instance.addPostFrameCallback((_) {
        if (_captionScroll.hasClients) {
          _captionScroll.jumpTo(_captionScroll.position.maxScrollExtent);
        }
      });
    }
  }

  Future<void> _start({bool requestMic = false, String? replaceActive}) async {
    _timedUiTimer?.cancel();
    _timedUiTimer = null;
    _timedDeadline = null;
    setState(() {
      _starting = true;
    });
    final talk = TalkSession(
      api: widget.appState.api,
      playback: widget.appState.playback,
      capture: requestMic ? widget.appState.capture : null,
    );
    Future<void> connect({String? replace}) async {
      if (widget.pendingSession != null) {
        await talk.startAndConnect(existingSession: widget.pendingSession);
      } else if (_activeTimedTalk) {
        await talk.startAndConnect(
          mode: 'timed_talk',
          promptId: _timedPromptId,
          durationS: _timedDuration,
          replaceActive: replace,
        );
      } else if (_activeGuidedTalk) {
        await talk.startAndConnect(
          mode: 'guided_talk',
          replaceActive: replace,
        );
      } else {
        await talk.startAndConnect(replaceActive: replace);
      }
    }
    try {
      await connect(replace: replaceActive);
      _detachSession();
      _session = talk;
      _attachSession(talk);
      setState(() => _starting = false);
    } on ApiException catch (e) {
      if (isSessionActive(e) && widget.pendingSession == null && replaceActive == null) {
        setState(() => _starting = false);
        final startInstead = await showSessionActiveSheet(context);
        if (!mounted) {
          return;
        }
        if (startInstead) {
          await _start(requestMic: requestMic, replaceActive: 'abandon');
          return;
        }
        final sid = sessionIdFromExtras(e.extras ?? {});
        if (sid != null) {
          setState(() => _starting = true);
          try {
            await talk.startAndConnect(
              existingSession: {
                'id': sid,
                'ws_url': '/ws/v1/session/$sid',
              },
            );
            _detachSession();
            _session = talk;
            _attachSession(talk);
          } catch (err) {
            setState(() {
              _detachSession();
              _session = talk..socketError = err.toString();
              _attachSession(talk);
            });
          } finally {
            if (mounted) {
              setState(() => _starting = false);
            }
          }
        }
        return;
      }
      setState(() {
        _starting = false;
        _detachSession();
        _session = talk..socketError = e.message;
        _attachSession(talk);
      });
    } catch (e) {
      setState(() {
        _starting = false;
        _detachSession();
        _session = talk..socketError = e.toString();
        _attachSession(talk);
      });
    }
  }

  Future<void> _startWithMic() async {
    await HapticFeedback.mediumImpact();
    final granted = await AudioRecorder().hasPermission();
    if (!granted) {
      setState(() => _micPermissionDenied = true);
      await _start(requestMic: false);
      return;
    }
    setState(() => _micPermissionDenied = false);
    await _start(requestMic: true);
  }

  int? get _timedRemainingSeconds {
    final deadline = _timedDeadline;
    if (deadline == null) {
      return null;
    }
    final left = deadline.difference(DateTime.now()).inSeconds;
    return left < 0 ? 0 : left;
  }

  Future<void> _retryAfterError() async {
    final hadMic = _session?.capture != null;
    _detachSession();
    _session?.dispose();
    setState(() => _session = null);
    await _start(requestMic: hadMic);
  }

  void _resetToNewTalk() {
    _timedUiTimer?.cancel();
    _timedUiTimer = null;
    _timedDeadline = null;
    _detachSession();
    _session?.dispose();
    setState(() {
      _session = null;
      _startAsGuidedTalk = false;
      _startAsTimedTalk = false;
      _launchTimedSetup = false;
      _micPermissionDenied = false;
      _typedInputOpen = false;
    });
  }

  @override
  Widget build(BuildContext context) {
    return Theme(
      data: AppTheme.talkTheme,
      child: Builder(
        builder: (context) {
          final talk = _session;
          final title = _activeTimedTalk
              ? 'Timed talk'
              : _activeGuidedTalk
                  ? 'Guided talk'
                  : 'Talk';

          return Scaffold(
            backgroundColor: TalkNightColors.nightGround,
            appBar: AppBar(
              title: Text(title),
              leading: widget.embedded || !Navigator.of(context).canPop()
                  ? null
                  : BackButton(onPressed: () => Navigator.of(context).maybePop()),
            ),
            body: SafeArea(
              child: Center(
                child: ConstrainedBox(
                  constraints: const BoxConstraints(maxWidth: 480),
                  child: Padding(
                    padding: const EdgeInsets.symmetric(horizontal: AppSpacing.space16),
                    child: talk == null
                        ? _buildLaunch(context)
                        : _buildActiveSession(context, talk),
                  ),
                ),
              ),
            ),
          );
        },
      ),
    );
  }

  Widget _buildLaunch(BuildContext context) {
    final textTheme = Theme.of(context).textTheme;
    final pending = widget.pendingSession != null;

    return SingleChildScrollView(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          const SizedBox(height: AppSpacing.space8),
          _headphonesNote(context),
          const SizedBox(height: AppSpacing.space24),
          if (_starting)
            _darkLoading('Connecting to your coach…')
          else if (pending) ...[
            Text(
              'Scenario session ready',
              style: textTheme.titleMedium,
              textAlign: TextAlign.center,
            ),
            const SizedBox(height: AppSpacing.space24),
            _startActions(context),
          ] else ...[
            Text(
              'Listening room',
              style: textTheme.headlineSmall,
              textAlign: TextAlign.center,
            ),
            const SizedBox(height: AppSpacing.space8),
            Text(
              'Put on headphones. Choose how you want to practice.',
              style: textTheme.bodyMedium?.copyWith(color: TalkNightColors.nightTextMuted),
              textAlign: TextAlign.center,
            ),
            const SizedBox(height: AppSpacing.space32),
            if (!_launchTimedSetup) ...[
              Semantics(
                label: 'Start talking',
                button: true,
                child: FilledButton(
                  onPressed: () {
                    setState(() {
                      _startAsTimedTalk = false;
                      _startAsGuidedTalk = false;
                    });
                    _showStartSheet(context, guided: false, timed: false);
                  },
                  style: FilledButton.styleFrom(
                    minimumSize: const Size.fromHeight(_minTapTarget + 8),
                    textStyle: Theme.of(context).textTheme.titleMedium,
                  ),
                  child: const Text('Start talking'),
                ),
              ),
              const SizedBox(height: AppSpacing.space24),
              _quietLaunchOption(
                context,
                icon: Icons.timer_outlined,
                label: 'Timed talk',
                onTap: () {
                  setState(() {
                    _launchTimedSetup = true;
                    _startAsTimedTalk = true;
                    _startAsGuidedTalk = false;
                  });
                },
              ),
              const SizedBox(height: AppSpacing.space8),
              _quietLaunchOption(
                context,
                icon: Icons.school_outlined,
                label: 'Coach me',
                onTap: () {
                  setState(() {
                    _startAsTimedTalk = false;
                    _startAsGuidedTalk = true;
                    _launchTimedSetup = false;
                  });
                  _showStartSheet(context, guided: true, timed: false);
                },
              ),
            ] else ...[
              Text(
                'Timed talk',
                style: textTheme.titleLarge,
              ),
              const SizedBox(height: AppSpacing.space8),
              Text(
                'Pick a prompt and length. The server ends your turn when time is up.',
                style: textTheme.bodySmall,
              ),
              const SizedBox(height: AppSpacing.space16),
              ..._timedTalkPrompts.map((p) {
                final selected = _timedPromptId == p.id;
                return Padding(
                  padding: const EdgeInsets.only(bottom: AppSpacing.space8),
                  child: Material(
                    color: selected
                        ? TalkNightColors.nightSurface
                        : TalkNightColors.nightSurface.withValues(alpha: 0.6),
                    borderRadius: BorderRadius.circular(AppRadius.radiusMd),
                    child: InkWell(
                      borderRadius: BorderRadius.circular(AppRadius.radiusMd),
                      onTap: () => setState(() => _timedPromptId = p.id),
                      child: Padding(
                        padding: const EdgeInsets.all(AppSpacing.space16),
                        child: Row(
                          children: [
                            Icon(
                              selected ? Icons.radio_button_checked : Icons.radio_button_off,
                              color: selected
                                  ? TalkNightColors.voiceGlow
                                  : TalkNightColors.nightTextMuted,
                              size: 22,
                            ),
                            const SizedBox(width: AppSpacing.space12),
                            Expanded(child: Text(p.text, style: textTheme.bodyMedium)),
                          ],
                        ),
                      ),
                    ),
                  ),
                );
              }),
              const SizedBox(height: AppSpacing.space12),
              Text('Duration', style: textTheme.labelLarge),
              const SizedBox(height: AppSpacing.space8),
              Wrap(
                spacing: AppSpacing.space8,
                runSpacing: AppSpacing.space8,
                children: [60, 90, 120].map((seconds) {
                  final selected = _timedDuration == seconds;
                  return Semantics(
                    label: '$seconds seconds',
                    button: true,
                    selected: selected,
                    child: ChoiceChip(
                      label: Text('${seconds}s'),
                      selected: selected,
                      onSelected: (_) => setState(() => _timedDuration = seconds),
                      selectedColor: TalkNightColors.voiceGlow.withValues(alpha: 0.25),
                      labelStyle: TextStyle(
                        color: selected
                            ? TalkNightColors.nightText
                            : TalkNightColors.nightTextMuted,
                      ),
                      side: BorderSide(
                        color: selected
                            ? TalkNightColors.voiceGlow
                            : TalkNightColors.nightTextMuted.withValues(alpha: 0.35),
                      ),
                    ),
                  );
                }).toList(),
              ),
              const SizedBox(height: AppSpacing.space24),
              _startActions(context),
              if (!widget.timedTalk)
                TextButton(
                  onPressed: () => setState(() => _launchTimedSetup = false),
                  child: const Text('Back'),
                ),
            ],
            if (!_launchTimedSetup || pending) ...[
              const SizedBox(height: AppSpacing.space8),
              _quietLaunchOption(
                context,
                icon: Icons.map_outlined,
                label: 'Scenarios',
                onTap: () {
                  Navigator.of(context).push(
                    MaterialPageRoute<void>(
                      builder: (_) => ScenariosScreen(appState: widget.appState),
                    ),
                  );
                },
              ),
            ],
          ],
        ],
      ),
    );
  }

  void _showStartSheet(
    BuildContext context, {
    required bool timed,
    bool guided = false,
  }) {
    showModalBottomSheet<void>(
      context: context,
      backgroundColor: TalkNightColors.nightSurface,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(AppRadius.radiusLg)),
      ),
      builder: (ctx) => Padding(
        padding: const EdgeInsets.fromLTRB(
          AppSpacing.space24,
          AppSpacing.space16,
          AppSpacing.space24,
          AppSpacing.space32,
        ),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Text(
              timed
                  ? 'Start timed talk'
                  : guided
                      ? 'Start Coach me'
                      : 'Start free talk',
              style: Theme.of(ctx).textTheme.titleMedium,
            ),
            const SizedBox(height: AppSpacing.space16),
            FilledButton(
              onPressed: () {
                Navigator.pop(ctx);
                _startWithMic();
              },
              child: const Text('Start with microphone'),
            ),
            const SizedBox(height: AppSpacing.space8),
            OutlinedButton(
              onPressed: () {
                Navigator.pop(ctx);
                _start();
              },
              child: const Text('Start with text only'),
            ),
          ],
        ),
      ),
    );
  }

  Widget _quietLaunchOption(
    BuildContext context, {
    required IconData icon,
    required String label,
    required VoidCallback onTap,
  }) {
    return Semantics(
      button: true,
      label: label,
      child: TextButton.icon(
        onPressed: onTap,
        icon: Icon(icon, size: 20, color: TalkNightColors.nightTextMuted),
        label: Text(
          label,
          style: Theme.of(context).textTheme.bodyMedium?.copyWith(
                color: TalkNightColors.nightTextMuted,
              ),
        ),
      ),
    );
  }

  Widget _startActions(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        FilledButton(
          onPressed: _startWithMic,
          child: const Text('Start with microphone'),
        ),
        const SizedBox(height: AppSpacing.space8),
        OutlinedButton(
          onPressed: () => _start(),
          child: const Text('Start with text only'),
        ),
      ],
    );
  }

  Widget _buildActiveSession(BuildContext context, TalkSession talk) {
    final textOnly = talk.capture == null;

    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        if (_micPermissionDenied && talk.helloOk)
          Padding(
            padding: const EdgeInsets.only(bottom: AppSpacing.space8),
            child: _infoBanner(
              'Microphone permission denied — you can still practice using typed messages.',
            ),
          )
        else if (textOnly && talk.helloOk)
          Padding(
            padding: const EdgeInsets.only(bottom: AppSpacing.space8),
            child: _infoBanner(
              'Text-only session — tap the keyboard control to type your messages.',
            ),
          ),
        if (_activeTimedTalk && !talk.userEnded && talk.helloOk)
          Padding(
            padding: const EdgeInsets.only(bottom: AppSpacing.space8),
            child: _timedTalkBar(context),
          ),
        Expanded(
          flex: 5,
          child: Center(
            child: VoiceInstrument(
              state: talk.serverState,
              handsFree: talk.handsFree,
              showPttHint: talk.serverState == 'listening' && !talk.handsFree && !talk.pttPressed,
            ),
          ),
        ),
        Semantics(
          label: 'Captions',
          child: _captionsRail(context, talk),
        ),
        const SizedBox(height: AppSpacing.space12),
        if (talk.socketError != null)
          Padding(
            padding: const EdgeInsets.only(bottom: AppSpacing.space8),
            child: _darkError(talk.socketError!, onRetry: _retryAfterError),
          ),
        if (!talk.userEnded) ...[
          _controlsRow(context, talk),
          if (talk.capture != null && talk.helloOk)
            SwitchListTile(
              contentPadding: EdgeInsets.zero,
              title: Text(
                'Hands-free',
                style: Theme.of(context).textTheme.titleSmall,
              ),
              subtitle: Text(
                talk.handsFree ? 'Coach listens continuously' : 'Push-to-talk mode',
                style: Theme.of(context).textTheme.bodySmall,
              ),
              value: talk.handsFree,
              onChanged: (v) => talk.setHandsFree(v),
            ),
          if (!talk.handsFree && talk.helloOk && talk.capture != null) _pttControl(talk),
          if (_typedInputOpen) ...[
            Row(
              children: [
                Expanded(
                  child: TextField(
                    controller: _typedController,
                    autofocus: true,
                    decoration: const InputDecoration(
                      labelText: 'Type a message',
                      hintText: 'Send as text',
                    ),
                    textInputAction: TextInputAction.send,
                    onSubmitted: (_) => _sendTyped(talk),
                  ),
                ),
                Semantics(
                  label: 'Send message',
                  button: true,
                  child: IconButton(
                    onPressed: () => _sendTyped(talk),
                    icon: const Icon(Icons.send_rounded),
                    iconSize: 28,
                  ),
                ),
              ],
            ),
          ],
          const SizedBox(height: AppSpacing.space8),
        ],
        if (talk.userEnded) _buildEnded(context, talk),
        if (!talk.userEnded && talk.helloOk)
          Padding(
            padding: const EdgeInsets.only(top: AppSpacing.space8, bottom: AppSpacing.space8),
            child: FilledButton(
              onPressed: () {
                if (_activeTimedTalk) {
                  talk.endTurn();
                } else {
                  talk.endSession();
                }
              },
              child: Text(_activeTimedTalk ? 'End turn' : 'End'),
            ),
          ),
      ],
    );
  }

  Widget _buildEnded(BuildContext context, TalkSession talk) {
    return Padding(
      padding: const EdgeInsets.only(bottom: AppSpacing.space12),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          if (talk.reviewReady && talk.sessionId != null)
            Padding(
              padding: const EdgeInsets.only(bottom: AppSpacing.space8),
              child: FilledButton(
                onPressed: () => _openReview(talk.sessionId!),
                child: const Text('Open review'),
              ),
            )
          else if (talk.analysisJobId != null || talk.analysisProgressPct != null)
            Padding(
              padding: const EdgeInsets.only(bottom: AppSpacing.space8),
              child: _analysisProgress(talk.analysisProgressPct),
            )
          else
            Padding(
              padding: const EdgeInsets.only(bottom: AppSpacing.space8),
              child: _analysisProgress(null),
            ),
          OutlinedButton(
            onPressed: _resetToNewTalk,
            child: const Text('New talk'),
          ),
        ],
      ),
    );
  }

  void _openReview(int sid) {
    if (widget.embedded) {
      Navigator.of(context).push(
        MaterialPageRoute<void>(
          builder: (_) => ReviewScreen(
            appState: widget.appState,
            initialSessionId: sid,
          ),
        ),
      );
    } else {
      Navigator.of(context).pop(sid);
    }
  }

  void _sendTyped(TalkSession talk) {
    final text = _typedController.text.trim();
    if (text.isNotEmpty) {
      talk.sendText(text);
      _typedController.clear();
    }
  }

  Widget _captionsRail(BuildContext context, TalkSession talk) {
    final textTheme = Theme.of(context).textTheme;

    return Container(
      height: 168,
      decoration: BoxDecoration(
        color: TalkNightColors.nightSurface,
        borderRadius: BorderRadius.circular(AppRadius.radiusMd),
        border: Border.all(
          color: TalkNightColors.nightTextMuted.withValues(alpha: 0.2),
        ),
      ),
      padding: const EdgeInsets.symmetric(
        horizontal: AppSpacing.space12,
        vertical: AppSpacing.space8,
      ),
      child: talk.captions.isEmpty
          ? Center(
              child: Text(
                'Captions appear here as you and your coach speak.',
                style: textTheme.bodySmall,
                textAlign: TextAlign.center,
              ),
            )
          : ListView.builder(
              controller: _captionScroll,
              itemCount: talk.captions.length,
              itemBuilder: (context, i) {
                final line = talk.captions[i];
                if (line.role == 'correction') {
                  return Padding(
                    padding: const EdgeInsets.only(bottom: AppSpacing.space8),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          'You said',
                          style: textTheme.labelSmall?.copyWith(
                            color: TalkNightColors.nightTextMuted,
                          ),
                        ),
                        Text(line.text, style: textTheme.bodyMedium),
                        const SizedBox(height: AppSpacing.space4),
                        Text(
                          'Try this',
                          style: textTheme.labelSmall?.copyWith(
                            color: TalkNightColors.voiceGlow,
                          ),
                        ),
                        Text(
                          line.corrected ?? '',
                          style: textTheme.bodyMedium?.copyWith(
                            color: TalkNightColors.voiceGlow,
                          ),
                        ),
                        if (line.note != null && line.note!.isNotEmpty) ...[
                          const SizedBox(height: AppSpacing.space4),
                          Text(
                            line.note!,
                            style: textTheme.bodySmall?.copyWith(
                              color: TalkNightColors.nightTextMuted,
                            ),
                          ),
                        ],
                        if (line.explanation != null && line.explanation!.isNotEmpty) ...[
                          const SizedBox(height: AppSpacing.space4),
                          Text(
                            line.explanation!,
                            style: textTheme.bodySmall?.copyWith(
                              color: TalkNightColors.nightTextMuted,
                            ),
                          ),
                        ],
                      ],
                    ),
                  );
                }
                final isCoach = line.role == 'coach';
                return Padding(
                  padding: const EdgeInsets.only(bottom: AppSpacing.space8),
                  child: Row(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Icon(
                        isCoach ? Icons.record_voice_over_outlined : Icons.person_outline,
                        size: 18,
                        color: isCoach
                            ? TalkNightColors.voiceGlow
                            : TalkNightColors.nightTextMuted,
                      ),
                      const SizedBox(width: AppSpacing.space8),
                      Expanded(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text(
                              isCoach ? 'Coach' : 'You',
                              style: textTheme.labelSmall?.copyWith(
                                color: TalkNightColors.nightTextMuted,
                              ),
                            ),
                            Text(
                              line.text,
                              style: textTheme.bodyMedium?.copyWith(
                                color: TalkNightColors.nightText,
                              ),
                            ),
                          ],
                        ),
                      ),
                    ],
                  ),
                );
              },
            ),
    );
  }

  Widget _headphonesNote(BuildContext context) {
    return Container(
      padding: const EdgeInsets.all(AppSpacing.space16),
      decoration: BoxDecoration(
        color: TalkNightColors.nightSurface,
        borderRadius: BorderRadius.circular(AppRadius.radiusMd),
        border: Border.all(color: TalkNightColors.voiceGlow.withValues(alpha: 0.35)),
      ),
      child: Row(
        children: [
          const Icon(Icons.headphones, color: TalkNightColors.voiceGlow),
          const SizedBox(width: AppSpacing.space12),
          Expanded(
            child: Text(
              'Use headphones so the coach voice is not picked up by the microphone.',
              style: Theme.of(context).textTheme.bodySmall,
            ),
          ),
        ],
      ),
    );
  }

  Widget _infoBanner(String message) {
    return Container(
      width: double.infinity,
      padding: const EdgeInsets.all(AppSpacing.space12),
      decoration: BoxDecoration(
        color: StatusColors.infoTint(0.18),
        borderRadius: BorderRadius.circular(AppRadius.radiusSm),
        border: Border.all(color: StatusColors.info.withValues(alpha: 0.4)),
      ),
      child: Row(
        children: [
          const Icon(Icons.info_outline, color: StatusColors.info, size: 20),
          const SizedBox(width: AppSpacing.space8),
          Expanded(
            child: Text(
              message,
              style: Theme.of(context).textTheme.bodySmall?.copyWith(
                    color: TalkNightColors.nightText,
                  ),
            ),
          ),
        ],
      ),
    );
  }

  Widget _darkLoading(String message) {
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: AppSpacing.space32),
      child: Column(
        children: [
          Text(message, style: Theme.of(context).textTheme.titleSmall),
          const SizedBox(height: AppSpacing.space16),
          const LinearProgressIndicator(
            minHeight: 3,
            backgroundColor: TalkNightColors.nightSurface,
            color: TalkNightColors.voiceGlow,
          ),
        ],
      ),
    );
  }

  Widget _darkError(String message, {VoidCallback? onRetry}) {
    return Container(
      padding: const EdgeInsets.all(AppSpacing.space16),
      decoration: BoxDecoration(
        color: StatusColors.errorTint(0.15),
        borderRadius: BorderRadius.circular(AppRadius.radiusMd),
        border: Border.all(color: StatusColors.error.withValues(alpha: 0.5)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Row(
            children: [
              const Icon(Icons.error_outline, color: StatusColors.error),
              const SizedBox(width: AppSpacing.space8),
              Text(
                'Something went wrong',
                style: Theme.of(context).textTheme.titleSmall?.copyWith(
                      color: TalkNightColors.nightText,
                    ),
              ),
            ],
          ),
          const SizedBox(height: AppSpacing.space8),
          Text(message, style: Theme.of(context).textTheme.bodySmall),
          if (onRetry != null) ...[
            const SizedBox(height: AppSpacing.space12),
            FilledButton(onPressed: onRetry, child: const Text('Retry')),
          ],
        ],
      ),
    );
  }

  Widget _analysisProgress(int? pct) {
    final value = pct != null ? pct.clamp(0, 100) / 100.0 : null;
    return Container(
      padding: const EdgeInsets.all(AppSpacing.space16),
      decoration: BoxDecoration(
        color: TalkNightColors.nightSurface,
        borderRadius: BorderRadius.circular(AppRadius.radiusMd),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Text(
            'Analysing…',
            style: Theme.of(context).textTheme.titleSmall,
          ),
          const SizedBox(height: AppSpacing.space8),
          Text(
            'This takes a few minutes. Stay here — we will show Open review when it is ready.',
            style: Theme.of(context).textTheme.bodySmall,
          ),
          const SizedBox(height: AppSpacing.space16),
          if (value != null)
            LinearProgressIndicator(
              value: value,
              minHeight: 6,
              borderRadius: BorderRadius.circular(AppRadius.radiusPill),
              backgroundColor: TalkNightColors.nightGround,
              color: TalkNightColors.voiceGlow,
            )
          else
            const LinearProgressIndicator(
              minHeight: 6,
              backgroundColor: TalkNightColors.nightGround,
              color: TalkNightColors.voiceGlow,
            ),
          if (pct != null) ...[
            const SizedBox(height: AppSpacing.space8),
            Text(
              '$pct%',
              style: Theme.of(context).textTheme.labelSmall,
              textAlign: TextAlign.end,
            ),
          ],
        ],
      ),
    );
  }

  Widget _pttControl(TalkSession talk) {
    return Listener(
      onPointerDown: (_) {
        HapticFeedback.mediumImpact();
        talk.setPtt(true);
      },
      onPointerUp: (_) {
        HapticFeedback.mediumImpact();
        talk.setPtt(false);
      },
      onPointerCancel: (_) => talk.setPtt(false),
      child: Semantics(
        label: 'Hold to talk',
        button: true,
        child: SizedBox(
          height: _minTapTarget,
          width: double.infinity,
          child: OutlinedButton(
            onPressed: () {},
            child: const Text('Hold to talk'),
          ),
        ),
      ),
    );
  }

  Widget _controlsRow(BuildContext context, TalkSession talk) {
    final canInteract = talk.helloOk && !talk.userEnded;
    final showMic = canInteract && talk.capture != null;
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: AppSpacing.space8),
      child: Row(
        mainAxisAlignment: MainAxisAlignment.center,
        children: [
          if (showMic) ...[
            _micButton(talk),
            const SizedBox(width: AppSpacing.space24),
          ],
          Semantics(
            label: 'Type a message',
            button: true,
            child: IconButton(
              tooltip: 'Keyboard',
              onPressed: canInteract
                  ? () => setState(() => _typedInputOpen = !_typedInputOpen)
                  : null,
              icon: Icon(
                _typedInputOpen ? Icons.keyboard_hide : Icons.keyboard_outlined,
                size: 26,
              ),
            ),
          ),
        ],
      ),
    );
  }

  Widget _timedTalkBar(BuildContext context) {
    final remaining = _timedRemainingSeconds;
    final label = remaining != null ? '${remaining}s left' : '${_timedDuration}s';
    return Row(
      children: [
        const Icon(Icons.timer_outlined, color: TalkNightColors.voiceGlow, size: 20),
        const SizedBox(width: AppSpacing.space8),
        Expanded(
          child: Text(
            'Timed talk · $label',
            style: Theme.of(context).textTheme.labelLarge,
          ),
        ),
      ],
    );
  }

  Widget _micButton(TalkSession talk) {
    final recording = !talk.handsFree && talk.pttPressed;
    final handsFreeLive = talk.handsFree && talk.serverState == 'listening';
    final label = talk.handsFree
        ? (handsFreeLive ? 'Hands-free listening' : 'Hands-free mode, tap for push to talk')
        : (recording ? 'Recording, release to stop' : 'Microphone, hold to talk');

    return Semantics(
      label: label,
      button: true,
      child: Listener(
        onPointerDown: talk.handsFree || !talk.helloOk
            ? null
            : (_) {
                HapticFeedback.mediumImpact();
                talk.setPtt(true);
              },
        onPointerUp: talk.handsFree || !talk.helloOk
            ? null
            : (_) {
                HapticFeedback.mediumImpact();
                talk.setPtt(false);
              },
        onPointerCancel: talk.handsFree ? null : (_) => talk.setPtt(false),
        child: Material(
          color: recording || handsFreeLive
              ? TalkNightColors.voiceGlow.withValues(alpha: 0.35)
              : TalkNightColors.nightSurface,
          shape: CircleBorder(
            side: BorderSide(
              color: recording || handsFreeLive
                  ? TalkNightColors.voiceGlow
                  : TalkNightColors.nightTextMuted.withValues(alpha: 0.5),
              width: 2,
            ),
          ),
          child: InkWell(
            customBorder: const CircleBorder(),
            onTap: !talk.helloOk
                ? null
                : () {
                    HapticFeedback.mediumImpact();
                    if (talk.handsFree) {
                      talk.setHandsFree(false);
                    } else {
                      talk.setPtt(!talk.pttPressed);
                    }
                  },
            child: const SizedBox(
              width: 72,
              height: 72,
              child: Icon(Icons.mic_rounded, size: 32),
            ),
          ),
        ),
      ),
    );
  }
}