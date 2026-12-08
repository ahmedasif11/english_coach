abstract class PcmCapture {
  Future<bool> start({void Function(List<int> frame)? onFrame});
  Future<void> stop();
}
