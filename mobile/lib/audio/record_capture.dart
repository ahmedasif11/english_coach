import 'dart:async';

import 'package:record/record.dart';

import 'capture.dart';
import 'pcm.dart';

class RecordCapture implements PcmCapture {
  RecordCapture({AudioRecorder? recorder}) : _recorder = recorder ?? AudioRecorder();

  final AudioRecorder _recorder;
  StreamSubscription<List<int>>? _sub;

  @override
  Future<bool> start({void Function(List<int> frame)? onFrame}) async {
    if (onFrame == null) {
      return false;
    }
    if (!await _recorder.hasPermission()) {
      return false;
    }
    final stream = await _recorder.startStream(
      const RecordConfig(
        encoder: AudioEncoder.pcm16bits,
        sampleRate: targetSampleRate,
        numChannels: 1,
      ),
    );
    resetPcmCarryForTests();
    _sub = stream.listen((chunk) {
      final floats = <double>[];
      for (var i = 0; i < chunk.length - 1; i += 2) {
        final sample = chunk[i] | (chunk[i + 1] << 8);
        final signed = sample > 32767 ? sample - 65536 : sample;
        floats.add(signed / 32768.0);
      }
      for (final frame in float32ToPcm16Frames(floats, targetSampleRate)) {
        onFrame(frame);
      }
    });
    return true;
  }

  @override
  Future<void> stop() async {
    await _sub?.cancel();
    _sub = null;
    await _recorder.stop();
  }
}
