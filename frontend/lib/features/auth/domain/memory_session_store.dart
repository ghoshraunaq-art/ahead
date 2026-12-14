import 'package:flutter/foundation.dart';

class MemorySessionStore extends ChangeNotifier {
  String? _accessToken;

  String? get accessToken => _accessToken;

  void setToken(String token) {
    _accessToken = token;
    notifyListeners();
  }

  void clear() {
    if (_accessToken == null) return;
    _accessToken = null;
    notifyListeners();
  }
}
