class AppConfig {
  AppConfig({required String apiBaseUrl})
    : apiBaseUri = _parseApiBaseUrl(apiBaseUrl);

  factory AppConfig.fromEnvironment() => AppConfig(
    apiBaseUrl: const String.fromEnvironment(
      'AHEAD_API_BASE_URL',
      defaultValue: 'http://localhost:8000',
    ),
  );

  final Uri apiBaseUri;

  static Uri _parseApiBaseUrl(String value) {
    final uri = Uri.tryParse(value.trim());
    if (uri == null ||
        !{'http', 'https'}.contains(uri.scheme) ||
        uri.host.isEmpty ||
        uri.userInfo.isNotEmpty ||
        uri.hasQuery ||
        uri.hasFragment) {
      throw ArgumentError.value(
        value,
        'apiBaseUrl',
        'Must be an HTTP or HTTPS base URL without credentials, query, or fragment.',
      );
    }

    final path = uri.path.endsWith('/') ? uri.path : '${uri.path}/';
    return uri.replace(path: path);
  }
}
