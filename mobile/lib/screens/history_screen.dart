import 'package:flutter/material.dart';

import '../api/api_errors.dart';
import '../app_state.dart';
import '../theme/tokens.dart';
import '../widgets/state_view.dart';
import 'review_screen.dart';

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
                    : ListView.separated(
                        itemCount: _sessions.length,
                        separatorBuilder: (context, index) =>
                            const SizedBox(height: AppSpacing.space8),
                        itemBuilder: (context, index) => _SessionRow(
                          row: _sessions[index],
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
  });

  final Map<String, dynamic> row;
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

    return Material(
      color: AppColors.surface,
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(AppRadius.radiusMd),
        side: const BorderSide(color: AppColors.hairline),
      ),
      clipBehavior: Clip.antiAlias,
      child: InkWell(
        onTap: () => onTap(id),
        child: Padding(
          padding: const EdgeInsets.symmetric(
            horizontal: AppSpacing.space16,
            vertical: AppSpacing.space12,
          ),
          child: Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      _formatSessionDate(started),
                      style: TextStyle(
                        fontSize: AppTypography.bodySize,
                        fontWeight: AppTypography.titleWeight,
                        color: AppColors.ink,
                        height: AppTypography.lineHeight,
                      ),
                    ),
                    const SizedBox(height: AppSpacing.space4),
                    Text(
                      _modeLabel(mode),
                      style: TextStyle(
                        fontSize: AppTypography.labelSize,
                        color: AppColors.inkMuted,
                        height: AppTypography.lineHeight,
                      ),
                    ),
                  ],
                ),
              ),
              const SizedBox(width: AppSpacing.space12),
              _StatusPill(statusUi: statusUi),
              const SizedBox(width: AppSpacing.space4),
              Icon(
                Icons.chevron_right,
                color: AppColors.inkMuted.withValues(alpha: 0.7),
                semanticLabel: 'Open review',
              ),
            ],
          ),
        ),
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

class _StatusPill extends StatelessWidget {
  const _StatusPill({required this.statusUi});

  final _SessionStatusUi statusUi;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(
        horizontal: AppSpacing.space8,
        vertical: AppSpacing.space4,
      ),
      decoration: BoxDecoration(
        color: statusUi.background.withValues(alpha: 0.12),
        borderRadius: BorderRadius.circular(AppRadius.radiusPill),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          Icon(statusUi.icon, size: 16, color: statusUi.color, semanticLabel: statusUi.label),
          const SizedBox(width: AppSpacing.space4),
          Text(
            statusUi.label,
            style: TextStyle(
              fontSize: AppTypography.captionSize,
              fontWeight: AppTypography.labelWeight,
              color: statusUi.color,
            ),
          ),
        ],
      ),
    );
  }
}