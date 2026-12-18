import 'dart:js_interop';

import 'package:web/web.dart' as web;

import 'pcm.dart';
import 'playback.dart';

/// Speakers on Flutter web. `flutter_pcm_sound` has no web plugin.
class WebPcmPlayback implements PcmPlayback {
  web.AudioContext? _ctx;
  final List<web.AudioBufferSourceNode> _sources = [];
  int _queued = 0;
  bool _playing = false;
  double _nextTime = 0;

  @override
  int get queuedChunkCount => _queued;

  @override
  bool get isPlaying => _playing;

  Future<web.AudioContext> _context() async {
    final existing = _ctx;
    if (existing == null || existing.state == 'closed') {
      _ctx = web.AudioContext();
    }
    final ctx = _ctx!;
    if (ctx.state == 'suspended') {
      await ctx.resume().toDart;
    }
    return ctx;
  }

  @override
  Future<void> enqueuePcm(List<int> pcm, {required int sampleRate}) async {
    if (sampleRate != pcm16_24kSampleRate || pcm.length < 2) {
      return;
    }
    final ctx = await _context();
    final samples = pcm16LeToFloat32(pcm);
    final buffer = ctx.createBuffer(1, samples.length, sampleRate);
    buffer.copyToChannel(samples.toJS, 0);

    final source = ctx.createBufferSource();
    source.buffer = buffer;
    source.connect(ctx.destination);
    final startAt = _nextTime > ctx.currentTime ? _nextTime : ctx.currentTime;
    _queued++;
    _playing = true;
    source.onended = (web.Event _) {
      if (_queued > 0) {
        _queued--;
      }
      if (_queued == 0) {
        _playing = false;
      }
      _sources.remove(source);
    }.toJS;
    _sources.add(source);
    source.start(startAt);
    _nextTime = startAt + buffer.duration;
  }

  @override
  Future<void> clear() async {
    for (final source in List<web.AudioBufferSourceNode>.from(_sources)) {
      try {
        source.stop();
      } catch (_) {}
    }
    _sources.clear();
    _queued = 0;
    _playing = false;
    _nextTime = 0;
    await _context();
  }

  @override
  Future<void> dispose() async {
    await clear();
    final ctx = _ctx;
    _ctx = null;
    if (ctx != null && ctx.state != 'closed') {
      await ctx.close().toDart;
    }
  }
}
