class AssistantMessage {
  const AssistantMessage({required this.text, required this.fromUser});

  final String text;
  final bool fromUser;
}

class AssistantDraftItem {
  AssistantDraftItem({
    required this.kind,
    required this.title,
    required this.priority,
    this.dueAt,
    this.startsAt,
    this.endsAt,
    this.recurrence,
    this.weekdays,
    this.timezone,
    this.startTime,
    this.endTime,
    this.clarification,
    this.source = '',
  });

  factory AssistantDraftItem.fromJson(Map<String, dynamic> json) {
    DateTime? parse(String key) =>
        json[key] is String ? DateTime.tryParse(json[key] as String) : null;
    return AssistantDraftItem(
      kind: json['kind'] as String? ?? 'task',
      title: json['title'] as String? ?? '',
      priority: json['priority'] as String? ?? 'normal',
      dueAt: parse('due_at'),
      startsAt: parse('starts_at'),
      endsAt: parse('ends_at'),
      recurrence: json['recurrence'] as String?,
      weekdays: (json['weekdays'] as List?)?.whereType<int>().toList(),
      timezone: json['timezone'] as String?,
      startTime: json['start_time'] as String?,
      endTime: json['end_time'] as String?,
      clarification: json['clarification'] as String?,
      source: json['source'] as String? ?? '',
    );
  }

  String kind;
  String title;
  String priority;
  DateTime? dueAt;
  DateTime? startsAt;
  DateTime? endsAt;
  String? recurrence;
  List<int>? weekdays;
  String? timezone;
  String? startTime;
  String? endTime;
  String? clarification;
  String source;

  Map<String, dynamic> toJson() => {
    'kind': kind,
    'title': title,
    'priority': priority,
    'due_at': dueAt?.toUtc().toIso8601String(),
    'starts_at': startsAt?.toUtc().toIso8601String(),
    'ends_at': endsAt?.toUtc().toIso8601String(),
    'recurrence': recurrence,
    if (weekdays != null) 'weekdays': weekdays,
    if (timezone != null) 'timezone': timezone,
    if (startTime != null) 'start_time': startTime,
    if (endTime != null) 'end_time': endTime,
    'clarification': clarification,
    'source': source,
  };
}

class AssistantDraft {
  AssistantDraft({
    required this.conversationId,
    required this.items,
    required this.clarifications,
    required this.requiresConfirmation,
  });

  factory AssistantDraft.fromJson(Map<String, dynamic> json) => AssistantDraft(
    conversationId: json['conversation_id'] as String?,
    items: (json['items'] as List? ?? const [])
        .whereType<Map<String, dynamic>>()
        .map(AssistantDraftItem.fromJson)
        .toList(),
    clarifications: (json['clarifications'] as List? ?? const [])
        .whereType<String>()
        .toList(),
    requiresConfirmation: json['requires_confirmation'] as bool? ?? false,
  );

  final String? conversationId;
  final List<AssistantDraftItem> items;
  final List<String> clarifications;
  final bool requiresConfirmation;
}

class AssistantConfirmationResult {
  const AssistantConfirmationResult({
    required this.createdTaskCount,
    required this.createdEventCount,
    required this.pendingRoutineCount,
    required this.createdRoutineCount,
  });

  factory AssistantConfirmationResult.fromJson(
    Map<String, dynamic> json,
  ) => AssistantConfirmationResult(
    createdTaskCount: (json['created_tasks'] as List? ?? const []).length,
    createdEventCount: (json['created_events'] as List? ?? const []).length,
    pendingRoutineCount: (json['pending_routines'] as List? ?? const []).length,
    createdRoutineCount: (json['created_routines'] as List? ?? const []).length,
  );

  final int createdTaskCount;
  final int createdEventCount;
  final int pendingRoutineCount;
  final int createdRoutineCount;
}
