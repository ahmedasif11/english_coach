import 'package:flutter/material.dart';

import '../api/api_errors.dart';
import '../app_state.dart';
import '../theme/app_theme.dart';
import '../theme/tokens.dart';
import '../widgets/state_view.dart';
import 'practice_screen.dart';

class ReviewScreen extends StatefulWidget {
  const ReviewScreen({
    super.key,
    required this.appState,
    this.initialSessionId,
    this.embedded = false,
  });

  final AppState appState;
  final int? initialSessionId;
  final bool embedded;

  @override
  State<ReviewScreen> createState() => _ReviewScreenState();
}

class _ReviewScreenState extends State<ReviewScreen> {
  bool _loading = true;
  String? _error;
  VoidCallback? _onRetry;
  int? _analysisPercent;
  bool _analyzing = false;
  Map<String, dynamic>? _review;
  final Set<int> _dismissedLexiconIds = {};
  int? _lexiconBusyId;
  String? _lexiconActionError;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    setState(() {
      _loading = true;
      _error = null;
      _onRetry = _load;
      _analysisPercent = null;
      _analyzing = false;
    });
    try {
      int? sid = widget.initialSessionId;
      if (sid == null) {
        final list = await widget.appState.api.listSessions(limit: 1);
        final sessions = list['sessions'] as List<dynamic>? ?? [];
        if (sessions.isEmpty) {
          setState(() {
            _loading = false;
            _error = 'No sessions yet.';
          });
          return;
        }
        sid = (sessions.first as Map)['id'] as int;
      }
      while (mounted) {
        final result = await widget.appState.api.fetchReview(sid);
        if (result.state == 'ready') {
          setState(() {
            _review = result.review;
            _loading = false;
            _analysisPercent = null;
          });
          return;
        }
        final status = result.sessionStatus;
        if (status == 'failed' || status == 'cancelled') {
          setState(() {
            _loading = false;
            _error = 'Review job $status.';
            _onRetry = _load;
          });
          return;
        }
        if (status == 'active' || status == 'ended') {
          setState(() {
            _loading = false;
            _error = 'No review for this session';
            _onRetry = null;
          });
          return;
        }
        final pct = result.progress != null
            ? (result.progress! * 100).round().clamp(0, 100)
            : null;
        setState(() {
          _loading = true;
          _analysisPercent = pct;
          _analyzing = status == 'analyzing';
        });
        await Future<void>.delayed(const Duration(seconds: 2));
      }
    } catch (e) {
      if (e is ApiException && e.code == 'NOT_FOUND') {
        setState(() {
          _loading = false;
          _error = 'This report was deleted or doesn\'t exist';
          _onRetry = null;
        });
        return;
      }
      setState(() {
        _loading = false;
        _error = e is ApiException ? e.message : e.toString();
        _onRetry = _load;
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    final content = _review?['content'];
    final reviewV1 = content is Map<String, dynamic> ? content : null;
    final summary = reviewV1?['summary'];
    String summaryText = '';
    if (summary is Map && summary['text'] is String) {
      summaryText = summary['text'] as String;
    }

    return Scaffold(
      appBar: AppBar(
        title: const Text('Review'),
        automaticallyImplyLeading: !widget.embedded || Navigator.of(context).canPop(),
      ),
      body: StudioContent(
        child: _loading
            ? _ReviewPreparingView(percent: _analysisPercent, analyzing: _analyzing)
            : _error != null
                ? StateView.error(errorMessage: _error, onRetry: _onRetry)
                : ListView(
                    children: [
                      if (summaryText.isNotEmpty) ...[
                        Padding(
                          padding: const EdgeInsets.only(bottom: AppSpacing.space24),
                          child: Text(
                            summaryText,
                            style: TextStyle(
                              fontSize: AppTypography.bodySize,
                              fontWeight: AppTypography.bodyWeight,
                              color: AppColors.ink,
                              height: 1.55,
                            ),
                          ),
                        ),
                      ],
                      ..._focusWidgets(reviewV1),
                      ..._positivesSection(reviewV1),
                      ..._lexiconSection(reviewV1),
                      if (_lexiconActionError != null)
                        Padding(
                          padding: const EdgeInsets.only(bottom: AppSpacing.space16),
                          child: StateView.error(errorMessage: _lexiconActionError),
                        ),
                      ..._scenarioGoalsSection(reviewV1),
                      ..._markersSection(reviewV1),
                      ..._retellSection(reviewV1),
                      const SizedBox(height: AppSpacing.space24),
                    ],
                  ),
      ),
    );
  }

  List<Widget> _focusWidgets(Map<String, dynamic>? reviewV1) {
    final focus = reviewV1?['focus'];
    if (focus is! List || focus.isEmpty) {
      return [];
    }
    final out = <Widget>[
      const SectionLabel('Focus'),
      const SizedBox(height: AppSpacing.space4),
    ];
    var shown = 0;
    for (final item in focus) {
      if (shown >= 3) {
        break;
      }
      if (item is! Map) {
        continue;
      }
      shown++;
      out.add(
        Padding(
          padding: const EdgeInsets.only(bottom: AppSpacing.space16),
          child: _FocusCard(
            item: item,
            onPractise: (conceptId, observationId) {
              Navigator.of(context).push(
                MaterialPageRoute<void>(
                  builder: (_) => PracticeScreen(
                    appState: widget.appState,
                    conceptId: conceptId,
                    observationId: observationId,
                  ),
                ),
              );
            },
            onDispute: _dispute,
          ),
        ),
      );
    }
    out.add(const SizedBox(height: AppSpacing.space8));
    return out;
  }

  List<Widget> _positivesSection(Map<String, dynamic>? reviewV1) {
    final positives = reviewV1?['positives'];
    if (positives is! List || positives.isEmpty) {
      return [];
    }
    final items = positives.whereType<Map>().where((p) => p['text'] is String).toList();
    if (items.isEmpty) {
      return [];
    }
    return [
      const SectionLabel('Positives'),
      ConsolePanel(
        accentColor: StatusColors.positive,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            for (final p in items) ...[
              Row(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  const Icon(
                    Icons.favorite_border,
                    size: 18,
                    color: StatusColors.positive,
                    semanticLabel: 'Positive',
                  ),
                  const SizedBox(width: AppSpacing.space8),
                  Expanded(
                    child: Text(
                      p['text'] as String,
                      style: TextStyle(
                        fontSize: AppTypography.bodySize,
                        color: AppColors.ink,
                        height: AppTypography.lineHeight,
                      ),
                    ),
                  ),
                ],
              ),
              if (p != items.last) const SizedBox(height: AppSpacing.space12),
            ],
          ],
        ),
      ),
      const SizedBox(height: AppSpacing.space16),
    ];
  }

  Future<void> _keepLexicon(int itemId) async {
    setState(() {
      _lexiconBusyId = itemId;
      _lexiconActionError = null;
    });
    try {
      await widget.appState.api.keepLexiconItem(itemId);
      if (mounted) {
        setState(() => _dismissedLexiconIds.add(itemId));
      }
    } catch (e) {
      if (mounted) {
        setState(() {
          _lexiconActionError =
              e is ApiException ? e.message : 'Could not keep word.';
        });
      }
    } finally {
      if (mounted) {
        setState(() => _lexiconBusyId = null);
      }
    }
  }

  Future<void> _skipLexicon(int itemId) async {
    setState(() {
      _lexiconBusyId = itemId;
      _lexiconActionError = null;
    });
    try {
      await widget.appState.api.skipLexiconItem(itemId);
      if (mounted) {
        setState(() => _dismissedLexiconIds.add(itemId));
      }
    } catch (e) {
      if (mounted) {
        setState(() {
          _lexiconActionError =
              e is ApiException ? e.message : 'Could not skip word.';
        });
      }
    } finally {
      if (mounted) {
        setState(() => _lexiconBusyId = null);
      }
    }
  }

  List<Widget> _lexiconSection(Map<String, dynamic>? reviewV1) {
    final candidates = reviewV1?['lexicon_candidates'];
    if (candidates is! List || candidates.isEmpty) {
      return [];
    }
    final visible = candidates.whereType<Map>().where((c) {
      final id = (c['id'] as num?)?.toInt();
      return id == null || !_dismissedLexiconIds.contains(id);
    }).toList();
    if (visible.isEmpty) {
      return [];
    }
    const compact = Size(88, 44);
    return [
      const SectionLabel('Words to keep'),
      ...visible.map((c) {
        final id = (c['id'] as num?)?.toInt();
        final lemma = c['lemma']?.toString() ?? '';
        final source = c['source']?.toString();
        final band = c['cefr_band']?.toString();
        final zipf = c['zipf'];
        final busy = id != null && _lexiconBusyId == id;
        final meta = <String>[
          if (source != null && source.isNotEmpty) source,
          if (band != null && band.isNotEmpty) band,
          if (zipf is num) 'zipf ${zipf.toStringAsFixed(1)}',
        ].join(' · ');
        return Padding(
          padding: const EdgeInsets.only(bottom: AppSpacing.space8),
          child: ConsolePanel(
            padding: const EdgeInsets.symmetric(
              horizontal: AppSpacing.space16,
              vertical: AppSpacing.space12,
            ),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  lemma,
                  style: TextStyle(
                    fontSize: AppTypography.bodySize,
                    fontWeight: AppTypography.labelWeight,
                    color: AppColors.ink,
                  ),
                ),
                if (meta.isNotEmpty)
                  Padding(
                    padding: const EdgeInsets.only(top: AppSpacing.space4),
                    child: Text(
                      meta,
                      style: TextStyle(
                        fontSize: AppTypography.captionSize,
                        color: AppColors.inkMuted,
                        height: AppTypography.lineHeight,
                      ),
                    ),
                  ),
                if (id != null) ...[
                  const SizedBox(height: AppSpacing.space12),
                  Row(
                    children: [
                      FilledButton(
                        style: FilledButton.styleFrom(minimumSize: compact),
                        onPressed: busy ? null : () => _keepLexicon(id),
                        child: Text(busy ? 'Working…' : 'Keep'),
                      ),
                      const SizedBox(width: AppSpacing.space8),
                      OutlinedButton(
                        style: OutlinedButton.styleFrom(minimumSize: compact),
                        onPressed: busy ? null : () => _skipLexicon(id),
                        child: const Text('Skip'),
                      ),
                    ],
                  ),
                ],
              ],
            ),
          ),
        );
      }),
      const SizedBox(height: AppSpacing.space8),
    ];
  }

  List<Widget> _scenarioGoalsSection(Map<String, dynamic>? reviewV1) {
    final goals = reviewV1?['scenario_goals'];
    if (goals is! List || goals.isEmpty) {
      return [];
    }
    final goalMaps = goals.whereType<Map>().toList();
    return [
      const SectionLabel('Scenario goals'),
      ConsolePanel(
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            for (var i = 0; i < goalMaps.length; i++) ...[
              _GoalMarkerRow(
                met: goalMaps[i]['met'] == true,
                label: goalMaps[i]['id']?.toString() ?? '',
                quote: goalMaps[i]['quote']?.toString(),
              ),
              if (i < goalMaps.length - 1)
                const Padding(
                  padding: EdgeInsets.symmetric(vertical: AppSpacing.space12),
                  child: Divider(height: 1),
                ),
            ],
          ],
        ),
      ),
      const SizedBox(height: AppSpacing.space16),
    ];
  }

  List<Widget> _markersSection(Map<String, dynamic>? reviewV1) {
    final markers = reviewV1?['markers'];
    if (markers is! List || markers.isEmpty) {
      return [];
    }
    final markerMaps = markers.whereType<Map>().toList();
    return [
      const SectionLabel('Talk markers'),
      ConsolePanel(
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            for (var i = 0; i < markerMaps.length; i++) ...[
              _GoalMarkerRow(
                met: markerMaps[i]['present'] == true,
                label: markerMaps[i]['id']?.toString() ?? '',
                quote: markerMaps[i]['quote']?.toString(),
                metLabel: 'Present',
                notMetLabel: 'Not used',
              ),
              if (i < markerMaps.length - 1)
                const Padding(
                  padding: EdgeInsets.symmetric(vertical: AppSpacing.space12),
                  child: Divider(height: 1),
                ),
            ],
          ],
        ),
      ),
      const SizedBox(height: AppSpacing.space16),
    ];
  }

  List<Widget> _retellSection(Map<String, dynamic>? reviewV1) {
    final retell = reviewV1?['retell_delta'];
    if (retell is! Map) {
      return [];
    }
    final hasWord = retell['word_count'] != null;
    final hasFillers = retell['fillers_per_100'] != null;
    final gained = retell['markers_gained'];
    final hasGained = gained is List && gained.isNotEmpty;
    if (!hasWord && !hasFillers && !hasGained) {
      return [];
    }
    return [
      const SectionLabel('Retell change'),
      ConsolePanel(
        accentColor: StatusColors.info,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            if (hasWord)
              Text(
                'Word count change: ${retell['word_count']}',
                style: TextStyle(
                  fontSize: AppTypography.labelSize,
                  color: AppColors.ink,
                ),
              ),
            if (hasFillers) ...[
              if (hasWord) const SizedBox(height: AppSpacing.space8),
              Text(
                'Fillers per 100 words change: ${retell['fillers_per_100']}',
                style: TextStyle(
                  fontSize: AppTypography.labelSize,
                  color: AppColors.ink,
                ),
              ),
            ],
            if (gained is List) ...[
              if (hasWord || hasFillers) const SizedBox(height: AppSpacing.space8),
              Text(
                'Markers gained: ${gained.isEmpty ? 'none' : gained.map((e) => e.toString()).join(', ')}',
                style: TextStyle(
                  fontSize: AppTypography.labelSize,
                  color: AppColors.ink,
                ),
              ),
            ],
          ],
        ),
      ),
      const SizedBox(height: AppSpacing.space16),
    ];
  }

  Future<void> _dispute(int observationId) async {
    final result = await showModalBottomSheet<({String reason, String? note})>(
      context: context,
      isScrollControlled: true,
      backgroundColor: AppColors.surface,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(AppRadius.radiusLg)),
      ),
      builder: (ctx) => _DisputeSheet(observationId: observationId),
    );
    if (result == null || !mounted) {
      return;
    }
    try {
      await widget.appState.api.disputeObservation(
        observationId,
        reason: result.reason,
        note: result.note,
      );
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(content: Text('Dispute recorded')),
        );
      }
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text(e is ApiException ? e.message : e.toString())),
        );
      }
    }
  }
}

class _ReviewPreparingView extends StatelessWidget {
  const _ReviewPreparingView({this.percent, this.analyzing = false});

  final int? percent;
  final bool analyzing;

  @override
  Widget build(BuildContext context) {
    final value = percent != null ? percent!.clamp(0, 100) / 100.0 : null;
    final showAnalyzing = analyzing;
    return ConsolePanel(
      accentColor: StatusColors.info,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Row(
            children: [
              const Icon(Icons.hourglass_top_outlined, color: StatusColors.info, size: 20),
              const SizedBox(width: AppSpacing.space8),
              Text(
                showAnalyzing ? 'ANALYSING' : 'PREPARING',
                style: TextStyle(
                  fontSize: AppTypography.captionSize,
                  fontWeight: FontWeight.w600,
                  letterSpacing: 0.6,
                  color: AppColors.inkMuted,
                ),
              ),
            ],
          ),
          const SizedBox(height: AppSpacing.space12),
          Text(
            showAnalyzing
                ? 'Analysing…'
                : 'Your review is being prepared.',
            style: TextStyle(
              fontSize: AppTypography.bodySize,
              color: AppColors.ink,
              height: AppTypography.lineHeight,
            ),
          ),
          if (showAnalyzing) ...[
            const SizedBox(height: AppSpacing.space8),
            Text(
              'This takes a few minutes. Stay here — we will open the review when it is ready.',
              style: TextStyle(
                fontSize: AppTypography.captionSize,
                color: AppColors.inkMuted,
                height: AppTypography.lineHeight,
              ),
            ),
          ],
          const SizedBox(height: AppSpacing.space16),
          if (value != null)
            LinearProgressIndicator(
              value: value,
              minHeight: 2,
              backgroundColor: AppColors.hairline,
              color: AppColors.accent,
            )
          else
            const LinearProgressIndicator(
              minHeight: 2,
              backgroundColor: AppColors.hairline,
              color: AppColors.accent,
            ),
          if (percent != null) ...[
            const SizedBox(height: AppSpacing.space8),
            Text(
              '${percent!.clamp(0, 100)}%',
              style: TextStyle(
                fontSize: AppTypography.captionSize,
                color: AppColors.inkMuted,
              ),
              textAlign: TextAlign.end,
            ),
          ],
        ],
      ),
    );
  }
}

class _FocusCard extends StatelessWidget {
  const _FocusCard({
    required this.item,
    required this.onPractise,
    required this.onDispute,
  });

  final Map item;
  final void Function(String conceptId, int? observationId) onPractise;
  final Future<void> Function(int observationId) onDispute;

  @override
  Widget build(BuildContext context) {
    final rank = item['rank'];
    final conceptTitle = item['concept_title']?.toString();
    final label = item['label']?.toString();
    final why = item['why']?.toString();
    final count = item['count'];
    final personal = item['personal_item'] == true;
    final practise = item['practise'];
    final examples = item['examples'];

    return ConsolePanel(
      accentColor: AppColors.accent,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              if (rank is int) ...[
                Container(
                  padding: const EdgeInsets.symmetric(
                    horizontal: AppSpacing.space8,
                    vertical: AppSpacing.space4,
                  ),
                  decoration: BoxDecoration(
                    color: AppColors.surfaceRaised,
                    borderRadius: BorderRadius.circular(AppRadius.radiusSm),
                  ),
                  child: Text(
                    '#$rank',
                    style: TextStyle(
                      fontSize: AppTypography.captionSize,
                      fontWeight: AppTypography.labelWeight,
                      color: AppColors.inkMuted,
                    ),
                  ),
                ),
                const SizedBox(width: AppSpacing.space8),
              ],
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    if (conceptTitle != null && conceptTitle.isNotEmpty)
                      Text(
                        conceptTitle,
                        style: TextStyle(
                          fontSize: AppTypography.labelSize,
                          fontWeight: AppTypography.labelWeight,
                          color: AppColors.inkMuted,
                        ),
                      ),
                    if (label != null && label.isNotEmpty)
                      Text(
                        label,
                        style: Theme.of(context).textTheme.titleMedium?.copyWith(
                              color: AppColors.ink,
                              fontWeight: AppTypography.titleWeight,
                            ),
                      ),
                  ],
                ),
              ),
            ],
          ),
          if (personal) ...[
            const SizedBox(height: AppSpacing.space8),
            Text(
              'Personal focus',
              style: TextStyle(
                fontSize: AppTypography.captionSize,
                color: AppColors.inkMuted,
                fontStyle: FontStyle.italic,
              ),
            ),
          ],
          if (count is int && count > 0) ...[
            const SizedBox(height: AppSpacing.space8),
            Text(
              'Noticed $count time${count == 1 ? '' : 's'} in this session',
              style: TextStyle(
                fontSize: AppTypography.captionSize,
                color: AppColors.inkMuted,
              ),
            ),
          ],
          if (why != null && why.isNotEmpty) ...[
            const SizedBox(height: AppSpacing.space12),
            Text(
              why,
              style: TextStyle(
                fontSize: AppTypography.bodySize,
                color: AppColors.ink,
                height: 1.5,
              ),
            ),
          ],
          if (examples is List) ...[
            const SizedBox(height: AppSpacing.space16),
            for (final ex in examples.whereType<Map>())
              Padding(
                padding: const EdgeInsets.only(bottom: AppSpacing.space12),
                child: _ExampleBlock(
                  example: ex,
                  onDispute: onDispute,
                ),
              ),
          ],
          if (practise is Map && practise['concept_id'] is String) ...[
            const SizedBox(height: AppSpacing.space8),
            FilledButton(
              onPressed: () {
                onPractise(
                  practise['concept_id'] as String,
                  practise['observation_id'] is int
                      ? practise['observation_id'] as int
                      : null,
                );
              },
              child: const Text('Practise this'),
            ),
          ],
        ],
      ),
    );
  }
}

class _ExampleBlock extends StatelessWidget {
  const _ExampleBlock({
    required this.example,
    required this.onDispute,
  });

  final Map example;
  final Future<void> Function(int observationId) onDispute;

  String? get _quotedText {
    for (final key in ['turn_text', 'sentence', 'original']) {
      final v = example[key];
      if (v is String && v.trim().isNotEmpty) {
        return v.trim();
      }
    }
    return null;
  }

  @override
  Widget build(BuildContext context) {
    final quoted = _quotedText;
    final corrected = example['corrected']?.toString();
    final replacement = example['replacement']?.toString();
    final obs = example['observation_id'];

    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        if (quoted != null)
          Container(
            width: double.infinity,
            padding: const EdgeInsets.fromLTRB(
              AppSpacing.space12,
              AppSpacing.space12,
              AppSpacing.space12,
              AppSpacing.space12,
            ),
            decoration: BoxDecoration(
              color: AppColors.surfaceRaised,
              borderRadius: BorderRadius.circular(AppRadius.radiusSm),
              border: const Border(
                left: BorderSide(color: AppColors.accent, width: 3),
              ),
            ),
            child: Text(
              '“$quoted”',
              style: AppTheme.quoteStyle(),
            ),
          ),
        if ((corrected != null && corrected.isNotEmpty) ||
            (replacement != null && replacement.isNotEmpty)) ...[
          const SizedBox(height: AppSpacing.space8),
          _CorrectionLine(
            corrected: corrected,
            replacement: replacement,
          ),
        ],
        if (obs is int)
          Align(
            alignment: Alignment.centerLeft,
            child: TextButton(
              onPressed: () => onDispute(obs),
              style: TextButton.styleFrom(
                foregroundColor: AppColors.inkMuted,
                padding: const EdgeInsets.symmetric(
                  horizontal: AppSpacing.space4,
                  vertical: AppSpacing.space4,
                ),
              ),
              child: Text(
                'Dispute',
                style: TextStyle(
                  fontSize: AppTypography.captionSize,
                  decoration: TextDecoration.underline,
                  decorationColor: AppColors.inkMuted.withValues(alpha: 0.5),
                ),
              ),
            ),
          ),
      ],
    );
  }
}

class _CorrectionLine extends StatelessWidget {
  const _CorrectionLine({
    this.corrected,
    this.replacement,
  });

  final String? corrected;
  final String? replacement;

  @override
  Widget build(BuildContext context) {
    final labelStyle = TextStyle(
      fontSize: AppTypography.captionSize,
      fontWeight: AppTypography.labelWeight,
      color: AppColors.inkMuted,
    );
    final suggestionStyle = TextStyle(
      fontSize: AppTypography.labelSize,
      color: AppColors.ink,
      height: AppTypography.lineHeight,
    );

    if (replacement != null &&
        replacement!.isNotEmpty &&
        corrected != null &&
        corrected!.isNotEmpty) {
      return Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text('Suggested', style: labelStyle),
          const SizedBox(height: AppSpacing.space4),
          Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Expanded(
                child: Text(corrected!, style: suggestionStyle),
              ),
            ],
          ),
          const SizedBox(height: AppSpacing.space4),
          Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Icon(Icons.arrow_forward, size: 16, color: AppColors.inkMuted),
              const SizedBox(width: AppSpacing.space4),
              Expanded(
                child: Container(
                  padding: const EdgeInsets.symmetric(
                    horizontal: AppSpacing.space8,
                    vertical: AppSpacing.space4,
                  ),
                  decoration: BoxDecoration(
                    color: StatusColors.positiveTint(0.1),
                    borderRadius: BorderRadius.circular(AppRadius.radiusSm),
                  ),
                  child: Text(replacement!, style: suggestionStyle),
                ),
              ),
            ],
          ),
        ],
      );
    }

    final line = corrected?.isNotEmpty == true ? corrected! : replacement!;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text('Suggested', style: labelStyle),
        const SizedBox(height: AppSpacing.space4),
        Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Icon(Icons.arrow_forward, size: 16, color: AppColors.inkMuted),
            const SizedBox(width: AppSpacing.space4),
            Expanded(
              child: Container(
                padding: const EdgeInsets.symmetric(
                  horizontal: AppSpacing.space8,
                  vertical: AppSpacing.space4,
                ),
                decoration: BoxDecoration(
                  color: StatusColors.positiveTint(0.1),
                  borderRadius: BorderRadius.circular(AppRadius.radiusSm),
                ),
                child: Text(line, style: suggestionStyle),
              ),
            ),
          ],
        ),
      ],
    );
  }
}

class _GoalMarkerRow extends StatelessWidget {
  const _GoalMarkerRow({
    required this.met,
    required this.label,
    this.quote,
    this.metLabel = 'Met',
    this.notMetLabel = 'Not met',
  });

  final bool met;
  final String label;
  final String? quote;
  final String metLabel;
  final String notMetLabel;

  @override
  Widget build(BuildContext context) {
    final color = met ? StatusColors.positive : AppColors.inkMuted;
    final icon = met ? Icons.check_circle_outline : Icons.radio_button_unchecked;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Row(
          children: [
            Icon(icon, size: 20, color: color, semanticLabel: met ? metLabel : notMetLabel),
            const SizedBox(width: AppSpacing.space8),
            Expanded(
              child: Text(
                label.isNotEmpty ? label : '—',
                style: TextStyle(
                  fontSize: AppTypography.labelSize,
                  fontWeight: AppTypography.labelWeight,
                  color: AppColors.ink,
                ),
              ),
            ),
            Text(
              met ? metLabel : notMetLabel,
              style: TextStyle(fontSize: AppTypography.captionSize, color: color),
            ),
          ],
        ),
        if (quote != null && quote!.isNotEmpty) ...[
          const SizedBox(height: AppSpacing.space8),
          Padding(
            padding: const EdgeInsets.only(left: 28),
            child: Text(
              '“$quote”',
              style: AppTheme.quoteStyle(
                fontSize: AppTypography.labelSize,
                color: AppColors.inkMuted,
              ),
            ),
          ),
        ],
      ],
    );
  }
}

class _DisputeSheet extends StatefulWidget {
  const _DisputeSheet({required this.observationId});

  final int observationId;

  @override
  State<_DisputeSheet> createState() => _DisputeSheetState();
}

class _DisputeSheetState extends State<_DisputeSheet> {
  static const _reasons = <String, String>{
    'not_an_error': 'Not an error',
    'did_not_say': "I didn't say that",
    'asr_wrong': 'Speech recognition was wrong',
    'other': 'Other',
  };

  String _reason = 'not_an_error';
  final _noteController = TextEditingController();

  @override
  void dispose() {
    _noteController.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final bottom = MediaQuery.viewInsetsOf(context).bottom;
    return Padding(
      padding: EdgeInsets.fromLTRB(
        AppSpacing.space16,
        AppSpacing.space16,
        AppSpacing.space16,
        AppSpacing.space16 + bottom,
      ),
      child: Column(
        mainAxisSize: MainAxisSize.min,
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Text(
            'Dispute this observation',
            style: TextStyle(
              fontSize: AppTypography.titleSize - 4,
              fontWeight: AppTypography.titleWeight,
              color: AppColors.ink,
            ),
          ),
          const SizedBox(height: AppSpacing.space8),
          Text(
            'Tell us what seems off — we will learn from your feedback.',
            style: TextStyle(
              fontSize: AppTypography.labelSize,
              color: AppColors.inkMuted,
              height: AppTypography.lineHeight,
            ),
          ),
          const SizedBox(height: AppSpacing.space16),
          for (final entry in _reasons.entries)
            InkWell(
              onTap: () => setState(() => _reason = entry.key),
              borderRadius: BorderRadius.circular(AppRadius.radiusSm),
              child: Padding(
                padding: const EdgeInsets.symmetric(vertical: AppSpacing.space4),
                child: Row(
                  children: [
                    Icon(
                      _reason == entry.key
                          ? Icons.radio_button_checked
                          : Icons.radio_button_off,
                      size: 22,
                      color: _reason == entry.key ? AppColors.accent : AppColors.inkMuted,
                    ),
                    const SizedBox(width: AppSpacing.space8),
                    Expanded(child: Text(entry.value)),
                  ],
                ),
              ),
            ),
          TextField(
            controller: _noteController,
            decoration: const InputDecoration(
              labelText: 'Note (optional)',
              alignLabelWithHint: true,
            ),
            minLines: 1,
            maxLines: 3,
          ),
          const SizedBox(height: AppSpacing.space16),
          FilledButton(
            onPressed: () {
              final note = _noteController.text.trim();
              Navigator.of(context).pop((
                reason: _reason,
                note: note.isEmpty ? null : note,
              ));
            },
            child: const Text('Submit dispute'),
          ),
          TextButton(
            onPressed: () => Navigator.of(context).pop(),
            child: const Text('Cancel'),
          ),
        ],
      ),
    );
  }
}