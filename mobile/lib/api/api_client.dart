import 'dart:convert';
import 'dart:math';

import 'package:english_coach_api/api_v1.dart';
import 'package:http/http.dart' as http;

import '../config/api_config.dart';
import 'api_errors.dart';
import 'path_util.dart';
import 'token_store.dart';

typedef HttpClientFactory = http.Client Function();

class ApiClient {
  ApiClient({
    required this.tokens,
    http.Client? httpClient,
    HttpClientFactory? httpClientFactory,
    void Function()? onAuthRequired,
    String? baseUrl,
  })  : _http = httpClient ?? (httpClientFactory?.call() ?? http.Client()),
        _ownsClient = httpClient == null && httpClientFactory == null,
        onAuthRequired = onAuthRequired,
        _baseUrl = baseUrl;

  final TokenStore tokens;
  void Function()? onAuthRequired;
  final http.Client _http;
  final bool _ownsClient;
  final String? _baseUrl;

  String _restUrl(String path) {
    final base = _baseUrl ?? ApiConfig.base;
    if (base.isEmpty) {
      return path;
    }
    return '$base$path';
  }

  bool _refreshInFlight = false;

  void dispose() {
    if (_ownsClient) {
      _http.close();
    }
  }

  static bool pathOpenWithoutAuth(String method, String path) {
    final upper = method.toUpperCase();
    if (upper == 'GET') {
      return path == pathHealth || path == pathMeta;
    }
    if (upper == 'POST') {
      return path == pathAuthRegister ||
          path == pathAuthLogin ||
          path == pathAuthRefresh ||
          path == pathAuthLogout ||
          path == pathAuthGoogle;
    }
    return false;
  }

  Map<String, dynamic>? _apiErrorExtras(Map body) {
    final extras = <String, dynamic>{};
    for (final entry in body.entries) {
      if (entry.key == 'error') {
        continue;
      }
      extras[entry.key.toString()] = entry.value;
    }
    return extras.isEmpty ? null : extras;
  }

  ApiException parseApiError(int status, dynamic body) {
    if (body is Map && body['error'] is Map) {
      final err = body['error'] as Map;
      return ApiException(
        status: status,
        code: err['code']?.toString() ?? 'HTTP_$status',
        message: err['message']?.toString() ?? 'Request failed',
        retryable: err['retryable'] == true,
        extras: _apiErrorExtras(body),
      );
    }
    return ApiException(
      status: status,
      code: 'HTTP_$status',
      message: 'Request failed',
    );
  }

  Future<void> refreshAccessToken() async {
    if (_refreshInFlight) {
      return;
    }
    final refresh = tokens.refreshToken;
    if (refresh == null || refresh.isEmpty) {
      throw ApiException(status: 401, code: 'UNAUTHORIZED', message: 'Not signed in');
    }
    _refreshInFlight = true;
    try {
      final uri = Uri.parse(_restUrl(pathAuthRefresh));
      final response = await _http.post(
        uri,
        headers: const {
          'Accept': 'application/json',
          'Content-Type': 'application/json',
        },
        body: jsonEncode({'refresh_token': refresh}),
      );
      final body = response.body.isEmpty ? null : jsonDecode(response.body);
      if (response.statusCode != 200) {
        throw parseApiError(response.statusCode, body);
      }
      final map = body as Map<String, dynamic>;
      tokens.setTokens(
        access: map['access_token'] as String,
        refresh: map['refresh_token'] as String,
      );
      await tokens.persist();
    } finally {
      _refreshInFlight = false;
    }
  }

  Future<({int statusCode, dynamic body})> _exchange(
    String path, {
    String method = 'GET',
    Object? jsonBody,
    Map<String, String>? extraHeaders,
    bool skipAuth = false,
    String? idempotencyKey,
  }) async {
    final hasBase = (_baseUrl ?? ApiConfig.base).isNotEmpty;
    if (!hasBase && !skipAuth && !pathOpenWithoutAuth(method, path)) {
      throw ApiException(
        status: 0,
        code: 'NO_API_BASE',
        message: 'API_BASE is not configured',
      );
    }
    final headers = <String, String>{
      'Accept': 'application/json',
      ...?extraHeaders,
    };
    if (!skipAuth && !pathOpenWithoutAuth(method, path)) {
      final access = tokens.accessToken;
      if (access == null || access.isEmpty) {
        throw ApiException(status: 401, code: 'UNAUTHORIZED', message: 'Not signed in');
      }
      headers['Authorization'] = 'Bearer $access';
    }
    if (idempotencyKey != null) {
      headers['Idempotency-Key'] = idempotencyKey;
    }
    String? bodyText;
    if (jsonBody != null) {
      headers['Content-Type'] = 'application/json';
      bodyText = jsonEncode(jsonBody);
    }
    final uri = Uri.parse(_restUrl(path));
    late http.Response response;
    switch (method.toUpperCase()) {
      case 'GET':
        response = await _http.get(uri, headers: headers);
      case 'POST':
        response = await _http.post(uri, headers: headers, body: bodyText);
      case 'PUT':
        response = await _http.put(uri, headers: headers, body: bodyText);
      case 'PATCH':
        response = await _http.patch(uri, headers: headers, body: bodyText);
      case 'DELETE':
        response = await _http.delete(uri, headers: headers, body: bodyText);
      default:
        throw ApiException(status: 0, code: 'BAD_METHOD', message: method);
    }
    dynamic parsed;
    if (response.body.isNotEmpty) {
      try {
        parsed = jsonDecode(response.body);
      } catch (_) {
        parsed = response.body;
      }
    }
    return (statusCode: response.statusCode, body: parsed);
  }

  Future<dynamic> request(
    String path, {
    String method = 'GET',
    Object? jsonBody,
    Map<String, String>? extraHeaders,
    bool skipAuth = false,
    bool retried = false,
    String? idempotencyKey,
  }) async {
    final (:statusCode, :body) = await _exchange(
      path,
      method: method,
      jsonBody: jsonBody,
      extraHeaders: extraHeaders,
      skipAuth: skipAuth,
      idempotencyKey: idempotencyKey,
    );
    if (statusCode >= 200 && statusCode < 300) {
      return body;
    }
    if (statusCode == 401 &&
        !skipAuth &&
        !pathOpenWithoutAuth(method, path) &&
        !retried) {
      try {
        await refreshAccessToken();
        return await request(
          path,
          method: method,
          jsonBody: jsonBody,
          extraHeaders: extraHeaders,
          skipAuth: skipAuth,
          retried: true,
          idempotencyKey: idempotencyKey,
        );
      } catch (_) {
        await tokens.clear();
        onAuthRequired?.call();
      }
    }
    throw parseApiError(statusCode, body);
  }

  static String newIdempotencyKey({Random? random}) {
    const alphabet =
        'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_';
    final rng = random ?? Random.secure();
    final length = 16 + rng.nextInt(49);
    return List.generate(length, (_) => alphabet[rng.nextInt(alphabet.length)]).join();
  }

  Future<void> loginWithIdToken(String idToken) async {
    final body = await request(
      pathAuthGoogle,
      method: 'POST',
      jsonBody: {'id_token': idToken},
      skipAuth: true,
    ) as Map<String, dynamic>;
    tokens.setTokens(
      access: body['access_token'] as String,
      refresh: body['refresh_token'] as String,
    );
    await tokens.persist();
  }

  Future<void> loginWithEmailPassword(String email, String password) async {
    final body = await request(
      pathAuthLogin,
      method: 'POST',
      jsonBody: {'email': email, 'password': password},
      skipAuth: true,
    ) as Map<String, dynamic>;
    tokens.setTokens(
      access: body['access_token'] as String,
      refresh: body['refresh_token'] as String,
    );
    await tokens.persist();
  }

  Future<void> registerWithEmailPassword(String email, String password) async {
    final body = await request(
      pathAuthRegister,
      method: 'POST',
      jsonBody: {'email': email, 'password': password},
      skipAuth: true,
    ) as Map<String, dynamic>;
    tokens.setTokens(
      access: body['access_token'] as String,
      refresh: body['refresh_token'] as String,
    );
    await tokens.persist();
  }

  Future<void> logout() async {
    try {
      final refresh = tokens.refreshToken;
      if (refresh != null && refresh.isNotEmpty) {
        try {
          await request(
            pathAuthLogout,
            method: 'POST',
            jsonBody: {'refresh_token': refresh},
            skipAuth: true,
          );
        } catch (_) {
          // Local session ends even when revoke fails.
        }
      }
    } finally {
      await tokens.clear();
    }
  }

  Future<Map<String, dynamic>> createSession({
    String mode = 'conversation',
    String? scenarioId,
    String? level,
    String? promptId,
    int? durationS,
    String? replaceActive,
  }) async {
    final jsonBody = <String, dynamic>{'mode': mode};
    if (scenarioId != null && scenarioId.isNotEmpty) {
      jsonBody['scenario_id'] = scenarioId;
    }
    if (level != null && level.isNotEmpty) {
      jsonBody['level'] = level;
    }
    if (promptId != null && promptId.isNotEmpty) {
      jsonBody['prompt_id'] = promptId;
    }
    if (durationS != null) {
      jsonBody['duration_s'] = durationS;
    }
    if (replaceActive != null && replaceActive.isNotEmpty) {
      jsonBody['replace_active'] = replaceActive;
    }
    final body = await request(
      pathSessions,
      method: 'POST',
      jsonBody: jsonBody,
      idempotencyKey: newIdempotencyKey(),
    );
    return body as Map<String, dynamic>;
  }

  Future<void> endSession(int sessionId) async {
    final path = fillApiPath(pathSessionsSession_idEnd, {
      'session_id': sessionId.toString(),
    });
    await request(
      path,
      method: 'POST',
      jsonBody: {},
      idempotencyKey: newIdempotencyKey(),
    );
  }

  Future<List<dynamic>> listLexicon({String? status}) async {
    final path = status != null && status.isNotEmpty
        ? '$pathLexicon?status=${Uri.encodeQueryComponent(status)}'
        : pathLexicon;
    final body = await request(path);
    return body as List<dynamic>;
  }

  Future<Map<String, dynamic>> keepLexiconItem(int itemId) async {
    final path = fillApiPath(pathLexiconItem_idKeep, {'item_id': itemId.toString()});
    final body = await request(path, method: 'POST', jsonBody: {});
    return body as Map<String, dynamic>;
  }

  Future<Map<String, dynamic>> skipLexiconItem(int itemId) async {
    final path = fillApiPath(pathLexiconItem_idSkip, {'item_id': itemId.toString()});
    final body = await request(path, method: 'POST', jsonBody: {});
    return body as Map<String, dynamic>;
  }

  Future<List<dynamic>> listScenarios() async {
    final body = await request(pathScenarios);
    return body as List<dynamic>;
  }

  Future<Map<String, dynamic>> getWeeklySummary({String? weekStart}) async {
    final path = weekStart != null && weekStart.isNotEmpty
        ? '$pathSummaryWeek?start=${Uri.encodeQueryComponent(weekStart)}'
        : pathSummaryWeek;
    final body = await request(path);
    return body as Map<String, dynamic>;
  }

  Future<Map<String, dynamic>> fetchWsTicket() async {
    final body = await request(pathAuthWsTicket, method: 'POST', jsonBody: {});
    return body as Map<String, dynamic>;
  }

  Future<Map<String, dynamic>> listSessions({int limit = 50, int offset = 0}) async {
    final path = '$pathSessions?limit=$limit&offset=$offset';
    final body = await request(path);
    return body as Map<String, dynamic>;
  }

  Future<ReviewFetchResult> fetchReview(int sessionId) async {
    final path = fillApiPath(pathSessionsSession_idReview, {
      'session_id': sessionId.toString(),
    });
    Future<({int statusCode, dynamic body})> load({required bool retried}) async {
      final (:statusCode, :body) = await _exchange(path);
      if (statusCode == 401 && !retried) {
        try {
          await refreshAccessToken();
          return load(retried: true);
        } catch (_) {
          await tokens.clear();
          onAuthRequired?.call();
        }
      }
      return (statusCode: statusCode, body: body);
    }

    final (:statusCode, :body) = await load(retried: false);
    if (statusCode == 200) {
      return ReviewFetchResult.ready(body as Map<String, dynamic>);
    }
    if (statusCode == 404 &&
        body is Map &&
        body['error'] is Map &&
        body['error']['code'] == 'REVIEW_NOT_READY') {
      final status = body['status'];
      double? progress;
      final prog = body['progress'];
      if (prog is num) {
        progress = prog.toDouble().clamp(0.0, 1.0);
      }
      int? jobId;
      final rawJobId = body['job_id'];
      if (rawJobId is int) {
        jobId = rawJobId;
      } else if (rawJobId is num) {
        jobId = rawJobId.toInt();
      }
      return ReviewFetchResult.notReady(
        sessionStatus: status is String ? status : null,
        progress: progress,
        jobId: jobId,
      );
    }
    throw parseApiError(statusCode, body);
  }

  Future<Map<String, dynamic>> getJob(int jobId) async {
    final path = fillApiPath(pathJobsJob_id, {'job_id': jobId.toString()});
    final body = await request(path);
    return body as Map<String, dynamic>;
  }

  Future<Map<String, dynamic>> disputeObservation(
    int observationId, {
    required String reason,
    String? note,
  }) async {
    final path = fillApiPath(pathObservationsObservation_idDispute, {
      'observation_id': observationId.toString(),
    });
    final body = await request(
      path,
      method: 'POST',
      jsonBody: {
        'reason': reason,
        if (note != null && note.isNotEmpty) 'note': note,
      },
    );
    return body as Map<String, dynamic>;
  }

  Future<List<int>> fetchTurnAudioBytes(int turnId) async {
    final path = fillApiPath(pathAudioTurn_id, {'turn_id': turnId.toString()});
    final uri = Uri.parse(_restUrl(path));
    final headers = <String, String>{
      'Authorization': 'Bearer ${tokens.accessToken}',
    };
    final response = await _http.get(uri, headers: headers);
    if (response.statusCode != 200) {
      dynamic parsed;
      if (response.body.isNotEmpty) {
        parsed = jsonDecode(response.body);
      }
      throw parseApiError(response.statusCode, parsed);
    }
    final contentType = response.headers['content-type'] ?? '';
    if (contentType.contains('application/json')) {
      final signed = jsonDecode(response.body) as Map<String, dynamic>;
      final url = signed['url'] as String;
      final audioResp = await _http.get(Uri.parse(url));
      if (audioResp.statusCode != 200) {
        throw ApiException(
          status: audioResp.statusCode,
          code: 'HTTP_${audioResp.statusCode}',
          message: 'Could not load audio',
        );
      }
      return audioResp.bodyBytes;
    }
    return response.bodyBytes;
  }

  Future<Map<String, dynamic>> getMe() async {
    final body = await request(pathMe);
    return body as Map<String, dynamic>;
  }

  Future<Map<String, dynamic>> patchMe({
    required String displayEmail,
    required String currentPassword,
  }) async {
    final body = await request(
      pathMe,
      method: 'PATCH',
      jsonBody: {
        'display_email': displayEmail,
        'current_password': currentPassword,
      },
    );
    return body as Map<String, dynamic>;
  }

  Future<void> changePassword({
    required String currentPassword,
    required String newPassword,
  }) async {
    await request(
      pathAuthPassword,
      method: 'POST',
      jsonBody: {
        'current_password': currentPassword,
        'new_password': newPassword,
      },
    );
  }

  Future<Map<String, dynamic>> getProfile() async {
    final body = await request(pathProfile);
    return body as Map<String, dynamic>;
  }

  Future<Map<String, dynamic>> putProfile(Map<String, dynamic> body) async {
    final response = await request(
      pathProfile,
      method: 'PUT',
      jsonBody: body,
    );
    return response as Map<String, dynamic>;
  }

  Future<void> deleteAccount() async {
    await request(pathMe, method: 'DELETE');
    await tokens.clear();
  }

  Future<Map<String, dynamic>> getPlanToday() async {
    final body = await request(pathPlanToday);
    return body as Map<String, dynamic>;
  }

  Future<Map<String, dynamic>> acceptPlanItem(int itemId) async {
    final path = fillApiPath(pathPlanItemsItem_idAccept, {
      'item_id': itemId.toString(),
    });
    final body = await request(path, method: 'POST', jsonBody: {});
    return body as Map<String, dynamic>;
  }

  Future<Map<String, dynamic>> skipPlanItem(int itemId) async {
    final path = fillApiPath(pathPlanItemsItem_idSkip, {
      'item_id': itemId.toString(),
    });
    final body = await request(path, method: 'POST', jsonBody: {});
    return body as Map<String, dynamic>;
  }

  Future<List<dynamic>> getLearnerMastery() async {
    final body = await request(pathLearnerMastery);
    return body as List<dynamic>;
  }

  Future<Map<String, dynamic>> getLearnerMetrics({String range = '30d'}) async {
    final path = '$pathLearnerMetrics?range=${Uri.encodeQueryComponent(range)}';
    final body = await request(path);
    return body as Map<String, dynamic>;
  }

  Future<Map<String, dynamic>> createPracticeRun({
    String? conceptId,
    int? lexiconItemId,
    int? sourceObservationId,
    int? recommendationId,
    String? replaceActive,
  }) async {
    final jsonBody = <String, dynamic>{
      if (conceptId != null && conceptId.isNotEmpty) 'concept_id': conceptId,
      if (lexiconItemId != null) 'lexicon_item_id': lexiconItemId,
      if (sourceObservationId != null) 'source_observation_id': sourceObservationId,
      if (recommendationId != null) 'recommendation_id': recommendationId,
      if (replaceActive != null && replaceActive.isNotEmpty) 'replace_active': replaceActive,
    };
    final body = await request(
      pathPracticeRuns,
      method: 'POST',
      jsonBody: jsonBody,
      idempotencyKey: newIdempotencyKey(),
    );
    return body as Map<String, dynamic>;
  }

  Future<Map<String, dynamic>> getPracticeRun(int runId) async {
    final path = fillApiPath(pathPracticeRunsRun_id, {'run_id': runId.toString()});
    final body = await request(path);
    return body as Map<String, dynamic>;
  }

  Future<Map<String, dynamic>> getPracticeNext(int runId) async {
    final path = fillApiPath(pathPracticeRunsRun_idNext, {'run_id': runId.toString()});
    final body = await request(path);
    return body as Map<String, dynamic>;
  }

  Future<Map<String, dynamic>> advancePracticeRun(
    int runId,
    String action,
  ) async {
    final path = fillApiPath(pathPracticeRunsRun_idAdvance, {'run_id': runId.toString()});
    final body = await request(path, method: 'POST', jsonBody: {'action': action});
    return body as Map<String, dynamic>;
  }

  Future<Map<String, dynamic>> submitPracticeAttempt(
    int runId,
    int itemId,
    String answer,
  ) async {
    final path = fillApiPath(pathPracticeRunsRun_idAttempts, {'run_id': runId.toString()});
    final body = await request(
      path,
      method: 'POST',
      jsonBody: {'item_id': itemId, 'answer': answer},
    );
    return body as Map<String, dynamic>;
  }

  Future<Map<String, dynamic>> submitPracticeAttemptAudio(
    int runId,
    int itemId,
    List<int> wavBytes,
  ) async {
    final path = fillApiPath(pathPracticeRunsRun_idAttempts, {'run_id': runId.toString()});
    final body = await _postMultipart(
      path,
      fields: {'item_id': itemId.toString()},
      fileField: 'audio',
      fileName: 'practice.wav',
      fileContentType: 'audio/wav',
      fileBytes: wavBytes,
    );
    return body as Map<String, dynamic>;
  }

  Future<dynamic> _postMultipart(
    String path, {
    required Map<String, String> fields,
    required String fileField,
    required String fileName,
    required String fileContentType,
    required List<int> fileBytes,
    bool retried = false,
  }) async {
    final hasBase = (_baseUrl ?? ApiConfig.base).isNotEmpty;
    if (!hasBase) {
      throw ApiException(
        status: 0,
        code: 'NO_API_BASE',
        message: 'API_BASE is not configured',
      );
    }
    final boundary = '----EnglishCoach${_newMultipartBoundarySuffix()}';
    final bodyBytes = _buildMultipartBody(
      boundary: boundary,
      fields: fields,
      fileField: fileField,
      fileName: fileName,
      fileContentType: fileContentType,
      fileBytes: fileBytes,
    );
    final headers = <String, String>{
      'Accept': 'application/json',
      'Content-Type': 'multipart/form-data; boundary=$boundary',
    };
    final access = tokens.accessToken;
    if (access == null || access.isEmpty) {
      throw ApiException(status: 401, code: 'UNAUTHORIZED', message: 'Not signed in');
    }
    headers['Authorization'] = 'Bearer $access';

    final uri = Uri.parse(_restUrl(path));
    final response = await _http.post(uri, headers: headers, body: bodyBytes);
    dynamic parsed;
    if (response.body.isNotEmpty) {
      try {
        parsed = jsonDecode(response.body);
      } catch (_) {
        parsed = response.body;
      }
    }
    if (response.statusCode >= 200 && response.statusCode < 300) {
      return parsed;
    }
    if (response.statusCode == 401 && !retried) {
      try {
        await refreshAccessToken();
        return await _postMultipart(
          path,
          fields: fields,
          fileField: fileField,
          fileName: fileName,
          fileContentType: fileContentType,
          fileBytes: fileBytes,
          retried: true,
        );
      } catch (_) {
        await tokens.clear();
        onAuthRequired?.call();
      }
    }
    throw parseApiError(response.statusCode, parsed);
  }

  static String _newMultipartBoundarySuffix() {
    const alphabet = 'abcdefghijklmnopqrstuvwxyz0123456789';
    final rng = Random.secure();
    return List.generate(16, (_) => alphabet[rng.nextInt(alphabet.length)]).join();
  }

  static List<int> _buildMultipartBody({
    required String boundary,
    required Map<String, String> fields,
    required String fileField,
    required String fileName,
    required String fileContentType,
    required List<int> fileBytes,
  }) {
    const crlf = '\r\n';
    final body = <int>[];
    void writeString(String s) => body.addAll(utf8.encode(s));

    for (final entry in fields.entries) {
      writeString('--$boundary$crlf');
      writeString('Content-Disposition: form-data; name="${entry.key}"$crlf');
      writeString('$crlf');
      writeString('${entry.value}$crlf');
    }
    writeString('--$boundary$crlf');
    writeString(
      'Content-Disposition: form-data; name="$fileField"; filename="$fileName"$crlf',
    );
    writeString('Content-Type: $fileContentType$crlf');
    writeString('$crlf');
    body.addAll(fileBytes);
    writeString('$crlf--$boundary--$crlf');
    return body;
  }

  Future<void> endPracticeRun(int runId) async {
    final path = fillApiPath(pathPracticeRunsRun_idEnd, {'run_id': runId.toString()});
    await request(path, method: 'POST', jsonBody: {});
  }
}

class ReviewFetchResult {
  ReviewFetchResult._({
    required this.state,
    this.review,
    this.sessionStatus,
    this.progress,
    this.jobId,
  });

  factory ReviewFetchResult.ready(Map<String, dynamic> review) {
    return ReviewFetchResult._(state: 'ready', review: review);
  }

  factory ReviewFetchResult.notReady({
    String? sessionStatus,
    double? progress,
    int? jobId,
  }) {
    return ReviewFetchResult._(
      state: 'not_ready',
      sessionStatus: sessionStatus,
      progress: progress,
      jobId: jobId,
    );
  }

  final String state;
  final Map<String, dynamic>? review;
  final String? sessionStatus;
  final double? progress;
  final int? jobId;
}

List<String> wsProtocols(String ticket) {
  return ['coach.v1', 'coach.token.$ticket'];
}