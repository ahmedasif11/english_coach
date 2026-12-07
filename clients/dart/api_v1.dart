// Generated from contracts/openapi.v1.json — do not edit.

const String pathAudioTurn_id = '/api/v1/audio/{turn_id}';
const String pathAudioTurn_idFile = '/api/v1/audio/{turn_id}/file';
const String pathAuthGoogle = '/api/v1/auth/google';
const String pathAuthLogout = '/api/v1/auth/logout';
const String pathAuthRefresh = '/api/v1/auth/refresh';
const String pathAuthWs-ticket = '/api/v1/auth/ws-ticket';
const String pathData = '/api/v1/data';
const String pathExport = '/api/v1/export';
const String pathHealth = '/api/v1/health';
const String pathHealthReady = '/api/v1/health/ready';
const String pathJobsJob_id = '/api/v1/jobs/{job_id}';
const String pathMe = '/api/v1/me';
const String pathMeta = '/api/v1/meta';
const String pathObservationsObservation_idDispute = '/api/v1/observations/{observation_id}/dispute';
const String pathProfile = '/api/v1/profile';
const String pathProfileFacts = '/api/v1/profile/facts';
const String pathProfileFactsFact_id = '/api/v1/profile/facts/{fact_id}';
const String pathSessions = '/api/v1/sessions';
const String pathSessionsSession_id = '/api/v1/sessions/{session_id}';
const String pathSessionsSession_idEnd = '/api/v1/sessions/{session_id}/end';
const String pathSessionsSession_idReview = '/api/v1/sessions/{session_id}/review';
const String pathSessionsSession_idTurns = '/api/v1/sessions/{session_id}/turns';

class HTTPValidationError {
  final List<ValidationError> detail;
  const HTTPValidationError({List<ValidationError> detail});
}

class HealthReadyResponse {
  final required bool ready;
  final dynamic reason;
  const HealthReadyResponse({required bool ready, dynamic reason});
}

class HealthResponse {
  final required Map<String, dynamic> jobs;
  final required Map<String, dynamic> models;
  final required String profile;
  final required Map<String, dynamic> providers;
  final required String status;
  final required String version;
  const HealthResponse({required Map<String, dynamic> jobs, required Map<String, dynamic> models, required String profile, required Map<String, dynamic> providers, required String status, required String version});
}

class JobView {
  final required int attempts;
  final dynamic created_at;
  final dynamic error;
  final dynamic finished_at;
  final required int id;
  final Map<String, dynamic> payload;
  final dynamic started_at;
  final required String status;
  final required String type;
  const JobView({required int attempts, dynamic created_at, dynamic error, dynamic finished_at, required int id, Map<String, dynamic> payload, dynamic started_at, required String status, required String type});
}

class MetaResponse {
  final List<String> audio_in;
  final List<String> audio_out;
  final MetaFeatures features;
  final String min_client_version;
  final int protocol;
  final required List<String> voices;
  const MetaResponse({List<String> audio_in, List<String> audio_out, MetaFeatures features, String min_client_version, int protocol, required List<String> voices});
}

class ObservationDisputeResponse {
  final required int dispute_id;
  final required int observation_id;
  final String status;
  const ObservationDisputeResponse({required int dispute_id, required int observation_id, String status});
}

class ProfileFactListResponse {
  final required List<ProfileFactResponse> facts;
  const ProfileFactListResponse({required List<ProfileFactResponse> facts});
}

class ProfileFactResponse {
  final required double confidence;
  final required int id;
  final required String key;
  final required bool pinned;
  final dynamic source_turn_id;
  final required String updated_at;
  final required String value;
  const ProfileFactResponse({required double confidence, required int id, required String key, required bool pinned, dynamic source_turn_id, required String updated_at, required String value});
}

class ProfileResponse {
  final dynamic available_min_per_day;
  final dynamic display_name;
  final List<String> goals;
  final List<String> interests;
  final dynamic l1;
  final dynamic level_estimate;
  final dynamic self_level;
  final Map<String, dynamic> settings;
  final dynamic target_accent;
  final dynamic updated_at;
  const ProfileResponse({dynamic available_min_per_day, dynamic display_name, List<String> goals, List<String> interests, dynamic l1, dynamic level_estimate, dynamic self_level, Map<String, dynamic> settings, dynamic target_accent, dynamic updated_at});
}

class SessionCreatedResponse {
  final required int id;
  final required String ws_url;
  const SessionCreatedResponse({required int id, required String ws_url});
}

class SessionEndResponse {
  final required int job_id;
  final required int session_id;
  final required String status;
  const SessionEndResponse({required int job_id, required int session_id, required String status});
}

class SessionListResponse {
  final required int limit;
  final required int offset;
  final required List<SessionSummary> sessions;
  const SessionListResponse({required int limit, required int offset, required List<SessionSummary> sessions});
}

class SessionSummary {
  final dynamic concept_id;
  final dynamic ended_at;
  final required int id;
  final dynamic mode;
  final dynamic scenario;
  final dynamic started_at;
  final dynamic status;
  const SessionSummary({dynamic concept_id, dynamic ended_at, required int id, dynamic mode, dynamic scenario, dynamic started_at, dynamic status});
}

class TokenResponse {
  final required String access_token;
  final required int expires_in;
  final required String refresh_token;
  final String token_type;
  const TokenResponse({required String access_token, required int expires_in, required String refresh_token, String token_type});
}

class TurnUploadResponse {
  final required String audio_path;
  final required int duration_ms;
  final required int id;
  final required int idx;
  const TurnUploadResponse({required String audio_path, required int duration_ms, required int id, required int idx});
}

class WsTicketResponse {
  final required int expires_in;
  final required String ticket;
  const WsTicketResponse({required int expires_in, required String ticket});
}
