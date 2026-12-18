class ApiException implements Exception {
  ApiException({
    required this.status,
    required this.code,
    required this.message,
    this.retryable = false,
    this.extras,
  });

  final int status;
  final String code;
  final String message;
  final bool retryable;
  final Map<String, dynamic>? extras;

  @override
  String toString() => '$code: $message';
}