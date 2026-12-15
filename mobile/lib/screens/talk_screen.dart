import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import '../app_state.dart';
import '../talk/talk_session.dart';
import '../theme/tokens.dart';
import '../widgets/reed.dart';
import '../widgets/state_view.dart';
import '../widgets/status_chip.dart';
import 'review_screen.dart';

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
    this.pendingSession,
    this.embedded = false,
  });

  final AppState appState;
  final bool timedTalk;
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

  @override
  void dispose() {
    _detachSession();
    _session?.dispose();
    _typedController.dispose();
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
    if (mounted) {
      setState(() {});
    }
  }

  Future<void> _start({bool requestMic = false}) async {
    setState(() {
      _starting = true;
    });
    final talk = TalkSession(
      api: widget.appState.api,
      playback: widget.appState.playback,
      capture: requestMic ? widget.appState.capture : null,
    );
    try {
      if (widget.pendingSession != null) {
        await talk.startAndConnect(existingSession: widget.pendingSession);
      } else if (widget.timedTalk) {
        await talk.startAndConnect(
          mode: 'timed_talk',
          promptId: _timedPromptId,
          durationS: _timedDuration,
        );
      } else {
        await talk.startAndConnect();
      }
      _detachSession();
      _session = talk;
      _attachSession(talk);
      setState(() => _starting = false);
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
    await _start(requestMic: true);
  }

  @override
  Widget build(BuildContext context) {
    final talk = _session;
    final title = widget.timedTalk ? 'Timed talk' : 'Talk';

    return Scaffold(
      appBar: AppBar(
        title: Text(title),
        leading: widget.embedded || !Navigator.of(context).canPop()
            ? null
            : BackButton(onPressed: () => Navigator.of(context).maybePop()),
      ),
      body: StudioContent(
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            ConsolePanel(
              accentColor: StudioTokens.amberDim,
              padding: const EdgeInsets.all(StudioTokens.spaceUnit * 1.5),
              child: Text(
                'Use headphones so the coach voice is not picked up by the microphone.',
                style: StudioTokens.prose(context, fontSize: 14),
              ),
            ),
            const SizedBox(height: StudioTokens.spaceUnit * 2),
            if (talk == null) ...[
              if (widget.timedTalk) ...[
                const SectionLabel('Timed talk'),
                Text(
                  'Choose a prompt. The server ends your turn at 60, 90, or 120 seconds (default 90).',
                  style: StudioTokens.prose(context, fontSize: 14),
                ),
                const SizedBox(height: StudioTokens.spaceUnit),
                DropdownButtonFormField<String>(
                  value: _timedPromptId,
                  decoration: const InputDecoration(labelText: 'Prompt'),
                  items: _timedTalkPrompts
                      .map((p) => DropdownMenuItem(value: p.id, child: Text(p.text)))
                      .toList(),
                  onChanged: (v) {
                    if (v != null) {
                      setState(() => _timedPromptId = v);
                    }
                  },
                ),
                DropdownButtonFormField<int>(
                  value: _timedDuration,
                  decoration: const InputDecoration(labelText: 'Length (seconds)'),
                  items: const [
                    DropdownMenuItem(value: 60, child: Text('60')),
                    DropdownMenuItem(value: 90, child: Text('90')),
                    DropdownMenuItem(value: 120, child: Text('120')),
                  ],
                  onChanged: (v) {
                    if (v != null) {
                      setState(() => _timedDuration = v);
                    }
                  },
                ),
                StatusChip(
                  label: '${_timedDuration}s',
                  confirmed: true,
                  accentColor: StudioTokens.amber,
                ),
                const SizedBox(height: StudioTokens.spaceUnit * 2),
              ],
              if (_starting)
                const StateView.loading(message: 'STARTING')
              else ...[
                FilledButton(
                  onPressed: () => _start(),
                  child: const Text('Start (text)'),
                ),
                const SizedBox(height: StudioTokens.spaceUnit),
                FilledButton(
                  onPressed: _startWithMic,
                  child: const Text('Start with microphone'),
                ),
              ],
            ] else ...[
              Reed(
                serverState: talk.serverState,
                showSilenceCue: talk.serverState == 'listening' && !talk.handsFree && !talk.pttPressed,
              ),
              const SizedBox(height: StudioTokens.spaceUnit * 2),
if (talk.socketError != null)
                Padding(
                  padding: const EdgeInsets.only(bottom: StudioTokens.spaceUnit),
                  child: StateView.error(errorMessage: talk.socketError),
                ),
              Expanded(child: _captionList(talk)),
              const SizedBox(height: StudioTokens.spaceUnit),
              Row(
                children: [
                  Expanded(
                    child: TextField(
                      controller: _typedController,
                      decoration: const InputDecoration(labelText: 'Typed message'),
                    ),
                  ),
                  IconButton(
                    tooltip: 'Send text',
                    onPressed: () {
                      final text = _typedController.text.trim();
                      if (text.isNotEmpty) {
                        talk.sendText(text);
                        _typedController.clear();
                      }
                    },
                    icon: const Icon(Icons.send),
                  ),
                ],
              ),
              SwitchListTile(
                title: Text(
                  'HANDS-FREE ${talk.handsFree ? 'ON' : 'OFF'}',
                  style: StudioTokens.mono(context),
                ),
                value: talk.handsFree,
                onChanged: talk.helloOk ? (v) => talk.setHandsFree(v) : null,
              ),
              if (!talk.handsFree && talk.helloOk) _pttControl(talk),
              if (talk.helloOk && talk.capture != null) _micButton(talk),
              if (talk.userEnded && talk.analysisProgressPct != null)
                StateView.jobRunning(progressPercent: talk.analysisProgressPct),
              if (talk.userEnded && talk.analysisJobId != null && talk.analysisProgressPct == null)
                const StateView.jobRunning(),
              Row(
                children: [
                  if (talk.helloOk)
                    FilledButton(
                      onPressed: () {
                        if (widget.timedTalk) {
                          talk.endTurn();
                        } else {
                          talk.endSession();
                        }
                      },
                      child: Text(widget.timedTalk ? 'End turn' : 'End'),
                    ),
                  if (talk.reviewReady && talk.sessionId != null) ...[
                    const SizedBox(width: StudioTokens.spaceUnit),
                    OutlinedButton(
                      onPressed: () {
                        final sid = talk.sessionId!;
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
                      },
                      child: const Text('Open review'),
                    ),
                  ],
                ],
              ),
            ],
          ],
        ),
      ),
    );
  }

  Widget _captionList(TalkSession talk) {
    return ListView.builder(
      itemCount: talk.captions.length,
      itemBuilder: (context, i) {
        final line = talk.captions[i];
        final isCoach = line.role == 'coach';
        return Padding(
          padding: const EdgeInsets.only(bottom: StudioTokens.spaceUnit),
          child: ConsolePanel(
            accentColor: isCoach ? StudioTokens.amberDim : StudioTokens.hairline,
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  '${line.role} TURN ${line.turn}'.toUpperCase(),
                  style: StudioTokens.mono(context, color: StudioTokens.muted, fontSize: 10),
                ),
                const SizedBox(height: 4),
                Text(
                  line.text,
                  style: isCoach
                      ? StudioTokens.prose(context)
                      : StudioTokens.mono(context).copyWith(letterSpacing: 0.2),
                ),
              ],
            ),
          ),
        );
      },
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
      child: SizedBox(
        height: StudioTokens.minTapTarget,
        child: OutlinedButton(
          onPressed: () {},
          child: const Text('Hold to talk'),
        ),
      ),
    );
  }

  Widget _micButton(TalkSession talk) {
    final recording = !talk.handsFree && talk.pttPressed;
    return Center(
      child: Semantics(
        label: recording ? 'Recording' : 'Microphone',
        button: true,
        child: Material(
          color: recording ? StudioTokens.amber : StudioTokens.elevated,
          shape: const CircleBorder(side: BorderSide(color: StudioTokens.amber, width: 2)),
          child: InkWell(
            customBorder: const CircleBorder(),
            onTap: talk.handsFree
                ? null
                : () {
                    HapticFeedback.mediumImpact();
                    talk.setPtt(!talk.pttPressed);
                  },
            child: const SizedBox(
              width: 72,
              height: 72,
              child: Icon(Icons.mic, size: 32),
            ),
          ),
        ),
      ),
    );
  }
}