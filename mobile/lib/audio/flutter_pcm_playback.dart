import 'package:flutter_pcm_sound/flutter_pcm_sound.dart';

import 'playback.dart';
import 'pcm.dart';

class FlutterPcmPlayback implements PcmPlayback {
  bool _initialized = false;

  Future<void> _ensureInit() async {
    if (_initialized) {
      return;
    }
    FlutterPcmSound.setLogLevel(LogLevel.error);
    await FlutterPcmSound.setup(sampleRate: pcm16_24kSampleRate, channelCount: 1);
    _initialized = true;
  }

  int _queued = 0;
  bool _playing = false;

  @override
  int get queuedChunkCount => _queued;

  @override
  bool get isPlaying => _playing;

  @override
  Future<void> enqueuePcm(List<int> pcm, {required int sampleRate}) async {
    if (sampleRate != pcm16_24kSampleRate) {
      return;
    }
    await _ensureInit();
    _queued++;
    _playing = true;
    try {
      await FlutterPcmSound.feed(PcmArrayInt16.fromList(_bytesToInt16(pcm)));
    } finally {
      _queued--;
      if (_queued == 0) {
        _playing = false;
      }
    }
  }

  @override
  Future<void> clear() async {
    _queued = 0;
    _playing = false;
    if (_initialized) {
      await FlutterPcmSound.release();
      _initialized = false;
    }
    await _ensureInit();
  }

  @override
  Future<void> dispose() async {
    if (_initialized) {
      await FlutterPcmSound.release();
      _initialized = false;
    }
  }

  List<int> _bytesToInt16(List<int> bytes) {
    final out = <int>[];
    for (var i = 0; i + 1 < bytes.length; i += 2) {
      final sample = bytes[i] | (bytes[i + 1] << 8);
      out.add(sample > 32767 ? sample - 65536 : sample);
    }
    return out;
  }
}
