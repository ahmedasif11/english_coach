abstract class PcmPlayback {
  int get queuedChunkCount;
  bool get isPlaying;

  Future<void> enqueuePcm(List<int> pcm, {required int sampleRate});
  Future<void> clear();
  Future<void> dispose();
}
