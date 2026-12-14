import 'package:flutter/foundation.dart';

import '../../../core/api/api_exception.dart';
import '../data/auth_repository.dart';
import '../domain/auth_user.dart';
import '../domain/memory_session_store.dart';

class AuthController extends ChangeNotifier {
  AuthController({required this.repository, required this.sessionStore}) {
    sessionStore.addListener(_onSessionChanged);
  }

  final AuthRepository repository;
  final MemorySessionStore sessionStore;

  AuthUser? _user;
  bool _isBusy = false;
  String? _errorMessage;

  AuthUser? get user => _user;
  bool get isBusy => _isBusy;
  String? get errorMessage => _errorMessage;

  Future<bool> login({required String email, required String password}) async {
    _isBusy = true;
    _errorMessage = null;
    notifyListeners();
    try {
      _user = await repository.login(email: email, password: password);
      return true;
    } on ApiException catch (error) {
      _errorMessage = error.message;
      return false;
    } on FormatException {
      _errorMessage = 'The server returned an unexpected response.';
      return false;
    } finally {
      _isBusy = false;
      notifyListeners();
    }
  }

  void logout() {
    _user = null;
    _errorMessage = null;
    sessionStore.clear();
    notifyListeners();
  }

  void _onSessionChanged() {
    if (sessionStore.accessToken == null && _user != null) {
      _user = null;
      notifyListeners();
    }
  }

  @override
  void dispose() {
    sessionStore.removeListener(_onSessionChanged);
    super.dispose();
  }
}
