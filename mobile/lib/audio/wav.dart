import 'dart:typed_data';

const int _sampleRate = 16000;

Uint8List pcm16ToWav(List<int> pcmBytes) {
  final dataBytes = pcmBytes.length;
  final buffer = Uint8List(44 + dataBytes);
  final view = ByteData.sublistView(buffer);

  void writeAscii(int offset, String text) {
    for (var i = 0; i < text.length; i++) {
      buffer[offset + i] = text.codeUnitAt(i);
    }
  }

  writeAscii(0, 'RIFF');
  view.setUint32(4, 36 + dataBytes, Endian.little);
  writeAscii(8, 'WAVE');
  writeAscii(12, 'fmt ');
  view.setUint32(16, 16, Endian.little);
  view.setUint16(20, 1, Endian.little);
  view.setUint16(22, 1, Endian.little);
  view.setUint32(24, _sampleRate, Endian.little);
  view.setUint32(28, _sampleRate * 2, Endian.little);
  view.setUint16(32, 2, Endian.little);
  view.setUint16(34, 16, Endian.little);
  writeAscii(36, 'data');
  view.setUint32(40, dataBytes, Endian.little);
  buffer.setRange(44, 44 + dataBytes, pcmBytes);
  return buffer;
}
