import 'dart:async';

import 'package:stream_channel/stream_channel.dart';
import 'package:english_coach_mobile/audio/playback.dart';

class FakePlayback implements PcmPlayback {
  final List<List<int>> played = [];
  int _queued = 0;
  bool _playing = false;

  @override
  int get queuedChunkCount => _queued;

  @override
  bool get isPlaying => _playing;

  @override
  Future<void> enqueuePcm(List<int> pcm, {required int sampleRate}) async {
    played.add(List<int>.from(pcm));
    _queued++;
    _playing = true;
    _queued--;
    _playing = _queued > 0;
  }

  void setHold({required int queued, required bool playing}) {
    _queued = queued;
    _playing = playing;
  }

  @override
  Future<void> clear() async {
    _queued = 0;
    _playing = false;
    played.clear();
  }

  @override
  Future<void> dispose() async {}
}

class FakeWsHarness {
  static StreamChannelController<dynamic>? controller;
  static final List<Uri> connectUris = [];

  static StreamChannel<dynamic> connect(Uri uri, Iterable<String> protocols) {
    connectUris.add(uri);
    controller = StreamChannelController<dynamic>(sync: true);
    return controller!.local;
  }

  static void serverSend(dynamic data) {
    controller!.foreign.sink.add(data);
  }

  static void serverClose() {
    controller!.foreign.sink.close();
  }

  static void reset() {
    controller = null;
    connectUris.clear();
  }
}

class MockHttpClient {
  MockHttpClient(this.handler);
  final Future<MockResponse> Function(MockRequest request) handler;
  int refreshCalls = 0;

  Future<MockResponse> execute(MockRequest request) => handler(request);
}

class MockRequest {
  MockRequest({required this.method, required this.uri, this.body, this.headers = const {}});
  final String method;
  final Uri uri;
  final String? body;
  final Map<String, String> headers;
}

class MockResponse {
  MockResponse(this.status, this.body, {this.headers = const {}});
  final int status;
  final String body;
  final Map<String, String> headers;
}