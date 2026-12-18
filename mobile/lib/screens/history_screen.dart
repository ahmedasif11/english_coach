import 'package:flutter/material.dart';

import '../api/api_errors.dart';
import '../app_state.dart';
import '../theme/tokens.dart';
import '../widgets/state_view.dart';
import '../widgets/studio_parts.dart';
import 'practice_screen.dart';
import 'review_screen.dart';
import 'talk_screen.dart';

class HistoryScreen extends StatefulWidget {
  const HistoryScreen({super.key, required this.appState});

  final AppState appState;

  @override
  State<HistoryScreen> createState() => _HistoryScreenState();
}

class _HistoryScreenState extends State<HistoryScreen> {
  bool _loading = true;
  String? _error;
  List<Map<String, dynamic>> _sessions = [];

  @override
  void initState() {
    super.initState();
    _reload();
  }

  Future<void> _reload() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final body = await widget.appState.api.listSessions(limit: 50);
      final raw = body['sessions'] as List<dynamic>? ?? [];
      if (mounted) {
        setState(() {
          _sessions = raw.whereType<Map>().map((m) => Map<String, dynamic>.from(m)).toList();
          _loading = false;
        });
      }
    } catch (e) {
      if (mounted) {
        setState(() {
          _loading = false;
          _error = e is ApiException ? e.message : 'Could not load session history.';
        });
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('History')),
      body: StudioContent(
        child: _loading
            ? const StateView.loading()
            : _error != null
                ? StateView.error(errorMessage: _error, onRetry: _reload)
                : _sessions.isEmpty
                    ? StateView.empty(
                        emptyMessage: 'No sessions yet.',
                        emptyActionLabel: 'Go to Talk',
                        onEmptyAction: () => Navigator.of(context).pop(),
                      )
                    : ListView.builder(
                        itemCount: _sessions.length,
                        itemBuilder: (context, index) => _SessionRow(
                          first: index == 0,
                          row: _sessions[index],
                          appState: widget.appState,
                          onTap: (id) {
                            Navigator.of(context).push(
                              MaterialPageRoute<void>(
                                builder: (_) => ReviewScreen(
                                  appState: widget.appState,
                                  initialSessionId: id,
                                ),
                              ),
                            );
                          },
                        ),
                      ),
      ),
    );
  }
}

class _SessionRow extends StatelessWidget {
  const _SessionRow({
    required this.row,
    required this.onTap,
    required this.appState,
    this.first = false,
  });

  final bool first;
  final Map<String, dynamic> row;
  final AppState appState;
  final void Function(int id) onTap;

  @override
  Widget build(BuildContext context) {
    final id = row['id'] as int?;
    if (id == null) {
      return const SizedBox.shrink();
    }
    final started = row['started_at']?.toString() ?? '';
    final mode = row['mode']?.toString() ?? '';
    final status = row['status']?.toString() ?? '';
    final statusUi = _sessionStatusUi(status);
    final isActive = status.toLowerCase() == 'active';
    final conceptId = row['concept_id']?.toString();

    return RuledRow(
      topRule: first,
      onTap: () => onTap(id),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.center,
        children: [
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  _formatSessionDate(started),
                  style: const TextStyle(
                    fontSize: AppTypography.bodySize,
                    fontWeight: FontWeight.w600,
                    color: AppColors.ink,
                    height: AppTypography.lineHeight,
                  ),
                ),
                Text(
                  _modeLabel(mode),
                  style: const TextStyle(
                    fontSize: AppTypography.labelSize,
                    color: AppColors.inkMuted,
                    height: AppTypography.lineHeight,
                  ),
                ),
              ],
            ),
          ),
          const SizedBox(width: AppSpacing.space12),
          InlineStatus(
            icon: statusUi.icon,
            label: statusUi.label,
            color: statusUi.color,
            size: 16,
            textSize: AppTypography.captionSize + 1,
          ),
          if (isActive) ...[
            TextButton(
              onPressed: () {
                if (mode == 'practice' &&
                    conceptId != null &&
                    conceptId.isNotEmpty) {
                  Navigator.of(context).push(
                    MaterialPageRoute<void>(
                      builder: (_) => PracticeScreen(
                        appState: appState,
                        conceptId: conceptId,
                      ),
                    ),
                  );
                  return;
                }
                Navigator.of(context).push(
                  MaterialPageRoute<void>(
                    builder: (_) => TalkScreen(
                      appState: appState,
                      pendingSession: {
                        'id': id,
                        'ws_url': '/ws/v1/session/$id',
                      },
                    ),
                  ),
                );
              },
              child: const Text('Continue'),
            ),
          ],
          const SizedBox(width: AppSpacing.space4),
          const Icon(
            Icons.chevron_right,
            color: AppColors.inkMuted,
            semanticLabel: 'Open review',
          ),
        ],
      ),
    );
  }

  static String _formatSessionDate(String raw) {
    if (raw.isEmpty) {
      return 'Session';
    }
    try {
      final dt = DateTime.parse(raw).toLocal();
      const months = [
        'Jan',
        'Feb',
        'Mar',
        'Apr',
        'May',
        'Jun',
        'Jul',
        'Aug',
        'Sep',
        'Oct',
        'Nov',
        'Dec',
      ];
      final h = dt.hour.toString().padLeft(2, '0');
      final m = dt.minute.toString().padLeft(2, '0');
      return '${months[dt.month - 1]} ${dt.day}, ${dt.year} · $h:$m';
    } catch (_) {
      return raw;
    }
  }

  static String _modeLabel(String mode) {
    if (mode.isEmpty) {
      return 'Talk';
    }
    return mode
        .split(RegExp(r'[_\s]+'))
        .where((p) => p.isNotEmpty)
        .map((p) => '${p[0].toUpperCase()}${p.substring(1).toLowerCase()}')
        .join(' ');
  }

  static _SessionStatusUi _sessionStatusUi(String status) {
    final s = status.toLowerCase();
    if (s.contains('fail') || s == 'cancelled' || s == 'canceled') {
      return const _SessionStatusUi(
        label: 'Failed',
        icon: Icons.error_outline,
        color: StatusColors.error,
        background: StatusColors.error,
      );
    }
    if (s.contains('analy') || s == 'pending' || s == 'running') {
      return const _SessionStatusUi(
        label: 'Analysing',
        icon: Icons.hourglass_top_outlined,
        color: StatusColors.info,
        background: StatusColors.info,
      );
    }
    if (s.contains('complete') || s == 'ready' || s == 'done') {
      return const _SessionStatusUi(
        label: 'Complete',
        icon: Icons.check_circle_outline,
        color: StatusColors.positive,
        background: StatusColors.positive,
      );
    }
    final display = status.isEmpty ? 'Unknown' : status;
    return _SessionStatusUi(
      label: display[0].toUpperCase() + display.substring(1),
      icon: Icons.info_outline,
      color: StatusColors.info,
      background: StatusColors.info,
    );
  }
}

class _SessionStatusUi {
  const _SessionStatusUi({
    required this.label,
    required this.icon,
    required this.color,
    required this.background,
  });

  final String label;
  final IconData icon;
  final Color color;
  final Color background;
}
