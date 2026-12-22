class RoutineOccurrenceRecord {
  const RoutineOccurrenceRecord({
    required this.id,
    required this.routineId,
    required this.localDate,
    required this.startsAt,
    required this.status,
    this.endsAt,
  });

  factory RoutineOccurrenceRecord.fromJson(Map<String, dynamic> json) {
    final startsAt = json['starts_at'];
    if (startsAt is! String ||
        !RegExp(r'(?:Z|[+-]\d{2}:\d{2})$').hasMatch(startsAt)) {
      throw const FormatException(
        'Expected a timezone-aware routine occurrence timestamp',
      );
    }
    final endsAt = json['ends_at'];
    return RoutineOccurrenceRecord(
      id: json['id'] as int,
      routineId: json['routine_id'] as int,
      localDate: DateTime.parse(json['local_date'] as String),
      startsAt: DateTime.parse(startsAt).toUtc(),
      endsAt: endsAt is String ? DateTime.parse(endsAt).toUtc() : null,
      status: json['status'] as String,
    );
  }

  final int id;
  final int routineId;
  final DateTime localDate;
  final DateTime startsAt;
  final DateTime? endsAt;
  final String status;
}
