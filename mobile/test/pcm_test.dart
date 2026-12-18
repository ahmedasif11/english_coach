import 'package:flutter_test/flutter_test.dart';

import 'package:english_coach_mobile/audio/pcm.dart';

void main() {
  test('float32ToPcm16Frames yields 640-byte frames', () {
    resetPcmCarryForTests();
    final samples = List<double>.filled(320, 0.5);
    final frames = float32ToPcm16Frames(samples, targetSampleRate);
    expect(frames, hasLength(1));
    expect(frames.first, hasLength(frameBytes));
  });

  test('parseV1AudioBinary strips nine-byte header', () {
    final pcm = [0, 1, 2, 3, 4, 5];
    final packet = <int>[
      1,
      0,
      0,
      0,
      3,
      0,
      0,
      0,
      0,
      ...pcm,
    ];
    final parsed = parseV1AudioBinary(packet);
    expect(parsed, isNotNull);
    expect(parsed!.turn, 3);
    expect(parsed.pcm, pcm);
  });

  test('isUplinkGateOpen blocks during speaking and playback queue', () {
    expect(isUplinkGateOpen(0, 'listening'), isTrue);
    expect(isUplinkGateOpen(1, 'listening'), isFalse);
    expect(isUplinkGateOpen(0, 'speaking'), isFalse);
  });

  test('pcm16LeToFloat32 decodes little-endian int16', () {
    expect(pcm16LeToFloat32([0, 0]), [0.0]);
    expect(pcm16LeToFloat32([0x00, 0x40]).first, closeTo(0.5, 0.001));
    expect(pcm16LeToFloat32([0x00, 0x80]).first, closeTo(-1.0, 0.001));
  });
}