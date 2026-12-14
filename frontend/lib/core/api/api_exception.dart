class ApiValidationError {
  const ApiValidationError({required this.field, required this.message});

  final String field;
  final String message;
}

class ApiException implements Exception {
  const ApiException({
    required this.message,
    this.statusCode,
    this.validationErrors = const [],
    this.isNetworkError = false,
  });

  final String message;
  final int? statusCode;
  final List<ApiValidationError> validationErrors;
  final bool isNetworkError;

  @override
  String toString() =>
      'ApiException(statusCode: $statusCode, message: $message)';
}
