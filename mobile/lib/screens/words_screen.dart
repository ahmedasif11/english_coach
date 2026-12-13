import 'package:flutter/material.dart';

import '../api/api_errors.dart';
import '../app_state.dart';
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
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          DropdownButtonFormField<String>(
            value: _statusFilter,
            decoration: const InputDecoration(labelText: 'Status'),
            items: _statusOptions
                .map((e) => DropdownMenuItem(value: e.$1, child: Text(e.$2)))
                .toList(),
            onChanged: (v) {
              if (v == null) {
                return;
              }
              setState(() => _statusFilter = v);
              _reload();
            },
          ),
          const SizedBox(height: 16),
          if (_loading) const Text('Status: loading…'),
          if (_error != null) Text('Error: $_error', style: const TextStyle(color: Colors.red)),
          if (_actionError != null)
            Text('Error: $_actionError', style: const TextStyle(color: Colors.red)),
          if (!_loading && _error == null) ...[
            if (_items.isEmpty)
              const Text('No words in this list.')
            else
              ..._items.map(_itemBlock),
          ],
        ],
      ),
    );
  }

  Widget _itemBlock(Map<String, dynamic> item) {
    final id = item['id'] as int?;
    final lemma = item['lemma']?.toString() ?? '';
    final status = item['status']?.toString() ?? '';
    final source = item['source']?.toString();
    final fsrsDue = item['fsrs_due']?.toString();
    final busy = id != null && _busyId == id;
    final practiceOk =
        status == 'learning' || status == 'used_unprompted' || status == 'established';

    return Padding(
      padding: const EdgeInsets.only(bottom: 16),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            '$lemma ($status${source != null && source.isNotEmpty ? ', $source' : ''})',
            style: const TextStyle(fontWeight: FontWeight.bold),
          ),
          if (fsrsDue != null && fsrsDue.isNotEmpty) Text('Due: $fsrsDue'),
          if (status == 'proposed' && id != null)
            Wrap(
              spacing: 8,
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
          if (practiceOk && id != null)
            TextButton(
              onPressed: () => _practice(id),
              child: const Text('Practice this word'),
            ),
        ],
      ),
    );
  }
}