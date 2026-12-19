import 'dart:convert';
import 'dart:typed_data';

import 'package:english_coach_api/api_v1.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';

import 'package:english_coach_mobile/api/api_client.dart';
import 'package:english_coach_mobile/api/path_util.dart';
import 'package:english_coach_mobile/api/token_store.dart';
import 'package:english_coach_mobile/app_state.dart';
import 'package:english_coach_mobile/audio/capture.dart';
import 'package:english_coach_mobile/audio/pcm.dart';
import 'package:english_coach_mobile/audio/playback.dart';
import 'package:english_coach_mobile/screens/practice_screen.dart';

const _base = 'https://coach.test';
const _runId = 10;

Map<String, dynamic> _runStatus() => {
      'stage': 'guided',
      'progress': {'done': 0, 'total': 2},
      'card_reviewed': true,
    };

Map<String, dynamic> _spokenStep() => {
      'kind': 'item',
      'item_id': 4,
      'type': 'speak_guided',
      'prompt': 'Say what you did yesterday.',
      'spoken': true,
    };

Map<String, dynamic> _textStep() => {
      'kind': 'item',
      'item_id': 5,
      'type': 'text',
      'prompt': 'Complete the sentence.',
      'spoken': false,
    };

Map<String, dynamic> _errorSpotStep() => {
      'kind': 'item',
      'item_id': 7,
      'type': 'error_spot',
      'prompt': 'Find the agreement mistake.',
      'spoken': false,
      'incorrect_sentence': "He don't like spicy food.",
      'instructions': 'Type the full corrected sentence.',
    };

Map<String, dynamic> _mcqStep() => {
      'kind': 'item',
      'item_id': 6,
      'type': 'choose',
      'prompt': 'Choose the correct sentence.',
      'spoken': false,
      'choices': [
        {'text': 'I went yesterday.'},
        {'text': 'I go yesterday.'},
      ],
    };

Map<String, dynamic> _attemptOk() => {
      'outcome': 'ok',
      'next': 'retry',
      'feedback': {'kind': 'prompt', 'text': 'Thanks.'},
    };

Map<String, dynamic> _attemptRetry() => {
      'outcome': 'retry',
      'next': 'retry',
      'feedback': {'kind': 'prompt', 'text': 'Try once more.'},
    };

String _pathFor(String template) => Uri.parse(_base + fillApiPath(template, {'run_id': _runId.toString()})).path;

class _ConfigurableFakeCapture implements PcmCapture {
  _ConfigurableFakeCapture({
    this.startOk = true,
    this.framesOnStart = const [],
    this.framesOnSecondStart = const [],
  });

  final bool startOk;
  final List<List<int>> framesOnStart;
  final List<List<int>> framesOnSecondStart;
  int startCalls = 0;
  int stopCalls = 0;

  @override
  Future<bool> start({void Function(List<int> frame)? onFrame}) async {
    startCalls++;
    if (!startOk) {
      return false;
    }
    final frames = startCalls == 1 ? framesOnStart : framesOnSecondStart;
    for (final frame in frames) {
      onFrame?.call(frame);
    }
    return true;
  }

  @override
  Future<void> stop() async {
    stopCalls++;
  }
}

AppState _appState({
  required ApiClient api,
  required PcmCapture capture,
}) {
  final tokens = TokenStore()..setTokens(access: 'a', refresh: 'r');
  return AppState(
    tokenStore: tokens,
    apiClient: api,
    capture: capture,
    playback: _FakePlayback(),
  );
}

ApiClient _apiForStep(
  Map<String, dynamic> step, {
  void Function(http.Request request)? onAttemptsPost,
  void Function()? onEndPost,
}) {
  final tokens = TokenStore()..setTokens(access: 'a', refresh: 'r');
  final attemptsPath = _pathFor(pathPracticeRunsRun_idAttempts);
  final nextPath = _pathFor(pathPracticeRunsRun_idNext);
  final runPath = _pathFor(pathPracticeRunsRun_id);
  final endPath = _pathFor(pathPracticeRunsRun_idEnd);
  return ApiClient(
    tokens: tokens,
    baseUrl: _base,
    httpClient: MockClient((request) async {
      if (request.url.path == nextPath) {
        return http.Response(jsonEncode(step), 200);
      }
      if (request.url.path == runPath) {
        return http.Response(jsonEncode(_runStatus()), 200);
      }
      if (request.method == 'POST' && request.url.path.contains('attempts')) {
        onAttemptsPost?.call(request as http.Request);
        return http.Response(jsonEncode(_attemptOk()), 200);
      }
      if (request.url.path == endPath && request.method == 'POST') {
        onEndPost?.call();
        return http.Response(jsonEncode({'stage': 'abandoned'}), 200);
      }
      return http.Response('{}', 404);
    }),
  );
}

Future<void> _pumpTicks(WidgetTester tester, {int count = 10}) async {
  for (var i = 0; i < count; i++) {
    await tester.pump(const Duration(milliseconds: 50));
  }
}

Future<void> _tap(WidgetTester tester, Finder finder) async {
  await tester.scrollUntilVisible(
    finder,
    500,
    scrollable: find.byType(Scrollable).first,
  );
  await tester.pump();
  await tester.tap(finder);
}

Future<void> _pumpPractice(
  WidgetTester tester, {
  required AppState appState,
}) async {
  await tester.pumpWidget(
    MaterialApp(
      home: PracticeScreen(appState: appState, existingRunId: _runId),
    ),
  );
  // Indeterminate progress and short motion can prevent pumpAndSettle from finishing.
  for (var i = 0; i < 60; i++) {
    await tester.pump(const Duration(milliseconds: 20));
    if (find.text('Record').evaluate().isNotEmpty ||
        find.text('Complete the sentence.').evaluate().isNotEmpty ||
        find.text('Choose the correct sentence.').evaluate().isNotEmpty ||
        find.textContaining('Could not').evaluate().isNotEmpty) {
      break;
    }
  }
}

int? _wavDataChunkSize(List<int> body) {
  final riff = _indexOfSublist(body, [0x52, 0x49, 0x46, 0x46]);
  if (riff == null || riff + 44 > body.length) {
    return null;
  }
  final view = ByteData.sublistView(Uint8List.fromList(body.sublist(riff)));
  if (String.fromCharCodes(body.sublist(riff + 36, riff + 40)) != 'data') {
    return null;
  }
  return view.getUint32(40, Endian.little);
}

int? _indexOfSublist(List<int> haystack, List<int> needle) {
  for (var i = 0; i <= haystack.length - needle.length; i++) {
    var match = true;
    for (var j = 0; j < needle.length; j++) {
      if (haystack[i + j] != needle[j]) {
        match = false;
        break;
      }
    }
    if (match) {
      return i;
    }
  }
  return null;
}

void main() {
  const headphones =
      'Use headphones so the coach\'s voice is not picked up by the microphone.';

  testWidgets('spoken item shows Record and headphones notice', (tester) async {
    final capture = _ConfigurableFakeCapture();
    final api = _apiForStep(_spokenStep());
    await _pumpPractice(tester, appState: _appState(api: api, capture: capture));

    expect(find.widgetWithText(FilledButton, 'Record'), findsOneWidget);
    expect(find.text(headphones), findsOneWidget);
    expect(find.byType(TextField), findsOneWidget);
  });

  testWidgets('spoken item posts multipart WAV after Record, Stop, Submit', (tester) async {
  final shortFrame = List<int>.filled(frameBytes, 1);
    final capture = _ConfigurableFakeCapture(framesOnStart: [shortFrame]);
    http.Request? attemptsRequest;
    final api = _apiForStep(
      _spokenStep(),
      onAttemptsPost: (r) => attemptsRequest = r,
    );
    await _pumpPractice(tester, appState: _appState(api: api, capture: capture));

    await _tap(tester, find.widgetWithText(FilledButton, 'Record'));
    await _pumpTicks(tester);
    await _tap(tester, find.widgetWithText(FilledButton, 'Stop'));
    await _pumpTicks(tester, count: 30);

    await _tap(tester, find.widgetWithText(ElevatedButton, 'Submit'));
    await _pumpTicks(tester, count: 20);

    expect(attemptsRequest, isNotNull);
    final body = attemptsRequest!.bodyBytes;
    final meta = utf8.decode(body.take(512).toList(), allowMalformed: true);
    expect(attemptsRequest!.headers['content-type'], contains('multipart/form-data'));
    expect(meta, contains('name="item_id"'));
    expect(meta, contains('filename="practice.wav"'));
    expect(_indexOfSublist(body, [0x52, 0x49, 0x46, 0x46]), isNotNull); // RIFF
    expect(meta, isNot(contains('"answer"')));
    expect(attemptsRequest!.headers['content-type'], isNot(contains('application/json')));
  });

  testWidgets('start false shows error; typed answer uses JSON submit', (tester) async {
    final capture = _ConfigurableFakeCapture(startOk: false);
    http.Request? attemptsRequest;
    final api = _apiForStep(
      _spokenStep(),
      onAttemptsPost: (r) => attemptsRequest = r,
    );
    await _pumpPractice(tester, appState: _appState(api: api, capture: capture));

    await _tap(tester, find.widgetWithText(FilledButton, 'Record'));
    await _pumpTicks(tester);
    expect(find.textContaining('unavailable'), findsOneWidget);

    final submit = find.widgetWithText(ElevatedButton, 'Submit');
    expect(tester.widget<ElevatedButton>(submit).onPressed, isNull);

    await tester.enterText(find.byType(TextField), 'hello');
    await _pumpTicks(tester);
    expect(tester.widget<ElevatedButton>(submit).onPressed, isNotNull);
    await _tap(tester, submit);
    await _pumpTicks(tester, count: 20);

    expect(attemptsRequest, isNotNull);
    final decoded = jsonDecode(utf8.decode(attemptsRequest!.bodyBytes)) as Map<String, dynamic>;
    expect(decoded['item_id'], 4);
    expect(decoded['answer'], 'hello');
    expect(attemptsRequest!.headers['content-type'], 'application/json');
  });

  testWidgets('non-spoken item has no Record and submits JSON', (tester) async {
    final capture = _ConfigurableFakeCapture();
    http.Request? attemptsRequest;
    final api = _apiForStep(
      _textStep(),
      onAttemptsPost: (r) => attemptsRequest = r,
    );
    await _pumpPractice(tester, appState: _appState(api: api, capture: capture));

    expect(find.widgetWithText(FilledButton, 'Record'), findsNothing);
    await tester.enterText(find.byType(TextField), '  hello  ');
    await _pumpTicks(tester);
    await _tap(tester, find.widgetWithText(ElevatedButton, 'Submit'));
    await _pumpTicks(tester, count: 20);

    expect(attemptsRequest, isNotNull);
    final decoded = jsonDecode(utf8.decode(attemptsRequest!.bodyBytes)) as Map<String, dynamic>;
    expect(decoded['item_id'], 5);
    expect(decoded['answer'], 'hello');
  });

  testWidgets('30 s cap stops capture and posts capped WAV data', (tester) async {
    const capBytes = 960000;
    final overFrame = List<int>.filled(capBytes + frameBytes, 2);
    final capture = _ConfigurableFakeCapture(framesOnStart: [overFrame]);
    http.Request? attemptsRequest;
    final api = _apiForStep(
      _spokenStep(),
      onAttemptsPost: (r) => attemptsRequest = r,
    );
    await _pumpPractice(tester, appState: _appState(api: api, capture: capture));

    await _tap(tester, find.widgetWithText(FilledButton, 'Record'));
    await _pumpTicks(tester, count: 80);

    expect(capture.stopCalls, greaterThanOrEqualTo(1));
    expect(find.widgetWithText(FilledButton, 'Record'), findsOneWidget);
    expect(find.widgetWithText(FilledButton, 'Stop'), findsNothing);

    await _tap(tester, find.widgetWithText(ElevatedButton, 'Submit'));
    await _pumpTicks(tester, count: 20);

    expect(attemptsRequest, isNotNull);
    expect(_wavDataChunkSize(attemptsRequest!.bodyBytes), capBytes);
  });

  testWidgets('Leave practice stops capture while recording', (tester) async {
    final capture = _DelayedFrameFakeCapture();
    var endCalls = 0;
    final api = _apiForStep(
      _spokenStep(),
      onEndPost: () => endCalls++,
    );
    await _pumpPractice(tester, appState: _appState(api: api, capture: capture));

    await _tap(tester, find.widgetWithText(FilledButton, 'Record'));
    await tester.pump();
    expect(capture.stopCalls, 0);

    await _tap(tester, find.text('Leave practice'));
    await _pumpTicks(tester, count: 20);
    expect(capture.stopCalls, greaterThanOrEqualTo(1));
    expect(endCalls, 1);
  });

  testWidgets('error-spot shows labelled sentence and instructions', (tester) async {
    final capture = _ConfigurableFakeCapture();
    final api = _apiForStep(_errorSpotStep());
    await _pumpPractice(tester, appState: _appState(api: api, capture: capture));

    expect(find.text('Find the agreement mistake.'), findsOneWidget);
    expect(find.text('FIX THIS SENTENCE'), findsOneWidget);
    expect(find.text("He don't like spicy food."), findsOneWidget);
    expect(find.text('Type the full corrected sentence.'), findsOneWidget);
    expect(find.text('Yesterday needs past went'), findsNothing);
  });

  testWidgets('empty hint feedback does not show Hint chrome', (tester) async {
    final capture = _ConfigurableFakeCapture();
    final tokens = TokenStore()..setTokens(access: 'a', refresh: 'r');
    final attemptsPath = _pathFor(pathPracticeRunsRun_idAttempts);
    final nextPath = _pathFor(pathPracticeRunsRun_idNext);
    final runPath = _pathFor(pathPracticeRunsRun_id);
    final api = ApiClient(
      tokens: tokens,
      baseUrl: _base,
      httpClient: MockClient((request) async {
        if (request.url.path == nextPath) {
          return http.Response(jsonEncode(_textStep()), 200);
        }
        if (request.url.path == runPath) {
          return http.Response(jsonEncode(_runStatus()), 200);
        }
        if (request.method == 'POST' && request.url.path == attemptsPath) {
          return http.Response(
            jsonEncode({
              'outcome': 'retry',
              'next': 'retry',
              'feedback': {'kind': 'hint', 'text': ''},
            }),
            200,
          );
        }
        return http.Response('{}', 404);
      }),
    );
    await _pumpPractice(tester, appState: _appState(api: api, capture: capture));

    await tester.enterText(find.byType(TextField), 'wrong');
    await _pumpTicks(tester);
    await _tap(tester, find.widgetWithText(ElevatedButton, 'Submit'));
    await _pumpTicks(tester, count: 20);

    expect(find.text('Hint'), findsNothing);
  });

  testWidgets('retry feedback keeps Submit for another attempt', (tester) async {
    final capture = _ConfigurableFakeCapture();
  var attemptPosts = 0;
    final tokens = TokenStore()..setTokens(access: 'a', refresh: 'r');
    final attemptsPath = _pathFor(pathPracticeRunsRun_idAttempts);
    final nextPath = _pathFor(pathPracticeRunsRun_idNext);
    final runPath = _pathFor(pathPracticeRunsRun_id);
    final api = ApiClient(
      tokens: tokens,
      baseUrl: _base,
      httpClient: MockClient((request) async {
        if (request.url.path == nextPath) {
          return http.Response(jsonEncode(_errorSpotStep()), 200);
        }
        if (request.url.path == runPath) {
          return http.Response(jsonEncode(_runStatus()), 200);
        }
        if (request.method == 'POST' && request.url.path == attemptsPath) {
          attemptPosts++;
          if (attemptPosts == 1) {
            return http.Response(jsonEncode(_attemptRetry()), 200);
          }
          return http.Response(jsonEncode({..._attemptOk(), 'next': 'advance'}), 200);
        }
        return http.Response('{}', 404);
      }),
    );
    await _pumpPractice(tester, appState: _appState(api: api, capture: capture));

    await tester.enterText(find.byType(TextField), 'He does not like spicy food.');
    await _pumpTicks(tester);
    await _tap(tester, find.widgetWithText(ElevatedButton, 'Submit'));
    await _pumpTicks(tester, count: 20);

    expect(find.text('Try once more.'), findsOneWidget);
    final submitAfterRetry = find.widgetWithText(ElevatedButton, 'Submit');
    await tester.scrollUntilVisible(
      submitAfterRetry,
      500,
      scrollable: find.byType(Scrollable).first,
    );
    expect(submitAfterRetry, findsOneWidget);
    expect(find.widgetWithText(OutlinedButton, 'Clear answer'), findsOneWidget);

    await _tap(tester, submitAfterRetry);
    await _pumpTicks(tester, count: 20);
    expect(attemptPosts, 2);
  });

  testWidgets('MCQ posts selected choice on Continue', (tester) async {
    final capture = _ConfigurableFakeCapture();
    http.Request? attemptsRequest;
    final api = _apiForStep(
      _mcqStep(),
      onAttemptsPost: (r) => attemptsRequest = r,
    );
    await _pumpPractice(tester, appState: _appState(api: api, capture: capture));

    expect(find.byType(TextField), findsNothing);
    await _tap(tester, find.text('I went yesterday.'));
    await _pumpTicks(tester);
    await _tap(tester, find.widgetWithText(ElevatedButton, 'Continue'));
    await _pumpTicks(tester, count: 20);

    expect(attemptsRequest, isNotNull);
    final decoded = jsonDecode(utf8.decode(attemptsRequest!.bodyBytes)) as Map<String, dynamic>;
    expect(decoded['item_id'], 6);
    expect(decoded['answer'], 'I went yesterday.');
    expect(find.textContaining('Choose an answer'), findsNothing);
  });

  testWidgets('MCQ Continue with no selection shows error and does not POST', (tester) async {
    final capture = _ConfigurableFakeCapture();
    var attemptPosts = 0;
    final api = _apiForStep(
      _mcqStep(),
      onAttemptsPost: (_) => attemptPosts++,
    );
    await _pumpPractice(tester, appState: _appState(api: api, capture: capture));

    await _tap(tester, find.widgetWithText(ElevatedButton, 'Continue'));
    await _pumpTicks(tester);
    expect(find.textContaining('Choose an answer'), findsOneWidget);
    expect(attemptPosts, 0);
  });

  testWidgets('empty typed submit shows error and does not POST', (tester) async {
    final capture = _ConfigurableFakeCapture();
    var attemptPosts = 0;
    final api = _apiForStep(
      _textStep(),
      onAttemptsPost: (_) => attemptPosts++,
    );
    await _pumpPractice(tester, appState: _appState(api: api, capture: capture));

    await _tap(tester, find.widgetWithText(ElevatedButton, 'Submit'));
    await _pumpTicks(tester);
    expect(find.textContaining('Enter an answer'), findsOneWidget);
    expect(attemptPosts, 0);
  });

  testWidgets('resume on SESSION_ACTIVE loads existing run', (tester) async {
    const concept = 'gram.verb.past_simple';
    final capture = _ConfigurableFakeCapture();
    final tokens = TokenStore()..setTokens(access: 'a', refresh: 'r');
    final nextPath = _pathFor(pathPracticeRunsRun_idNext);
    final runPath = _pathFor(pathPracticeRunsRun_id);
    var nextCalls = 0;
    final api = ApiClient(
      tokens: tokens,
      baseUrl: _base,
      httpClient: MockClient((request) async {
        if (request.url.path == pathPracticeRuns && request.method == 'POST') {
          return http.Response(
            jsonEncode({
              'error': {
                'code': 'SESSION_ACTIVE',
                'message': 'active',
                'retryable': false,
              },
              'session_id': 1,
              'mode': 'practice',
              'concept_id': concept,
              'run_id': _runId,
            }),
            409,
          );
        }
        if (request.url.path == nextPath) {
          nextCalls++;
          return http.Response(jsonEncode(_textStep()), 200);
        }
        if (request.url.path == runPath) {
          return http.Response(jsonEncode(_runStatus()), 200);
        }
        return http.Response('{}', 404);
      }),
    );
    await tester.pumpWidget(
      MaterialApp(
        home: PracticeScreen(
          appState: _appState(api: api, capture: capture),
          conceptId: concept,
        ),
      ),
    );
    for (var i = 0; i < 60; i++) {
      await tester.pump(const Duration(milliseconds: 20));
      if (find.text('Complete the sentence.').evaluate().isNotEmpty) {
        break;
      }
    }
    expect(nextCalls, greaterThanOrEqualTo(1));
    expect(find.text('Complete the sentence.'), findsOneWidget);
  });

  testWidgets('Previous hidden when can_go_back is false on teach', (tester) async {
    final capture = _ConfigurableFakeCapture();
    final tokens = TokenStore()..setTokens(access: 'a', refresh: 'r');
    final nextPath = _pathFor(pathPracticeRunsRun_idNext);
    final runPath = _pathFor(pathPracticeRunsRun_id);
    final api = ApiClient(
      tokens: tokens,
      baseUrl: _base,
      httpClient: MockClient((request) async {
        if (request.url.path == nextPath) {
          return http.Response(
            jsonEncode({'kind': 'teach', 'sections': {}}),
            200,
          );
        }
        if (request.url.path == runPath) {
          return http.Response(
            jsonEncode({
              'stage': 'teach',
              'progress': {'done': 0, 'total': 4},
              'card_reviewed': true,
            }),
            200,
          );
        }
        return http.Response('{}', 404);
      }),
    );
    await _pumpPractice(tester, appState: _appState(api: api, capture: capture));
    expect(find.text('Previous'), findsNothing);
  });

  testWidgets('Previous hidden when can_go_back is false', (tester) async {
    final capture = _ConfigurableFakeCapture();
    final tokens = TokenStore()..setTokens(access: 'a', refresh: 'r');
    final nextPath = _pathFor(pathPracticeRunsRun_idNext);
    final runPath = _pathFor(pathPracticeRunsRun_id);
    final api = ApiClient(
      tokens: tokens,
      baseUrl: _base,
      httpClient: MockClient((request) async {
        if (request.url.path == nextPath) {
          return http.Response(
            jsonEncode({'kind': 'teach', 'sections': {}}),
            200,
          );
        }
        if (request.url.path == runPath) {
          return http.Response(
            jsonEncode({
              'stage': 'teach',
              'progress': {'done': 1, 'total': 4},
              'card_reviewed': true,
              'can_go_back': false,
            }),
            200,
          );
        }
        return http.Response('{}', 404);
      }),
    );
    await _pumpPractice(tester, appState: _appState(api: api, capture: capture));
    expect(find.text('Previous'), findsNothing);
  });
}

/// Starts successfully but does not emit frames until after pump (recording stays active).
class _DelayedFrameFakeCapture implements PcmCapture {
  void Function(List<int> frame)? _onFrame;
  int stopCalls = 0;

  @override
  Future<bool> start({void Function(List<int> frame)? onFrame}) async {
    _onFrame = onFrame;
    return true;
  }

  @override
  Future<void> stop() async {
    stopCalls++;
  }
}

class _FakePlayback implements PcmPlayback {
  @override
  int get queuedChunkCount => 0;

  @override
  bool get isPlaying => false;

  @override
  Future<void> clear() async {}

  @override
  Future<void> dispose() async {}

  @override
  Future<void> enqueuePcm(List<int> pcm, {required int sampleRate}) async {}
}