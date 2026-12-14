class AuthUser {
  const AuthUser({
    required this.id,
    required this.name,
    required this.email,
    required this.timezone,
    required this.createdAt,
  });

  final int id;
  final String name;
  final String email;
  final String timezone;
  final DateTime createdAt;

  factory AuthUser.fromJson(Map<String, dynamic> json) {
    final id = json['id'];
    final name = json['name'];
    final email = json['email'];
    final timezone = json['timezone'];
    final createdAt = json['created_at'];
    if (id is! int ||
        name is! String ||
        email is! String ||
        timezone is! String ||
        createdAt is! String) {
      throw const FormatException('User response is missing required fields');
    }
    return AuthUser(
      id: id,
      name: name,
      email: email,
      timezone: timezone,
      createdAt: _parseInstant(createdAt),
    );
  }

  static DateTime _parseInstant(String value) {
    if (!RegExp(r'(?:Z|[+-]\d{2}:\d{2})$').hasMatch(value)) {
      throw FormatException('Expected a timezone-aware API timestamp: $value');
    }
    return DateTime.parse(value).toUtc();
  }
}
