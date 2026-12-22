class RoutineRecord {
  RoutineRecord({
    required this.id,
    required this.title,
    required this.weekdays,
    required this.startTime,
    this.endTime,
    required this.timezone,
    required this.isActive,
    this.description,
    this.recurrenceRule = 'weekly',
    this.startDate,
    this.endDate,
  });
  factory RoutineRecord.fromJson(Map<String, dynamic> json) => RoutineRecord(
    id: json['id'] as int,
    title: json['title'] as String,
    description: json['description'] as String?,
    recurrenceRule: json['recurrence_rule'] as String? ?? 'weekly',
    weekdays: (json['weekdays'] as List? ?? const []).whereType<int>().toList(),
    startTime: json['start_time'] as String,
    endTime: json['end_time'] as String?,
    timezone: json['timezone'] as String? ?? 'UTC',
    isActive: json['is_active'] as bool? ?? true,
    startDate: json['start_date'] as String?,
    endDate: json['end_date'] as String?,
  );
  final int id;
  final String title;
  final String? description;
  final String recurrenceRule;
  final List<int> weekdays;
  final String startTime;
  final String? endTime;
  final String timezone;
  final bool isActive;
  final String? startDate;
  final String? endDate;
}
