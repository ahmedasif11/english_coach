import 'package:flutter/material.dart';

import '../api/api_errors.dart';
import '../app_state.dart';
import '../theme/tokens.dart';
import '../widgets/state_view.dart';
import '../widgets/status_chip.dart';
import 'practice_screen.dart';

class WordsScreen extends StatefulWidget {
  const WordsScreen({super.key, required this.appState});

  final AppState appState;

  @override
  State<WordsScreen> createState() => _WordsScreenState();
}

class _WordsScreenState extends State<WordsScreen> {
  static const _statusOptions = [
    ('', 'All'),
    ('proposed', 'Proposed'),
    ('learning', 'Learning'),
    ('used_unprompted', 'Used unprompted'),
    ('established', 'Established'),
    ('skipped', 'Skipped'),
  ];

  String _statusFilter = '';
  bool _loading = true;
  String? _error;
  String? _actionError;
  List<Map<String, dynamic>> _items = [];
  int? _busyId;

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
      final raw = await widget.appState.api.listLexicon(
        status: _statusFilter.isEmpty ? null : _statusFilter,
      );
      if (mounted) {
        setState(() {
          _items = raw.whereType<Map>().map((m) => Map<String, dynamic>.from(m)).toList();
          _loading = false;
        });
      }
    } catch (e) {
      if (mounted) {
        setState(() {
          _loading = false;
          _error = e is ApiException ? e.message : 'Could not load words.';
        });
      }
    }
  }

  Future<void> _keep(int itemId) async {
    setState(() {
      _busyId = itemId;
      _actionError = null;
    });
    try {
      await widget.appState.api.keepLexiconItem(itemId);
      await _reload();
    } catch (e) {
      setState(() {
        _actionError = e is ApiException ? e.message : 'Could not keep word.';
      });
    } finally {
      setState(() => _busyId = null);
    }
  }

  Future<void> _skip(int itemId) async {
    setState(() {
      _busyId = itemId;
      _actionError = null;
    });
    try {
      await widget.appState.api.skipLexiconItem(itemId);
      await _reload();
    } catch (e) {
      setState(() {
        _actionError = e is ApiException ? e.message : 'Could not skip word.';
      });
    } finally {
      setState(() => _busyId = null);
    }
  }

  void _practice(int itemId) {
    Navigator.of(context).push(
      MaterialPageRoute<void>(
        builder: (_) => PracticeScreen(
          appState: widget.appState,
          lexiconItemId: itemId,
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Words')),
      body: StudioContent(
        child: ListView(
          children: [
            const SectionLabel('Filter'),
            Wrap(
              spacing: StudioTokens.spaceUnit,
              runSpacing: StudioTokens.spaceUnit,
              children: _statusOptions.map((opt) {
                final selected = _statusFilter == opt.$1;
                return ChoiceChip(
                  label: Text(
                    opt.$2.toUpperCase(),
                    style: StudioTokens.mono(context, fontSize: 10),
                  ),
                  selected: selected,
                  onSelected: (_) {
                    setState(() => _statusFilter = opt.$1);
                    _reload();
                  },
                );
              }).toList(),
            ),
            const SizedBox(height: StudioTokens.spaceUnit * 2),
            if (_loading) const StateView.loading(),
            if (_error != null)
              StateView.error(errorMessage: _error, onRetry: _reload),
            if (_actionError != null)
              StateView.error(errorMessage: _actionError),
            if (!_loading && _error == null) ...[
              if (_items.isEmpty)
                StateView.empty(
                  emptyMessage: 'No words in this list.',
                  emptyActionLabel: 'Show all',
                  onEmptyAction: () {
                    setState(() => _statusFilter = '');
                    _reload();
                  },
                )
              else
                ..._items.map(_itemBlock),
            ],
          ],
        ),
      ),
    );
  }

  Widget _itemBlock(Map<String, dynamic> item) {
    final id = item['id'] as int?;
    final lemma = item['lemma']?.toString() ?? '';
    final status = item['status']?.toString() ?? '';
    final source = item['source']?.toString();
    final band = item['cefr_band']?.toString();
    final fsrsDue = item['fsrs_due']?.toString();
    final busy = id != null && _busyId == id;
    final practiceOk =
        status == 'learning' || status == 'used_unprompted' || status == 'established';

    return Padding(
      padding: const EdgeInsets.only(bottom: StudioTokens.spaceUnit * 2),
      child: ConsolePanel(
        accentColor: StudioTokens.amberDim,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(lemma, style: Theme.of(context).textTheme.titleMedium),
            const SizedBox(height: StudioTokens.spaceUnit),
            Wrap(
              spacing: StudioTokens.spaceUnit,
              runSpacing: 4,
              children: [
                StatusChip(label: status, confirmed: status == 'established'),
                if (band != null && band.isNotEmpty)
                  StatusChip(label: band, confirmed: true, accentColor: StudioTokens.amber),
              ],
            ),
            if (source != null && source.isNotEmpty)
              Text('Source: $source', style: StudioTokens.mono(context, color: StudioTokens.muted)),
            if (fsrsDue != null && fsrsDue.isNotEmpty)
              Text('Due: $fsrsDue', style: StudioTokens.mono(context, color: StudioTokens.muted)),
            if (status == 'proposed' && id != null)
              Padding(
                padding: const EdgeInsets.only(top: StudioTokens.spaceUnit),
                child: Wrap(
                  spacing: StudioTokens.spaceUnit,
                  children: [
                    ElevatedButton(
                      onPressed: busy ? null : () => _keep(id),
                      child: const Text('Keep'),
                    ),
                    OutlinedButton(
                      onPressed: busy ? null : () => _skip(id),
                      child: const Text('Skip'),
                    ),
                  ],
                ),
              ),
            if (practiceOk && id != null)
              TextButton(
                onPressed: () => _practice(id),
                child: const Text('Practice this word'),
              ),
          ],
        ),
      ),
    );
  }
}