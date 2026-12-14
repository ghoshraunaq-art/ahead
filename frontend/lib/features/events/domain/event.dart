class EventRecord {
  const EventRecord({
    required this.id,
    required this.userId,
    required this.title,
    required this.description,
    required this.startsAt,
    required this.endsAt,
    required this.createdAt,
  });

  final int id;
  final int userId;
  final String title;
  final String? description;
  final DateTime startsAt;
  final DateTime? endsAt;
  final DateTime createdAt;

  factory EventRecord.fromJson(Map<String, dynamic> json) => EventRecord(
    id: json['id'] as int,
    userId: json['user_id'] as int,
    title: json['title'] as String,
    description: json['description'] as String?,
    startsAt: _parseInstant(json['starts_at'] as String),
    endsAt: json['ends_at'] == null
        ? null
        : _parseInstant(json['ends_at'] as String),
    createdAt: _parseInstant(json['created_at'] as String),
  );

  static DateTime _parseInstant(String value) {
    if (!RegExp(r'(?:Z|[+-]\d{2}:\d{2})$').hasMatch(value)) {
      throw FormatException('Expected a timezone-aware API timestamp: $value');
    }
    return DateTime.parse(value).toUtc();
  }
}
