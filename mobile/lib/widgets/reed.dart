import 'dart:math' as math;

import 'package:flutter/material.dart';

import '../theme/tokens.dart';

/// Breathing orb / ripple voice instrument driven by Talk server state.
class VoiceInstrument extends StatefulWidget {
  const VoiceInstrument({
    super.key,
    required this.state,
    this.level = 0.35,
    this.handsFree = true,
    this.showPttHint = false,
  });

  final String state;
  final double level;
  final bool handsFree;
  final bool showPttHint;

  @override
  State<VoiceInstrument> createState() => _VoiceInstrumentState();
}

/// Legacy API for other screens that pass [serverState].
class Reed extends StatelessWidget {
  const Reed({
    super.key,
    required this.serverState,
    this.amplitude = 0.35,
    this.showSilenceCue = false,
  });

  final String serverState;
  final double amplitude;
  final bool showSilenceCue;

  @override
  Widget build(BuildContext context) {
    return VoiceInstrument(
      state: serverState,
      level: amplitude,
      showPttHint: showSilenceCue,
    );
  }
}

class _VoiceInstrumentState extends State<VoiceInstrument>
    with TickerProviderStateMixin {
  late AnimationController _pulse;
  late AnimationController _ripple;
  late AnimationController _speakWave;

  @override
  void initState() {
    super.initState();
    _pulse = AnimationController(
      vsync: this,
      duration: const Duration(milliseconds: 2200),
    );
    _ripple = AnimationController(
      vsync: this,
      duration: const Duration(milliseconds: 2800),
    );
    _speakWave = AnimationController(
      vsync: this,
      duration: const Duration(milliseconds: 1400),
    );
    _syncMotion();
  }

  @override
  void didUpdateWidget(VoiceInstrument oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.state != widget.state) {
      _pulse.duration = const Duration(milliseconds: 2200);
      _syncMotion();
    }
  }

  void _syncMotion() {
    final phase = _phaseFor(widget.state);
    _pulse.stop();
    _ripple.stop();
    _speakWave.stop();

    switch (phase) {
      case _InstrumentPhase.idle:
        _pulse.value = 0.15;
      case _InstrumentPhase.listening:
        _ripple.repeat();
        _pulse.repeat(reverse: true);
      case _InstrumentPhase.transcribing:
        _pulse.repeat(reverse: true);
      case _InstrumentPhase.thinking:
        _pulse.duration = const Duration(milliseconds: 3200);
        _pulse.repeat(reverse: true);
      case _InstrumentPhase.speaking:
        _pulse.duration = const Duration(milliseconds: 2200);
        _speakWave.repeat();
        _pulse.repeat(reverse: true);
    }
  }

  @override
  void dispose() {
    _pulse.dispose();
    _ripple.dispose();
    _speakWave.dispose();
    super.dispose();
  }

  static _InstrumentPhase _phaseFor(String state) {
    switch (state) {
      case 'listening':
        return _InstrumentPhase.listening;
      case 'transcribing':
        return _InstrumentPhase.transcribing;
      case 'thinking':
        return _InstrumentPhase.thinking;
      case 'speaking':
        return _InstrumentPhase.speaking;
      default:
        return _InstrumentPhase.idle;
    }
  }

  static String _semanticsLabel(String state) {
    switch (state) {
      case 'listening':
        return 'Listening';
      case 'transcribing':
        return 'Transcribing';
      case 'thinking':
        return 'Thinking';
      case 'speaking':
        return 'Coach speaking';
      default:
        return 'Ready';
    }
  }

  String? _hintText() {
    if (widget.state != 'idle') {
      return null;
    }
    if (widget.showPttHint || !widget.handsFree) {
      return 'Hold to talk';
    }
    return widget.handsFree ? 'Tap to start' : 'Hold to talk';
  }

  @override
  Widget build(BuildContext context) {
    final phase = _phaseFor(widget.state);
    final hint = _hintText();
    final muted = TalkNightColors.nightTextMuted;
    final textTheme = Theme.of(context).textTheme;

    return Semantics(
      label: 'Voice state ${_semanticsLabel(widget.state)}',
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          SizedBox(
            height: 220,
            width: double.infinity,
            child: AnimatedBuilder(
              animation: Listenable.merge([_pulse, _ripple, _speakWave]),
              builder: (context, _) {
                return CustomPaint(
                  painter: _OrbPainter(
                    phase: phase,
                    level: widget.level.clamp(0.0, 1.0),
                    pulse: _pulse.value,
                    ripple: _ripple.value,
                    speak: _speakWave.value,
                  ),
                );
              },
            ),
          ),
          const SizedBox(height: AppSpacing.space8),
          Text(
            _semanticsLabel(widget.state).toUpperCase(),
            style: textTheme.labelSmall?.copyWith(
              letterSpacing: 1.2,
              color: muted,
              fontWeight: AppTypography.labelWeight,
            ),
          ),
          if (hint != null) ...[
            const SizedBox(height: AppSpacing.space4),
            Text(
              hint,
              style: textTheme.bodySmall?.copyWith(color: muted),
            ),
          ],
        ],
      ),
    );
  }
}

enum _InstrumentPhase { idle, listening, transcribing, thinking, speaking }

class _OrbPainter extends CustomPainter {
  _OrbPainter({
    required this.phase,
    required this.level,
    required this.pulse,
    required this.ripple,
    required this.speak,
  });

  final _InstrumentPhase phase;
  final double level;
  final double pulse;
  final double ripple;
  final double speak;

  @override
  void paint(Canvas canvas, Size size) {
    final center = Offset(size.width / 2, size.height * 0.46);
    final baseR = math.min(size.width, size.height) * 0.14;

    canvas.drawRect(
      Rect.fromLTWH(0, 0, size.width, size.height),
      Paint()..color = TalkNightColors.nightGround,
    );

    switch (phase) {
      case _InstrumentPhase.idle:
        _drawCore(canvas, center, baseR, 0.35, 0.12);
        _drawRing(canvas, center, baseR * 1.55, TalkNightColors.nightTextMuted.withValues(alpha: 0.22), 1.5);
      case _InstrumentPhase.listening:
        final amp = 0.45 + level * 0.55;
        for (var i = 0; i < 3; i++) {
          final t = (ripple + i * 0.28) % 1.0;
          final expand = baseR * (1.2 + t * 1.8);
          final alpha = (1.0 - t) * 0.35 * amp;
          _drawRing(canvas, center, expand, TalkNightColors.voiceGlow.withValues(alpha: alpha), 2);
        }
        _drawCore(canvas, center, baseR * (1 + pulse * 0.08 * amp), 0.85, 0.35);
      case _InstrumentPhase.transcribing:
        final breathe = 0.92 + pulse * 0.1;
        _drawRing(
          canvas,
          center,
          baseR * 1.35 * breathe,
          TalkNightColors.voiceGlow.withValues(alpha: 0.28),
          2,
        );
        _drawCore(canvas, center, baseR * breathe, 0.65, 0.22);
      case _InstrumentPhase.thinking:
        _drawCore(canvas, center, baseR * (0.94 + pulse * 0.06), 0.4, 0.1);
      case _InstrumentPhase.speaking:
        final wobble = math.sin(speak * math.pi * 2) * 0.06 + 1.0;
        _drawCore(canvas, center, baseR * wobble, 1.0, 0.42);
        for (var i = 0; i < 2; i++) {
          final t = (speak + i * 0.45) % 1.0;
          final r = baseR * (1.25 + t * 0.5);
          _drawRing(
            canvas,
            center,
            r,
            const Color(0xFFE8A86A).withValues(alpha: (1 - t) * 0.25),
            1.5,
          );
        }
    }
  }

  void _drawCore(Canvas canvas, Offset center, double r, double glowAlpha, double coreAlpha) {
    final glow = Paint()
      ..color = TalkNightColors.voiceGlow.withValues(alpha: glowAlpha * 0.35)
      ..maskFilter = const MaskFilter.blur(BlurStyle.normal, 24);
    canvas.drawCircle(center, r * 1.6, glow);

    final fill = Paint()
      ..shader = RadialGradient(
        colors: [
          TalkNightColors.voiceGlow.withValues(alpha: coreAlpha),
          TalkNightColors.voiceGlow.withValues(alpha: coreAlpha * 0.35),
          TalkNightColors.nightSurface,
        ],
        stops: const [0.0, 0.55, 1.0],
      ).createShader(Rect.fromCircle(center: center, radius: r));
    canvas.drawCircle(center, r, fill);
  }

  void _drawRing(Canvas canvas, Offset center, double r, Color color, double width) {
    final paint = Paint()
      ..color = color
      ..style = PaintingStyle.stroke
      ..strokeWidth = width;
    canvas.drawCircle(center, r, paint);
  }

  @override
  bool shouldRepaint(covariant _OrbPainter oldDelegate) {
    return oldDelegate.phase != phase ||
        oldDelegate.level != level ||
        oldDelegate.pulse != pulse ||
        oldDelegate.ripple != ripple ||
        oldDelegate.speak != speak;
  }
}