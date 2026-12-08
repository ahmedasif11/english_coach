class ApiException implements Exception {
  ApiException({
    required this.status,
    required this.code,
    required this.message,
    this.retryable = false,
  });

  final int status;
  final String code;
  final String message;
  final bool retryable;

  @override
  String toString() => '$code: $message';
}