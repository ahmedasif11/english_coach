import 'package:flutter/material.dart';

import '../app_state.dart';
import '../talk/talk_session.dart';

class TalkScreen extends StatefulWidget {
  const TalkScreen({super.key, required this.appState});

  final AppState appState;

  @override
  State<TalkScreen> createState() => _TalkScreenState();
}

class _TalkScreenState extends State<TalkScreen> {
  TalkSession? _session;
  final _typedController = TextEditingController();
  bool _starting = false;
  bool _micRequested = false;

  @override
  void dispose() {
    _session?.dispose();
    _typedController.dispose();
    super.dispose();
  }

  Future<void> _start({bool requestMic = false}) async {
    setState(() => _starting = true);
    final talk = TalkSession(
      api: widget.appState.api,
      playback: widget.appState.playback,
      capture: requestMic ? widget.appState.capture : null,
    );
  try {
      await talk.startAndConnect();
      setState(() {
        _session = talk;
        _micRequested = requestMic;
        _starting = false;
      });
    } catch (e) {
      setState(() {
        _starting = false;
        _session = talk..socketError = e.toString();
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    final talk = _session;
    return Scaffold(
      appBar: AppBar(title: const Text('Conversation')),
      body: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            const Text(
              'Use headphones so the coach voice is not picked up by the microphone.',
            ),
            const SizedBox(height: 12),
            if (talk == null) ...[
              FilledButton(
                onPressed: _starting ? null : () => _start(),
                child: Text(_starting ? 'Starting…' : 'Start (text)'),
              ),
              const SizedBox(height: 8),
              OutlinedButton(
                onPressed: _starting ? null : () => _start(requestMic: true),
                child: const Text('Start with microphone'),
              ),
            ] else ...[
              if (talk.socketError != null)
                Text(talk.socketError!, style: TextStyle(color: Theme.of(context).colorScheme.error)),
              Expanded(
                child: ListView.builder(
                  itemCount: talk.captions.length,
                  itemBuilder: (context, i) {
                    final line = talk.captions[i];
                    return Text('${line.role} (${line.turn}): ${line.text}');
                  },
                ),
              ),
              Row(
                children: [
                  Expanded(
                    child: TextField(
                      controller: _typedController,
                      decoration: const InputDecoration(labelText: 'Typed message'),
                    ),
                  ),
                  IconButton(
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
                title: Text('Hands-free (${talk.handsFree ? 'on' : 'off'})'),
                value: talk.handsFree,
                onChanged: talk.helloOk
                    ? (v) => setState(() => talk.setHandsFree(v))
                    : null,
              ),
              if (!talk.handsFree && talk.helloOk)
                Listener(
                  onPointerDown: (_) => setState(() => talk.setPtt(true)),
                  onPointerUp: (_) => setState(() => talk.setPtt(false)),
                  child: ElevatedButton(
                    onPressed: () {},
                    child: const Text('Hold to talk'),
                  ),
                ),
              if (talk.analysisProgressPct != null)
                Text('Analysis: ${talk.analysisProgressPct}%'),
              Row(
                children: [
                  if (talk.helloOk)
                    FilledButton(
                      onPressed: () {
                        setState(() => talk.endSession());
                      },
                      child: const Text('End'),
                    ),
                  if (talk.reviewReady && talk.sessionId != null)
                    TextButton(
                      onPressed: () => Navigator.of(context).pop(talk.sessionId),
                      child: const Text('Open review'),
                    ),
                ],
              ),
            ],
            if (_micRequested) const SizedBox.shrink(),
          ],
        ),
      ),
    );
  }
}