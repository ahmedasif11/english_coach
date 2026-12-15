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
        child: ListView(
          children: [
            const SectionLabel('Session history'),
            if (_loading) const StateView.loading(),
            if (_error != null)
              StateView.error(errorMessage: _error, onRetry: _reload),
            if (!_loading && _error == null && _sessions.isEmpty)
              StateView.empty(
                emptyMessage: 'No sessions yet.',
                emptyActionLabel: 'Go to Talk',
                onEmptyAction: () => Navigator.of(context).pop(),
              ),
            if (!_loading && _error == null)
              ..._sessions.map(_sessionRow),
          ],
        ),
      ),
    );
  }

  Widget _sessionRow(Map<String, dynamic> row) {
    final id = row['id'] as int?;
    final started = row['started_at']?.toString() ?? '';
    final mode = row['mode']?.toString() ?? '';
    final status = row['status']?.toString() ?? '';
    if (id == null) {
      return const SizedBox.shrink();
    }
    return Padding(
      padding: const EdgeInsets.only(bottom: StudioTokens.spaceUnit * 2),
      child: ConsolePanel(
        accentColor: StudioTokens.amberDim,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Text(
              'SESSION $id',
              style: StudioTokens.mono(context),
            ),
            const SizedBox(height: StudioTokens.spaceUnit),
            Text(
              '$mode · $status',
              style: StudioTokens.mono(context, color: StudioTokens.muted),
            ),
            if (started.isNotEmpty)
              Text(
                started,
                style: StudioTokens.mono(context, color: StudioTokens.muted, fontSize: 11),
              ),
            const SizedBox(height: StudioTokens.spaceUnit),
            FilledButton(
              onPressed: () {
                Navigator.of(context).push(
                  MaterialPageRoute<void>(
                    builder: (_) => ReviewScreen(
                      appState: widget.appState,
                      initialSessionId: id,
                    ),
                  ),
                );
              },
              child: const Text('Open review'),
            ),
          ],
        ),
      ),
    );
  }
}