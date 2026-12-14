class TaskCategoryProgress {
  const TaskCategoryProgress({
    required this.categoryId,
    required this.categoryName,
    required this.total,
    required this.pending,
    required this.inProgress,
    required this.completed,
    required this.cancelled,
    required this.overdue,
    required this.completionPercentage,
  });

  final int? categoryId;
  final String categoryName;
  final int total;
  final int pending;
  final int inProgress;
  final int completed;
  final int cancelled;
  final int overdue;
  final double completionPercentage;

  factory TaskCategoryProgress.fromJson(Map<String, dynamic> json) =>
      TaskCategoryProgress(
        categoryId: json['category_id'] as int?,
        categoryName: json['category_name'] as String,
        total: json['total'] as int,
        pending: json['pending'] as int,
        inProgress: json['in_progress'] as int,
        completed: json['completed'] as int,
        cancelled: json['cancelled'] as int,
        overdue: json['overdue'] as int,
        completionPercentage: (json['completion_percentage'] as num).toDouble(),
      );
}

class TaskProgressBucket {
  const TaskProgressBucket({
    required this.periodStart,
    required this.created,
    required this.completed,
    required this.rescheduled,
  });

  final DateTime periodStart;
  final int created;
  final int completed;
  final int rescheduled;

  factory TaskProgressBucket.fromJson(Map<String, dynamic> json) =>
      TaskProgressBucket(
        periodStart: DateTime.parse(json['period_start'] as String),
        created: json['created'] as int,
        completed: json['completed'] as int,
        rescheduled: json['rescheduled'] as int,
      );
}

class TaskRescheduleInsight {
  const TaskRescheduleInsight({
    required this.taskId,
    required this.title,
    required this.rescheduleCount,
  });

  final int taskId;
  final String title;
  final int rescheduleCount;

  factory TaskRescheduleInsight.fromJson(Map<String, dynamic> json) =>
      TaskRescheduleInsight(
        taskId: json['task_id'] as int,
        title: json['title'] as String,
        rescheduleCount: json['reschedule_count'] as int,
      );
}

class TaskAnalytics {
  const TaskAnalytics({
    required this.timezone,
    required this.granularity,
    required this.totalTasksCreated,
    required this.activeTasks,
    required this.pending,
    required this.inProgress,
    required this.completed,
    required this.cancelled,
    required this.overdue,
    required this.deleted,
    required this.completionPercentage,
    required this.rescheduledInPeriod,
    required this.frequentlyRescheduledTasks,
    required this.categories,
    required this.history,
  });

  final String timezone;
  final String granularity;
  final int totalTasksCreated;
  final int activeTasks;
  final int pending;
  final int inProgress;
  final int completed;
  final int cancelled;
  final int overdue;
  final int deleted;
  final double completionPercentage;
  final int rescheduledInPeriod;
  final List<TaskRescheduleInsight> frequentlyRescheduledTasks;
  final List<TaskCategoryProgress> categories;
  final List<TaskProgressBucket> history;

  factory TaskAnalytics.fromJson(Map<String, dynamic> json) => TaskAnalytics(
    timezone: json['timezone'] as String,
    granularity: json['granularity'] as String,
    totalTasksCreated: json['total_tasks_created'] as int,
    activeTasks: json['active_tasks'] as int,
    pending: json['pending'] as int,
    inProgress: json['in_progress'] as int,
    completed: json['completed'] as int,
    cancelled: json['cancelled'] as int,
    overdue: json['overdue'] as int,
    deleted: json['deleted'] as int,
    completionPercentage: (json['completion_percentage'] as num).toDouble(),
    rescheduledInPeriod: json['rescheduled_in_period'] as int,
    frequentlyRescheduledTasks: (json['frequently_rescheduled_tasks'] as List)
        .map(
          (item) =>
              TaskRescheduleInsight.fromJson(item as Map<String, dynamic>),
        )
        .toList(growable: false),
    categories: (json['categories'] as List)
        .map(
          (item) => TaskCategoryProgress.fromJson(item as Map<String, dynamic>),
        )
        .toList(growable: false),
    history: (json['history'] as List)
        .map(
          (item) => TaskProgressBucket.fromJson(item as Map<String, dynamic>),
        )
        .toList(growable: false),
  );
}
