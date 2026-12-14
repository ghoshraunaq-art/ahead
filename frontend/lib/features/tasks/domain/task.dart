enum TaskStatus { pending, inProgress, completed, cancelled }

enum TaskPriority { low, normal, high }

class TaskRecord {
  const TaskRecord({
    required this.id,
    required this.userId,
    required this.title,
    required this.description,
    required this.status,
    required this.priority,
    required this.dueAt,
    required this.estimatedDurationMinutes,
    required this.createdAt,
    this.categoryId,
    this.originalDueAt,
    this.completedAt,
    this.cancelledAt,
    this.cancellationReason,
    this.deletedAt,
  });

  final int id;
  final int userId;
  final String title;
  final String? description;
  final TaskStatus status;
  final TaskPriority priority;
  final DateTime? dueAt;
  final int? estimatedDurationMinutes;
  final DateTime createdAt;
  final int? categoryId;
  final DateTime? originalDueAt;
  final DateTime? completedAt;
  final DateTime? cancelledAt;
  final String? cancellationReason;
  final DateTime? deletedAt;

  factory TaskRecord.fromJson(Map<String, dynamic> json) => TaskRecord(
    id: json['id'] as int,
    userId: json['user_id'] as int,
    title: json['title'] as String,
    description: json['description'] as String?,
    status: _enumByName(TaskStatus.values, json['status'] as String),
    priority: _enumByName(TaskPriority.values, json['priority'] as String),
    dueAt: json['due_at'] == null
        ? null
        : _parseInstant(json['due_at'] as String),
    estimatedDurationMinutes: json['estimated_duration_minutes'] as int?,
    createdAt: _parseInstant(json['created_at'] as String),
    categoryId: json['category_id'] as int?,
    originalDueAt: _parseNullableInstant(json['original_due_at'] as String?),
    completedAt: _parseNullableInstant(json['completed_at'] as String?),
    cancelledAt: _parseNullableInstant(json['cancelled_at'] as String?),
    cancellationReason: json['cancellation_reason'] as String?,
    deletedAt: _parseNullableInstant(json['deleted_at'] as String?),
  );

  Map<String, Object?> toJson() => {
    'id': id,
    'user_id': userId,
    'title': title,
    'description': description,
    'status': status.name == 'inProgress' ? 'in_progress' : status.name,
    'priority': priority.name,
    'due_at': dueAt?.toUtc().toIso8601String(),
    'estimated_duration_minutes': estimatedDurationMinutes,
    'created_at': createdAt.toUtc().toIso8601String(),
    'category_id': categoryId,
    'original_due_at': originalDueAt?.toUtc().toIso8601String(),
    'completed_at': completedAt?.toUtc().toIso8601String(),
    'cancelled_at': cancelledAt?.toUtc().toIso8601String(),
    'cancellation_reason': cancellationReason,
    'deleted_at': deletedAt?.toUtc().toIso8601String(),
  };

  Map<String, Object?> toCreateJson() => {
    'title': title,
    'description': description,
    'status': status.name == 'inProgress' ? 'in_progress' : status.name,
    'priority': priority.name,
    'due_at': dueAt?.toUtc().toIso8601String(),
    'estimated_duration_minutes': estimatedDurationMinutes,
    'category_id': categoryId,
  };

  static T _enumByName<T extends Enum>(List<T> values, String name) {
    final normalized = name.replaceAll('_', '').toLowerCase();
    return values.firstWhere(
      (value) => value.name.toLowerCase() == normalized,
      orElse: () => throw FormatException('Unknown task value: $name'),
    );
  }

  static DateTime _parseInstant(String value) {
    if (!RegExp(r'(?:Z|[+-]\d{2}:\d{2})$').hasMatch(value)) {
      throw FormatException('Expected a timezone-aware API timestamp: $value');
    }
    return DateTime.parse(value).toUtc();
  }

  static DateTime? _parseNullableInstant(String? value) =>
      value == null ? null : _parseInstant(value);
}
