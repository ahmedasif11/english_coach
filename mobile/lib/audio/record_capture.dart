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
    final Stream<List<int>> stream;
    try {
      stream = await _recorder.startStream(
        const RecordConfig(
          encoder: AudioEncoder.pcm16bits,
          sampleRate: targetSampleRate,
          numChannels: 1,
          echoCancel: true,
        ),
      );
    } catch (_) {
      return false;
    }
    resetPcmCarryForTests();
    _sub = stream.listen((chunk) {
      final floats = pcm16LeToFloat32(chunk);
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
