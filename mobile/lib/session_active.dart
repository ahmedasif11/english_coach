import 'package:flutter/material.dart';

import 'api/api_errors.dart';

bool isSessionActive(ApiException e) =>
    e.status == 409 && e.code == 'SESSION_ACTIVE';

/// Returns true when the user chose **Start this instead** (caller should retry create with replace).
Future<bool> showSessionActiveSheet(BuildContext context) async {
  final result = await showDialog<bool>(
    context: context,
    builder: (ctx) {
      return AlertDialog(
        title: const Text('Session in progress'),
        content: const Text(
          'You can continue where you left off or start this task instead.',
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(ctx).pop(false),
            child: const Text('Continue previous'),
          ),
          FilledButton(
            onPressed: () => Navigator.of(ctx).pop(true),
            child: const Text('Start this instead'),
          ),
        ],
      );
    },
  );
  return result == true;
}

int? sessionIdFromExtras(Map<String, dynamic> extras) {
  final raw = extras['session_id'];
  if (raw is int) {
    return raw;
  }
  if (raw is num) {
    return raw.toInt();
  }
  return int.tryParse(raw?.toString() ?? '');
}

int? runIdFromExtras(Map<String, dynamic> extras) {
  final raw = extras['run_id'];
  if (raw is int) {
    return raw;
  }
  if (raw is num) {
    return raw.toInt();
  }
  return int.tryParse(raw?.toString() ?? '');
}

String? conceptIdFromExtras(Map<String, dynamic> extras) {
  final raw = extras['concept_id'];
  if (raw == null) {
    return null;
  }
  final s = raw.toString();
  return s.isEmpty ? null : s;
}