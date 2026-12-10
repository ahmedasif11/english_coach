import 'package:flutter/material.dart';

List<String> teachSafeStrings(dynamic value, {int limit = 4}) {
  if (value is! List) {
    return [];
  }
  return value.whereType<String>().take(limit).toList();
}

List<String> teachCorrectExamples(dynamic examples) {
  if (examples == null || examples is! Map) {
    return [];
  }
  return teachSafeStrings(examples['correct']);
}

class PracticeTeachBlock extends StatelessWidget {
  const PracticeTeachBlock({
    super.key,
    required this.sections,
    required this.cardReviewed,
  });

  final Map<String, dynamic> sections;
  final bool cardReviewed;

  @override
  Widget build(BuildContext context) {
    final correctExamples = teachCorrectExamples(sections['examples']);
    final commonMistakes = teachSafeStrings(sections['common_mistakes']);
    final explain = sections['explain'];
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        if (!cardReviewed)
          const Padding(
            padding: EdgeInsets.only(bottom: 8),
            child: Text('Draft card (owner has not reviewed this card yet.)'),
          ),
        if (explain is Map) ...[
          if (explain['what'] is String) Text(explain['what'] as String),
          if (explain['when'] is List)
            ...((explain['when'] as List).map((line) => Text('• ${line.toString()}'))),
        ],
        if (correctExamples.isNotEmpty) ...[
          const SizedBox(height: 8),
          const Text('Examples', style: TextStyle(fontWeight: FontWeight.bold)),
          ...correctExamples.map((s) => Text('• $s')),
        ],
        if (commonMistakes.isNotEmpty) ...[
          const SizedBox(height: 8),
          const Text('Common mistakes', style: TextStyle(fontWeight: FontWeight.bold)),
          ...commonMistakes.map((s) => Text('• $s')),
        ],
      ],
    );
  }
}