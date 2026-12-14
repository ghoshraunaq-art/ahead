import 'dart:async';
import 'dart:convert';

import 'package:http/http.dart' as http;

import 'api_exception.dart';

class ApiClient {
  ApiClient({
    required Uri baseUri,
    required this.tokenProvider,
    this.onUnauthorized,
    http.Client? httpClient,
    this.timeout = const Duration(seconds: 15),
  }) : _baseUri = _withTrailingSlash(baseUri),
       _httpClient = httpClient ?? http.Client();

  final Uri _baseUri;
  final String? Function() tokenProvider;
  final void Function()? onUnauthorized;
  final http.Client _httpClient;
  final Duration timeout;

  Future<Object?> get(String path, {Map<String, String>? queryParameters}) {
    return request('GET', path, queryParameters: queryParameters);
  }

  Future<Object?> post(String path, {Object? body}) {
    return request('POST', path, body: body);
  }

  Future<Object?> patch(String path, {Object? body}) {
    return request('PATCH', path, body: body);
  }

  Future<Object?> delete(String path) => request('DELETE', path);

  Future<Object?> request(
    String method,
    String path, {
    Object? body,
    Map<String, String>? queryParameters,
  }) async {
    final pathWithoutLeadingSlash = path.startsWith('/')
        ? path.substring(1)
        : path;
    final uri = _baseUri
        .resolve(pathWithoutLeadingSlash)
        .replace(queryParameters: queryParameters);
    final request = http.Request(method, uri)
      ..headers['Accept'] = 'application/json';

    final token = tokenProvider();
    if (token != null && token.isNotEmpty) {
      request.headers['Authorization'] = 'Bearer $token';
    }
    if (body != null) {
      request.headers['Content-Type'] = 'application/json';
      request.body = jsonEncode(body);
    }

    try {
      final response = await _sendAndRead(request).timeout(timeout);
      if (response.statusCode == 401) {
        onUnauthorized?.call();
      }
      return _decodeResponse(response);
    } on TimeoutException {
      throw const ApiException(
        message: 'The request timed out. Check your connection and try again.',
        isNetworkError: true,
      );
    } on http.ClientException {
      throw const ApiException(
        message:
            'Could not reach Ahead. Check your connection and API address.',
        isNetworkError: true,
      );
    }
  }

  Future<http.Response> _sendAndRead(http.Request request) async {
    final streamed = await _httpClient.send(request);
    return http.Response.fromStream(streamed);
  }

  Object? _decodeResponse(http.Response response) {
    final body = response.body;
    Object? decoded;
    if (body.isNotEmpty) {
      try {
        decoded = jsonDecode(body);
      } on FormatException {
        decoded = body;
      }
    }

    if (response.statusCode < 200 || response.statusCode >= 300) {
      throw _errorFor(response.statusCode, decoded);
    }
    return decoded;
  }

  ApiException _errorFor(int statusCode, Object? decoded) {
    if (statusCode >= 500) {
      return ApiException(
        statusCode: statusCode,
        message: 'The server could not complete the request.',
      );
    }

    if (decoded is Map<String, dynamic>) {
      final detail = decoded['detail'];
      if (detail is String) {
        return ApiException(statusCode: statusCode, message: detail);
      }
      if (detail is List) {
        final errors = detail
            .whereType<Map<String, dynamic>>()
            .map((item) {
              final location = item['loc'];
              final field = location is List && location.isNotEmpty
                  ? location.skip(1).join('.')
                  : '';
              return ApiValidationError(
                field: field,
                message: item['msg'] is String
                    ? item['msg'] as String
                    : 'Invalid value',
              );
            })
            .toList(growable: false);
        return ApiException(
          statusCode: statusCode,
          message: errors.isEmpty
              ? 'The request is invalid.'
              : errors.first.message,
          validationErrors: errors,
        );
      }
    }

    return ApiException(
      statusCode: statusCode,
      message: 'The request could not be completed (HTTP $statusCode).',
    );
  }

  static Uri _withTrailingSlash(Uri uri) {
    if (!{'http', 'https'}.contains(uri.scheme) || uri.host.isEmpty) {
      throw ArgumentError.value(
        uri,
        'baseUri',
        'Must be an HTTP or HTTPS URI.',
      );
    }
    if (uri.userInfo.isNotEmpty || uri.hasQuery || uri.hasFragment) {
      throw ArgumentError.value(
        uri,
        'baseUri',
        'Credentials, query strings, and fragments are not supported.',
      );
    }
    final path = uri.path.endsWith('/') ? uri.path : '${uri.path}/';
    return uri.replace(path: path);
  }

  void close() => _httpClient.close();
}
