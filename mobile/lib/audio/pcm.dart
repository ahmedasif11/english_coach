import 'dart:typed_data';

const int targetSampleRate = 16000;
const int frameSamples = 320;
const int frameBytes = frameSamples * 2;
const int v1AudioHeaderBytes = 9;
const int pcm16_24kSampleRate = 24000;

typedef VoiceState = String;

bool isUplinkGateOpen(int playbackQueueLength, VoiceState serverState) {
  if (playbackQueueLength > 0) {
    return false;
  }
  if (serverState == 'thinking' || serverState == 'speaking') {
    return false;
  }
  return serverState == 'listening';
}

class V1AudioChunk {
  V1AudioChunk({required this.turn, required this.pcm});
  final int turn;
  final List<int> pcm;
}

V1AudioChunk? parseV1AudioBinary(List<int> data) {
  if (data.length < v1AudioHeaderBytes) {
    return null;
  }
  if (data[0] != 1) {
    return null;
  }
  final turn = (data[1] << 24) | (data[2] << 16) | (data[3] << 8) | data[4];
  return V1AudioChunk(turn: turn, pcm: data.sublist(v1AudioHeaderBytes));
}

List<int> _int16Carry = [];

void resetPcmCarryForTests() {
  _int16Carry = [];
}

List<List<int>> float32ToPcm16Frames(List<double> samples, int inputSampleRate) {
  final fresh = _resampleTo16k(samples, inputSampleRate);
  final combined = <int>[..._int16Carry, ...fresh];
  final frames = <List<int>>[];
  var offset = 0;
  while (offset + frameSamples <= combined.length) {
    final frame = combined.sublist(offset, offset + frameSamples);
    final bytes = List<int>.filled(frameBytes, 0);
    for (var i = 0; i < frameSamples; i++) {
      final v = frame[i].clamp(-32768, 32767);
      bytes[i * 2] = v & 0xff;
      bytes[i * 2 + 1] = (v >> 8) & 0xff;
    }
    frames.add(bytes);
    offset += frameSamples;
  }
  _int16Carry = combined.sublist(offset);
  return frames;
}

List<int> _resampleTo16k(List<double> input, int inputSampleRate) {
  if (inputSampleRate == targetSampleRate) {
    return input.map((s) {
      final c = s.clamp(-1.0, 1.0);
      return (c * 32767).round();
    }).toList();
  }
  final ratio = inputSampleRate / targetSampleRate;
  final outLen = (input.length / ratio).floor();
  final out = <int>[];
  for (var i = 0; i < outLen; i++) {
    final src = i * ratio;
    final idx = src.floor();
    final frac = src - idx;
    final s0 = idx < input.length ? input[idx] : 0.0;
    final s1 = idx + 1 < input.length ? input[idx + 1] : s0;
    final sample = s0 + (s1 - s0) * frac;
    final c = sample.clamp(-1.0, 1.0);
    out.add((c * 32767).round());
  }
  return out;
}

Float32List pcm16LeToFloat32(List<int> bytes) {
  final n = bytes.length ~/ 2;
  final out = Float32List(n);
  for (var i = 0; i < n; i++) {
    final sample = bytes[i * 2] | (bytes[i * 2 + 1] << 8);
    final signed = sample > 32767 ? sample - 65536 : sample;
    out[i] = signed / 32768.0;
  }
  return out;
}
