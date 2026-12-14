import '../../../core/api/api_client.dart';
import '../../../core/api/api_exception.dart';
import '../domain/auth_user.dart';
import '../domain/memory_session_store.dart';

class AuthRepository {
  AuthRepository({required this.apiClient, required this.sessionStore});

  final ApiClient apiClient;
  final MemorySessionStore sessionStore;

  Future<AuthUser> login({
    required String email,
    required String password,
  }) async {
    final response = await apiClient.post(
      'auth/login',
      body: {'email': email.trim(), 'password': password},
    );
    if (response is! Map<String, dynamic> ||
        response['access_token'] is! String) {
      throw const ApiException(
        message: 'The server returned an invalid sign-in response.',
      );
    }

    sessionStore.setToken(response['access_token'] as String);
    try {
      final userResponse = await apiClient.get('auth/me');
      if (userResponse is! Map<String, dynamic>) {
        throw const ApiException(
          message: 'The server returned an invalid user response.',
        );
      }
      return AuthUser.fromJson(userResponse);
    } catch (_) {
      sessionStore.clear();
      rethrow;
    }
  }

  Future<AuthUser> register({
    required String name,
    required String email,
    required String password,
    String timezone = 'UTC',
  }) async {
    final response = await apiClient.post(
      'auth/register',
      body: {
        'name': name.trim(),
        'email': email.trim(),
        'password': password,
        'timezone': timezone,
      },
    );
    if (response is! Map<String, dynamic>) {
      throw const ApiException(
        message: 'The server returned an invalid registration response.',
      );
    }
    return AuthUser.fromJson(response);
  }
}
