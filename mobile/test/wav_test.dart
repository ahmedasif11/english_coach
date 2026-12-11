import 'dart:typed_data';

import 'package:flutter_test/flutter_test.dart';

import 'package:english_coach_mobile/audio/wav.dart';

void main() {
  test('pcm16ToWav header and PCM round-trip', () {
    final pcm = List<int>.generate(128, (i) => i & 0xff);
    final wav = pcm16ToWav(pcm);
    expect(wav.length, 44 + pcm.length);

    final view = ByteData.sublistView(wav);
    expect(String.fromCharCodes(wav.sublist(0, 4)), 'RIFF');
    expect(String.fromCharCodes(wav.sublist(8, 12)), 'WAVE');
    expect(String.fromCharCodes(wav.sublist(12, 16)), 'fmt ');
    expect(view.getUint16(20, Endian.little), 1); // PCM
    expect(view.getUint16(22, Endian.little), 1); // mono
    expect(view.getUint32(24, Endian.little), 16000);
    expect(view.getUint16(34, Endian.little), 16); // bits
    expect(String.fromCharCodes(wav.sublist(36, 40)), 'data');
    expect(view.getUint32(40, Endian.little), pcm.length);
    expect(wav.sublist(44), pcm);
  });
}