// Generated from contracts/openapi.v1.json — do not edit.

const String pathAudioTurn_id = '/api/v1/audio/{turn_id}';
const String pathAudioTurn_idFile = '/api/v1/audio/{turn_id}/file';
const String pathAuthGoogle = '/api/v1/auth/google';
const String pathAuthLogin = '/api/v1/auth/login';
const String pathAuthLogout = '/api/v1/auth/logout';
const String pathAuthPassword = '/api/v1/auth/password';
const String pathAuthRefresh = '/api/v1/auth/refresh';
const String pathAuthRegister = '/api/v1/auth/register';
const String pathAuthWsTicket = '/api/v1/auth/ws-ticket';
const String pathData = '/api/v1/data';
const String pathExport = '/api/v1/export';
const String pathHealth = '/api/v1/health';
const String pathHealthReady = '/api/v1/health/ready';
const String pathJobsJob_id = '/api/v1/jobs/{job_id}';
const String pathLearnerConceptsConcept_id = '/api/v1/learner/concepts/{concept_id}';
const String pathLearnerMastery = '/api/v1/learner/mastery';
const String pathLearnerMetrics = '/api/v1/learner/metrics';
const String pathLexicon = '/api/v1/lexicon';
const String pathLexiconItem_idKeep = '/api/v1/lexicon/{item_id}/keep';
const String pathLexiconItem_idSkip = '/api/v1/lexicon/{item_id}/skip';
const String pathMe = '/api/v1/me';
const String pathMeUsage = '/api/v1/me/usage';
const String pathMeta = '/api/v1/meta';
const String pathObservationsObservation_idDispute = '/api/v1/observations/{observation_id}/dispute';
const String pathPlanItemsItem_idAccept = '/api/v1/plan/items/{item_id}/accept';
const String pathPlanItemsItem_idSkip = '/api/v1/plan/items/{item_id}/skip';
const String pathPlanToday = '/api/v1/plan/today';
const String pathPracticeConcepts = '/api/v1/practice/concepts';
const String pathPracticeConceptsConcept_idCard = '/api/v1/practice/concepts/{concept_id}/card';
const String pathPracticeRuns = '/api/v1/practice/runs';
const String pathPracticeRunsRun_id = '/api/v1/practice/runs/{run_id}';
const String pathPracticeRunsRun_idAdvance = '/api/v1/practice/runs/{run_id}/advance';
const String pathPracticeRunsRun_idAttempts = '/api/v1/practice/runs/{run_id}/attempts';
const String pathPracticeRunsRun_idEnd = '/api/v1/practice/runs/{run_id}/end';
const String pathPracticeRunsRun_idNext = '/api/v1/practice/runs/{run_id}/next';
const String pathProfile = '/api/v1/profile';
const String pathProfileFacts = '/api/v1/profile/facts';
const String pathProfileFactsFact_id = '/api/v1/profile/facts/{fact_id}';
const String pathScenarios = '/api/v1/scenarios';
const String pathSessions = '/api/v1/sessions';
const String pathSessionsSession_id = '/api/v1/sessions/{session_id}';
const String pathSessionsSession_idAbandon = '/api/v1/sessions/{session_id}/abandon';
const String pathSessionsSession_idEnd = '/api/v1/sessions/{session_id}/end';
const String pathSessionsSession_idReview = '/api/v1/sessions/{session_id}/review';
const String pathSessionsSession_idTurns = '/api/v1/sessions/{session_id}/turns';
const String pathSummaryWeek = '/api/v1/summary/week';

class LearnerConceptQuote {
  final dynamic date;
  final dynamic kind;
  final dynamic source;
  final dynamic status;
  final String text;
  const LearnerConceptQuote({this.date, this.kind, this.source, this.status, required this.text});
}

class LearnerMetricsDay {
  final String date;
  final double errors_per_100w;
  final double minutes;
  final int words;
  const LearnerMetricsDay({required this.date, required this.errors_per_100w, required this.minutes, required this.words});
}

class MetaFeatures {
  final bool? practice;
  final bool? pronunciation;
  const MetaFeatures({this.practice, this.pronunciation});
}

class PlanItemView {
  final String activity;
  final dynamic concept_id;
  final int est_min;
  final int id;
  final dynamic lexicon_item_id;
  final PlanReasonView reason;
  final String status;
  final String title;
  const PlanItemView({required this.activity, this.concept_id, required this.est_min, required this.id, this.lexicon_item_id, required this.reason, required this.status, required this.title});
}

class PlanReasonView {
  final dynamic date;
  final dynamic observation_id;
  final dynamic quote;
  final String text;
  const PlanReasonView({this.date, this.observation_id, this.quote, required this.text});
}

class PracticeRunProgress {
  final int done;
  final int total;
  const PracticeRunProgress({required this.done, required this.total});
}

class ProfileFactResponse {
  final double confidence;
  final int id;
  final String key;
  final bool pinned;
  final dynamic source_turn_id;
  final String updated_at;
  final String value;
  const ProfileFactResponse({required this.confidence, required this.id, required this.key, required this.pinned, this.source_turn_id, required this.updated_at, required this.value});
}

class SessionSummary {
  final dynamic concept_id;
  final dynamic ended_at;
  final int id;
  final dynamic mode;
  final dynamic scenario;
  final dynamic scenario_id;
  final dynamic started_at;
  final dynamic status;
  final dynamic topic_id;
  const SessionSummary({this.concept_id, this.ended_at, required this.id, this.mode, this.scenario, this.scenario_id, this.started_at, this.status, this.topic_id});
}

class ValidationError {
  final Map<String, dynamic>? ctx;
  final dynamic input;
  final List<dynamic> loc;
  final String msg;
  final String type;
  const ValidationError({this.ctx, this.input, required this.loc, required this.msg, required this.type});
}

class WeeklyGrammarStateChange {
  final String concept_id;
  final dynamic from_state;
  final String rule;
  final dynamic to_state;
  const WeeklyGrammarStateChange({required this.concept_id, this.from_state, required this.rule, this.to_state});
}

class WeeklyLexiconCount {
  final int count;
  final List<String>? lemmas;
  const WeeklyLexiconCount({required this.count, this.lemmas});
}

class WeeklySummaryFacts {
  final List<WeeklyGrammarStateChange>? grammar_state_changes;
  final WeeklyLexiconCount lexicon_established;
  final WeeklyLexiconCount lexicon_kept;
  final double minutes;
  final dynamic next_focus;
  final int sessions;
  final dynamic top_grammar_category;
  final int words;
  const WeeklySummaryFacts({this.grammar_state_changes, required this.lexicon_established, required this.lexicon_kept, required this.minutes, this.next_focus, required this.sessions, this.top_grammar_category, required this.words});
}
