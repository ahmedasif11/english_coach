import 'dart:math' as math;

import 'package:flutter/material.dart';

import '../theme/tokens.dart';

/// The Reed — voice-state instrument driven by TalkSession serverState.
class Reed extends StatefulWidget {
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
  State<Reed> createState() => _ReedState();
}

class _ReedState extends State<Reed> with SingleTickerProviderStateMixin {
  late AnimationController _sweep;

  @override
  void initState() {
    super.initState();
    _sweep = AnimationController(
      vsync: this,
      duration: const Duration(milliseconds: 1200),
    );
    _syncAnimation();
  }

  @override
  void didUpdateWidget(Reed oldWidget) {
    super.didUpdateWidget(oldWidget);
    _syncAnimation();
  }

  void _syncAnimation() {
    final phase = _phaseFor(widget.serverState);
    if (phase == _ReedPhase.thinking) {
      if (!_sweep.isAnimating) {
        _sweep.repeat();
      }
    } else {
      _sweep.stop();
      _sweep.reset();
    }
  }

  @override
  void dispose() {
    _sweep.dispose();
    super.dispose();
  }

  static _ReedPhase _phaseFor(String state) {
    switch (state) {
      case 'listening':
        return _ReedPhase.listening;
      case 'transcribing':
      case 'thinking':
        return _ReedPhase.thinking;
      case 'speaking':
        return _ReedPhase.speaking;
      default:
        return _ReedPhase.idle;
    }
  }

  static String _labelFor(String state) {
    switch (state) {
      case 'listening':
        return 'LISTENING';
      case 'transcribing':
        return 'TRANSCRIBING';
      case 'thinking':
        return 'THINKING';
      case 'speaking':
        return 'SPEAKING';
      default:
        return 'READY';
    }
  }

  @override
  Widget build(BuildContext context) {
    final phase = _phaseFor(widget.serverState);
    final label = _labelFor(widget.serverState);
    final mono = StudioTokens.mono(context);

    return Semantics(
      label: 'Voice state $label',
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Row(
            children: [
              Icon(_iconFor(phase), size: 14, color: StudioTokens.muted),
              const SizedBox(width: 6),
              Text(label, style: mono),
              if (widget.showSilenceCue && phase == _ReedPhase.listening) ...[
                const Spacer(),
                Text(
                  'SILENCE',
                  style: mono.copyWith(color: StudioTokens.muted.withValues(alpha: 0.6)),
                ),
              ],
            ],
          ),
          const SizedBox(height: StudioTokens.spaceUnit),
          SizedBox(
            height: 64,
            width: double.infinity,
            child: AnimatedSwitcher(
              duration: StudioTokens.reedMotion,
              child: CustomPaint(
                key: ValueKey(phase),
                painter: _ReedPainter(
                  phase: phase,
                  amplitude: widget.amplitude,
                  sweep: _sweep,
                ),
              ),
            ),
          ),
        ],
      ),
    );
  }

  IconData _iconFor(_ReedPhase phase) {
    switch (phase) {
      case _ReedPhase.idle:
        return Icons.remove;
      case _ReedPhase.listening:
        return Icons.graphic_eq;
      case _ReedPhase.thinking:
        return Icons.arrow_forward;
      case _ReedPhase.speaking:
        return Icons.view_week_outlined;
    }
  }
}

enum _ReedPhase { idle, listening, thinking, speaking }

class _ReedPainter extends CustomPainter {
  _ReedPainter({
    required this.phase,
    required this.amplitude,
    required this.sweep,
  }) : super(repaint: sweep);

  final _ReedPhase phase;
  final double amplitude;
  final Animation<double> sweep;

  @override
  void paint(Canvas canvas, Size size) {
    final baselineY = size.height * 0.72;
    final hairline = Paint()
      ..color = StudioTokens.hairline
      ..strokeWidth = 1;

    canvas.drawLine(Offset(0, baselineY), Offset(size.width, baselineY), hairline);

    switch (phase) {
      case _ReedPhase.idle:
        break;
      case _ReedPhase.listening:
        _paintBars(canvas, size, baselineY, amplitude);
      case _ReedPhase.thinking:
        _paintSweep(canvas, size, baselineY, sweep.value);
      case _ReedPhase.speaking:
        _paintSegments(canvas, size, baselineY);
    }
  }

  void _paintBars(Canvas canvas, Size size, double baselineY, double level) {
    const count = 24;
    final gap = size.width / count;
    final paint = Paint()..color = StudioTokens.amber.withValues(alpha: 0.85);
    for (var i = 0; i < count; i++) {
      final x = i * gap + gap * 0.25;
      final w = gap * 0.45;
      final maxBar = math.max(4.0, size.height * 0.55);
      final h = (8 + (math.sin(i * 0.7) + 1) * 12 * level).clamp(4.0, maxBar);
      canvas.drawRect(Rect.fromLTWH(x, baselineY - h, w, h), paint);
    }
  }

  void _paintSweep(Canvas canvas, Size size, double baselineY, double t) {
    final segW = size.width * 0.22;
    final x = (size.width + segW) * t - segW;
    final paint = Paint()..color = StudioTokens.muted;
    canvas.drawRRect(
      RRect.fromRectAndRadius(
        Rect.fromLTWH(x, baselineY - 18, segW, 18),
        const Radius.circular(StudioTokens.controlRadius),
      ),
      paint,
    );
  }

  void _paintSegments(Canvas canvas, Size size, double baselineY) {
    final paint = Paint()..color = StudioTokens.amber;
    const count = 8;
    final gap = size.width / count;
    for (var i = 0; i < count; i++) {
      final x = i * gap + gap * 0.2;
      final w = gap * 0.55;
      canvas.drawRect(Rect.fromLTWH(x, baselineY - 20, w, 20), paint);
    }
  }

  @override
  bool shouldRepaint(covariant _ReedPainter oldDelegate) {
    return oldDelegate.phase != phase ||
        oldDelegate.amplitude != amplitude;
  }
}