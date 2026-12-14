import 'package:material_ui/material_ui.dart';

import '../../../core/time/user_timezone.dart';
import '../../../core/widgets/async_state_panel.dart';
import '../../../core/widgets/confirm_action_dialog.dart';
import '../application/task_controller.dart';
import '../domain/task.dart';
import '../domain/task_analytics.dart';
import '../domain/task_category.dart';

class TaskManagementPage extends StatefulWidget {
  const TaskManagementPage({
    required this.controller,
    required this.timezone,
    super.key,
  });

  final TaskController controller;
  final String timezone;

  @override
  State<TaskManagementPage> createState() => _TaskManagementPageState();
}

class _TaskManagementPageState extends State<TaskManagementPage> {
  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback(
      (_) => widget.controller.load(),
    );
  }

  Future<void> _editTask([TaskRecord? task]) async {
    final draft = await showDialog<_TaskDraft>(
      context: context,
      builder: (_) => _TaskFormDialog(
        task: task,
        categories: widget.controller.categories,
        timezone: widget.timezone,
      ),
    );
    if (draft == null || !mounted) return;
    if (task != null && task.dueAt != draft.dueAt) {
      final accepted = await confirmAction(
        context,
        title: 'Confirm deadline change',
        message:
            'Change this task deadline from ${_formatDue(task.dueAt, widget.timezone)} '
            'to ${_formatDue(draft.dueAt, widget.timezone)}? The original deadline will be retained in history.',
        confirmLabel: 'Change deadline',
      );
      if (!accepted || !mounted) return;
    }
    if (task == null) {
      await widget.controller.createTask(
        title: draft.title,
        description: draft.description,
        categoryId: draft.categoryId,
        priority: draft.priority,
        dueAt: draft.dueAt,
        estimatedDurationMinutes: draft.duration,
      );
    } else {
      await widget.controller.updateTask(
        task,
        title: draft.title,
        description: draft.description,
        categoryId: draft.categoryId,
        priority: draft.priority,
        dueAt: draft.dueAt,
      );
    }
  }

  Future<void> _complete(TaskRecord task) async {
    final accepted = await confirmAction(
      context,
      title: 'Complete task?',
      message:
          'Mark “${task.title}” as completed? The completion time will be recorded.',
      confirmLabel: 'Complete task',
    );
    if (accepted) await widget.controller.complete(task);
  }

  Future<void> _cancel(TaskRecord task) async {
    final accepted = await confirmAction(
      context,
      title: 'Cancel task?',
      message: 'This will mark “${task.title}” as cancelled, not completed.',
      confirmLabel: 'Cancel task',
    );
    if (accepted) {
      await widget.controller.cancel(task, reason: 'Cancelled by user');
    }
  }

  Future<void> _delete(TaskRecord task) async {
    final accepted = await confirmAction(
      context,
      title: 'Remove task?',
      message:
          'The task will leave your task lists, while its history is retained.',
      confirmLabel: 'Remove task',
      destructive: true,
    );
    if (accepted) await widget.controller.delete(task);
  }

  Future<void> _showHistory(TaskRecord task) async {
    final events = await widget.controller.loadHistory(task.id);
    if (!mounted) return;
    await showDialog<void>(
      context: context,
      builder: (dialogContext) => AlertDialog(
        title: Text('History: ${task.title}'),
        content: SizedBox(
          width: 440,
          child: events.isEmpty
              ? const Text('No lifecycle changes have been recorded yet.')
              : ListView(
                  shrinkWrap: true,
                  children: events.map((event) {
                    final occurred = DateTime.parse(
                      event['occurred_at'] as String,
                    );
                    final label = switch (event['event_type']) {
                      'rescheduled' => 'Deadline changed',
                      'status_changed' =>
                        'Status changed: ${event['previous_status']} → ${event['new_status']}',
                      'deleted' => 'Removed from task lists',
                      _ => 'Task updated',
                    };
                    final oldDue = event['previous_due_at'] as String?;
                    final newDue = event['new_due_at'] as String?;
                    return ListTile(
                      contentPadding: EdgeInsets.zero,
                      title: Text(label),
                      subtitle: Text(
                        [
                          _formatDue(occurred, widget.timezone),
                          if (oldDue != null || newDue != null)
                            'Deadline: ${oldDue == null ? 'none' : _formatDue(DateTime.parse(oldDue), widget.timezone)} → ${newDue == null ? 'none' : _formatDue(DateTime.parse(newDue), widget.timezone)}',
                          if (event['reason'] is String)
                            event['reason'] as String,
                        ].join('\\n'),
                      ),
                    );
                  }).toList(),
                ),
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(dialogContext),
            child: const Text('Close'),
          ),
        ],
      ),
    );
  }

  Future<void> _manageCategories() async {
    await showDialog<void>(
      context: context,
      builder: (dialogContext) => AlertDialog(
        title: const Text('Task categories'),
        content: SizedBox(
          width: 420,
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              if (widget.controller.categories.isEmpty)
                const Padding(
                  padding: EdgeInsets.only(bottom: 12),
                  child: Text('Create categories such as Urgent or Gradual.'),
                ),
              ...widget.controller.categories.map(
                (category) => ListTile(
                  contentPadding: EdgeInsets.zero,
                  title: Text(category.name),
                  trailing: Wrap(
                    children: [
                      IconButton(
                        tooltip: 'Rename ${category.name}',
                        onPressed: () async {
                          final name = await _askCategoryName(category.name);
                          if (name != null) {
                            await widget.controller.renameCategory(
                              category,
                              name,
                            );
                            if (mounted) setState(() {});
                          }
                        },
                        icon: const Icon(Icons.edit_outlined),
                      ),
                      IconButton(
                        tooltip: 'Delete ${category.name}',
                        onPressed: () async {
                          final accepted = await confirmAction(
                            context,
                            title: 'Delete category?',
                            message: 'Categories with assigned tasks cannot be deleted.',
                            confirmLabel: 'Delete category',
                            destructive: true,
                          );
                          if (accepted) {
                            await widget.controller.deleteCategory(category);
                            if (mounted) setState(() {});
                          }
                        },
                        icon: const Icon(Icons.delete_outline),
                      ),
                    ],
                  ),
                ),
              ),
            ],
          ),
        ),
        actions: [
          TextButton.icon(
            onPressed: () async {
              final name = await _askCategoryName();
              if (name != null) {
                await widget.controller.createCategory(name);
                if (mounted) setState(() {});
              }
            },
            icon: const Icon(Icons.add),
            label: const Text('New category'),
          ),
          TextButton(
            onPressed: () => Navigator.of(dialogContext).pop(),
            child: const Text('Done'),
          ),
        ],
      ),
    );
  }

  Future<String?> _askCategoryName([String initial = '']) async {
    final result = await showDialog<String>(
      context: context,
      builder: (_) => _CategoryNameDialog(initial: initial),
    );
    return result == null || result.trim().isEmpty ? null : result.trim();
  }

  @override
  Widget build(BuildContext context) {
    return AnimatedBuilder(
      animation: widget.controller,
      builder: (context, _) {
        final controller = widget.controller;
        final analytics = controller.analytics;
        return Column(
          children: [
            if (controller.errorMessage != null)
              MaterialBanner(
                content: Text(controller.errorMessage!),
                actions: [
                  TextButton(
                    onPressed: controller.load,
                    child: const Text('Retry'),
                  ),
                  TextButton(
                    onPressed: controller.clearError,
                    child: const Text('Dismiss'),
                  ),
                ],
              ),
            Expanded(
              child: AsyncStatePanel(
                loading: controller.loading && analytics == null,
                errorMessage: analytics == null
                    ? controller.errorMessage
                    : null,
                isEmpty: false,
                onRetry: controller.load,
                child: RefreshIndicator(
                  onRefresh: controller.load,
                  child: ListView(
                    padding: const EdgeInsets.all(20),
                    children: [
                      Wrap(
                        spacing: 10,
                        runSpacing: 8,
                        crossAxisAlignment: WrapCrossAlignment.center,
                        children: [
                          Text(
                            'Your tasks',
                            style: Theme.of(context).textTheme.headlineSmall,
                          ),
                          FilledButton.icon(
                            onPressed: controller.saving
                                ? null
                                : () => _editTask(),
                            icon: const Icon(Icons.add),
                            label: const Text('New task'),
                          ),
                          OutlinedButton.icon(
                            onPressed: _manageCategories,
                            icon: const Icon(Icons.category_outlined),
                            label: const Text('Categories'),
                          ),
                        ],
                      ),
                      if (analytics != null) ...[
                        const SizedBox(height: 20),
                        _AnalyticsOverview(analytics: analytics),
                      ],
                      const SizedBox(height: 22),
                      Text(
                        'Tasks',
                        style: Theme.of(context).textTheme.titleLarge,
                      ),
                      const SizedBox(height: 8),
                      Wrap(
                        spacing: 8,
                        children: TaskFilter.values
                            .map(
                              (filter) => ChoiceChip(
                                label: Text(_filterLabel(filter)),
                                selected: controller.filter == filter,
                                onSelected: (_) => controller.setFilter(filter),
                              ),
                            )
                            .toList(),
                      ),
                      const SizedBox(height: 12),
                      if (controller.visibleTasks.isEmpty)
                        Card(
                          child: Padding(
                            padding: const EdgeInsets.all(24),
                            child: Column(
                              children: [
                                const Icon(
                                  Icons.check_circle_outline,
                                  size: 36,
                                ),
                                const SizedBox(height: 8),
                                Text(
                                  controller.tasks.isEmpty
                                      ? 'No tasks yet. Create your first task to get started.'
                                      : 'No tasks match this view.',
                                  textAlign: TextAlign.center,
                                ),
                              ],
                            ),
                          ),
                        )
                      else
                        ...controller.visibleTasks.map(
                          (task) => _TaskCard(
                            task: task,
                            categoryName: _categoryName(task.categoryId),
                            timezone: widget.timezone,
                            saving: controller.saving,
                            onEdit: () => _editTask(task),
                            onComplete: () => _complete(task),
                            onCancel: () => _cancel(task),
                            onDelete: () => _delete(task),
                            onHistory: () => _showHistory(task),
                          ),
                        ),
                      if (analytics != null) ...[
                        const SizedBox(height: 22),
                        _HistoryChart(analytics: analytics),
                      ],
                    ],
                  ),
                ),
              ),
            ),
          ],
        );
      },
    );
  }

  String? _categoryName(int? id) {
    if (id == null) return null;
    for (final category in widget.controller.categories) {
      if (category.id == id) return category.name;
    }
    return null;
  }
}

class _TaskCard extends StatelessWidget {
  const _TaskCard({
    required this.task,
    required this.categoryName,
    required this.timezone,
    required this.saving,
    required this.onEdit,
    required this.onComplete,
    required this.onCancel,
    required this.onDelete,
    required this.onHistory,
  });

  final TaskRecord task;
  final String? categoryName;
  final String timezone;
  final bool saving;
  final VoidCallback onEdit;
  final VoidCallback onComplete;
  final VoidCallback onCancel;
  final VoidCallback onDelete;
  final VoidCallback onHistory;

  @override
  Widget build(BuildContext context) {
    final canComplete =
        task.status == TaskStatus.pending ||
        task.status == TaskStatus.inProgress;
    return Card(
      child: ListTile(
        title: Text(task.title),
        subtitle: Padding(
          padding: const EdgeInsets.only(top: 5),
          child: Wrap(
            spacing: 12,
            runSpacing: 3,
            children: [
              Text(_statusLabel(task.status)),
              if (categoryName != null) Text(categoryName!),
              if (task.dueAt != null)
                Text('Due ${_formatDue(task.dueAt, timezone)}'),
              if (task.estimatedDurationMinutes != null)
                Text('${task.estimatedDurationMinutes} min'),
            ],
          ),
        ),
        trailing: Wrap(
          spacing: 0,
          children: [
            IconButton(
              tooltip: 'Edit task',
              onPressed: saving ? null : onEdit,
              icon: const Icon(Icons.edit_outlined),
            ),
            if (canComplete)
              IconButton(
                tooltip: 'Complete task',
                onPressed: saving ? null : onComplete,
                icon: const Icon(Icons.check_circle_outline),
              ),
            PopupMenuButton<String>(
              tooltip: 'More task actions',
              onSelected: (value) {
                if (value == 'cancel') onCancel();
                if (value == 'delete') onDelete();
                if (value == 'history') onHistory();
              },
              itemBuilder: (context) => [
                const PopupMenuItem(
                  value: 'history',
                  child: Text('View history'),
                ),
                if (canComplete)
                  const PopupMenuItem(
                    value: 'cancel',
                    child: Text('Cancel task'),
                  ),
                const PopupMenuItem(
                  value: 'delete',
                  child: Text('Remove task'),
                ),
              ],
            ),
          ],
        ),
      ),
    );
  }
}

class _AnalyticsOverview extends StatelessWidget {
  const _AnalyticsOverview({required this.analytics});
  final TaskAnalytics analytics;

  @override
  Widget build(BuildContext context) {
    final metrics = <(String, int)>[
      ('Created', analytics.totalTasksCreated),
      ('Active', analytics.activeTasks),
      ('Pending', analytics.pending),
      ('In progress', analytics.inProgress),
      ('Completed', analytics.completed),
      ('Cancelled', analytics.cancelled),
      ('Overdue', analytics.overdue),
    ];
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Wrap(
          spacing: 10,
          runSpacing: 10,
          children: metrics
              .map(
                (item) => SizedBox(
                  width: 130,
                  child: Card(
                    child: Padding(
                      padding: const EdgeInsets.all(14),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(
                            item.$2.toString(),
                            style: Theme.of(context).textTheme.headlineSmall,
                          ),
                          Text(item.$1),
                        ],
                      ),
                    ),
                  ),
                ),
              )
              .toList(),
        ),
        const SizedBox(height: 8),
        Text(
          'Completion: ${analytics.completionPercentage.toStringAsFixed(1)}% '
          '(completed ÷ non-cancelled, non-removed tasks).',
          style: Theme.of(context).textTheme.bodySmall,
        ),
        if (analytics.categories.isNotEmpty) ...[
          const SizedBox(height: 16),
          Text(
            'Category progress',
            style: Theme.of(context).textTheme.titleMedium,
          ),
          const SizedBox(height: 6),
          ...analytics.categories.map<Widget>(
            (category) => Padding(
              padding: const EdgeInsets.symmetric(vertical: 5),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    '${category.categoryName}: ${category.completed}/${category.total} completed',
                  ),
                  LinearProgressIndicator(
                    value: category.completionPercentage / 100,
                    minHeight: 6,
                  ),
                ],
              ),
            ),
          ),
        ],
        if (analytics.frequentlyRescheduledTasks.isNotEmpty)
          Padding(
            padding: const EdgeInsets.only(top: 10),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  'Frequently rescheduled',
                  style: Theme.of(context).textTheme.titleSmall,
                ),
                ...analytics.frequentlyRescheduledTasks.map(
                  (item) => Text(
                    '${item.title}: ${item.rescheduleCount} schedule changes',
                  ),
                ),
              ],
            ),
          ),
      ],
    );
  }
}

class _HistoryChart extends StatelessWidget {
  const _HistoryChart({required this.analytics});
  final TaskAnalytics analytics;

  @override
  Widget build(BuildContext context) {
    final history = analytics.history;
    final maximum = history.fold<int>(
      1,
      (max, bucket) => [
        max,
        bucket.created,
        bucket.completed,
      ].reduce((a, b) => a > b ? a : b),
    );
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              'Task activity by ${analytics.granularity == 'weekly' ? 'week' : 'month'}',
              style: Theme.of(context).textTheme.titleMedium,
            ),
            const SizedBox(height: 14),
            SizedBox(
              height: 140,
              child: ListView.builder(
                scrollDirection: Axis.horizontal,
                itemCount: history.length,
                itemBuilder: (context, index) {
                  final bucket = history[index];
                  final created = bucket.created;
                  final completed = bucket.completed;
                  return SizedBox(
                    width: 72,
                    child: Column(
                      mainAxisAlignment: MainAxisAlignment.end,
                      children: [
                        Text(
                          '$created / $completed',
                          style: Theme.of(context).textTheme.labelSmall,
                        ),
                        const SizedBox(height: 4),
                        Row(
                          mainAxisAlignment: MainAxisAlignment.center,
                          crossAxisAlignment: CrossAxisAlignment.end,
                          children: [
                            _bar(
                              context,
                              created,
                              maximum,
                              Theme.of(context).colorScheme.primary,
                            ),
                            const SizedBox(width: 4),
                            _bar(
                              context,
                              completed,
                              maximum,
                              Theme.of(context).colorScheme.tertiary,
                            ),
                          ],
                        ),
                        const SizedBox(height: 5),
                        Text(
                          _monthDay(bucket.periodStart),
                          style: Theme.of(context).textTheme.labelSmall,
                        ),
                      ],
                    ),
                  );
                },
              ),
            ),
            const SizedBox(height: 8),
            const Text(
              'Bars show tasks created (blue) and completion events (green). Older tasks have no recorded completion date unless completed after lifecycle tracking began.',
            ),
          ],
        ),
      ),
    );
  }

  Widget _bar(BuildContext context, int value, int maximum, Color color) =>
      Container(
        width: 12,
        height: value == 0 ? 2 : 90 * value / maximum,
        decoration: BoxDecoration(
          color: color,
          borderRadius: BorderRadius.circular(4),
        ),
      );
}

class _TaskFormDialog extends StatefulWidget {
  const _TaskFormDialog({
    required this.task,
    required this.categories,
    required this.timezone,
  });
  final TaskRecord? task;
  final List<TaskCategory> categories;
  final String timezone;

  @override
  State<_TaskFormDialog> createState() => _TaskFormDialogState();
}

class _CategoryNameDialog extends StatefulWidget {
  const _CategoryNameDialog({required this.initial});

  final String initial;

  @override
  State<_CategoryNameDialog> createState() => _CategoryNameDialogState();
}

class _CategoryNameDialogState extends State<_CategoryNameDialog> {
  late final TextEditingController _name;

  @override
  void initState() {
    super.initState();
    _name = TextEditingController(text: widget.initial);
  }

  @override
  void dispose() {
    _name.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => AlertDialog(
    title: Text(widget.initial.isEmpty ? 'New category' : 'Rename category'),
    content: TextField(
      controller: _name,
      autofocus: true,
      maxLength: 80,
      decoration: const InputDecoration(labelText: 'Category name'),
    ),
    actions: [
      TextButton(
        onPressed: () => Navigator.pop(context),
        child: const Text('Cancel'),
      ),
      FilledButton(
        onPressed: () => Navigator.pop(context, _name.text.trim()),
        child: const Text('Save'),
      ),
    ],
  );
}

class _TaskFormDialogState extends State<_TaskFormDialog> {
  final _formKey = GlobalKey<FormState>();
  late final TextEditingController _title;
  late final TextEditingController _description;
  late final TextEditingController _duration;
  late String _priority;
  int? _categoryId;
  DateTime? _wallDue;

  @override
  void initState() {
    super.initState();
    final task = widget.task;
    _title = TextEditingController(text: task?.title ?? '');
    _description = TextEditingController(text: task?.description ?? '');
    _duration = TextEditingController(
      text: task?.estimatedDurationMinutes?.toString() ?? '',
    );
    _priority = task?.priority.name ?? 'normal';
    _categoryId = task?.categoryId;
    final localDue = task?.dueAt == null
        ? null
        : accountTimeFromUtc(task!.dueAt!, widget.timezone);
    if (localDue != null) {
      _wallDue = DateTime(
        localDue.year,
        localDue.month,
        localDue.day,
        localDue.hour,
        localDue.minute,
      );
    }
  }

  @override
  void dispose() {
    _title.dispose();
    _description.dispose();
    _duration.dispose();
    super.dispose();
  }

  Future<void> _pickDue() async {
    if (widget.task?.status == TaskStatus.completed ||
        widget.task?.status == TaskStatus.cancelled) {
      return;
    }
    final now = accountTimeNow(widget.timezone);
    final initial =
        _wallDue ??
        DateTime(now.year, now.month, now.day, now.hour, now.minute);
    final date = await showDatePicker(
      context: context,
      initialDate: DateTime(initial.year, initial.month, initial.day),
      firstDate: DateTime(2000),
      lastDate: DateTime(2100),
    );
    if (date == null || !mounted) return;
    final time = await showTimePicker(
      context: context,
      initialTime: TimeOfDay(hour: initial.hour, minute: initial.minute),
    );
    if (time == null) return;
    setState(
      () => _wallDue = DateTime(
        date.year,
        date.month,
        date.day,
        time.hour,
        time.minute,
      ),
    );
  }

  void _save() {
    final duration = int.tryParse(_duration.text.trim());
    if (!_formKey.currentState!.validate()) return;
    Navigator.of(context).pop(
      _TaskDraft(
        title: _title.text.trim(),
        description: _description.text.trim().isEmpty
            ? null
            : _description.text.trim(),
        categoryId: _categoryId,
        priority: _priority,
        dueAt: _wallDue == null
            ? null
            : accountWallTimeToUtc(_wallDue!, widget.timezone),
        duration: duration,
      ),
    );
  }

  @override
  Widget build(BuildContext context) => AlertDialog(
    title: Text(widget.task == null ? 'New task' : 'Edit task'),
    content: SizedBox(
      width: 440,
      child: SingleChildScrollView(
        child: Form(
          key: _formKey,
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              TextFormField(
                controller: _title,
                autofocus: true,
                maxLength: 200,
                decoration: const InputDecoration(labelText: 'Title *'),
                validator: (value) => value == null || value.trim().isEmpty
                    ? 'Enter a title'
                    : null,
              ),
              TextField(
                controller: _description,
                maxLines: 3,
                decoration: const InputDecoration(labelText: 'Description'),
              ),
              const SizedBox(height: 12),
              DropdownButtonFormField<int?>(
                initialValue: _categoryId,
                decoration: const InputDecoration(labelText: 'Category'),
                items: [
                  const DropdownMenuItem<int?>(
                    value: null,
                    child: Text('Uncategorized'),
                  ),
                  ...widget.categories.map(
                    (category) => DropdownMenuItem<int?>(
                      value: category.id,
                      child: Text(category.name),
                    ),
                  ),
                ],
                onChanged: (value) => setState(() => _categoryId = value),
              ),
              const SizedBox(height: 12),
              DropdownButtonFormField<String>(
                initialValue: _priority,
                decoration: const InputDecoration(labelText: 'Priority'),
                items: const [
                  DropdownMenuItem(value: 'low', child: Text('Low')),
                  DropdownMenuItem(value: 'normal', child: Text('Normal')),
                  DropdownMenuItem(value: 'high', child: Text('High')),
                ],
                onChanged: (value) =>
                    setState(() => _priority = value ?? 'normal'),
              ),
              TextFormField(
                controller: _duration,
                keyboardType: TextInputType.number,
                decoration: const InputDecoration(
                  labelText: 'Estimated duration (minutes)',
                ),
                validator: (value) {
                  if (value == null || value.trim().isEmpty) return null;
                  final minutes = int.tryParse(value.trim());
                  return minutes == null || minutes <= 0
                      ? 'Enter a positive whole number'
                      : null;
                },
              ),
              const SizedBox(height: 8),
              Row(
                children: [
                  Expanded(
                    child: Text(
                      _wallDue == null
                          ? 'No deadline'
                          : '${_formatWall(_wallDue!)} (${widget.timezone})',
                    ),
                  ),
                  if (widget.task == null ||
                      widget.task?.status == TaskStatus.pending ||
                      widget.task?.status == TaskStatus.inProgress)
                    TextButton(
                      onPressed: _pickDue,
                      child: const Text('Set date and time'),
                    ),
                  if (_wallDue != null &&
                      (widget.task == null ||
                          widget.task?.status == TaskStatus.pending ||
                          widget.task?.status == TaskStatus.inProgress))
                    IconButton(
                      tooltip: 'Clear deadline',
                      onPressed: () => setState(() => _wallDue = null),
                      icon: const Icon(Icons.clear),
                    ),
                ],
              ),
              const Text(
                'The deadline uses your account timezone. Changes to an existing deadline require confirmation.',
              ),
            ],
          ),
        ),
      ),
    ),
    actions: [
      TextButton(
        onPressed: () => Navigator.pop(context),
        child: const Text('Cancel'),
      ),
      FilledButton(onPressed: _save, child: const Text('Save task')),
    ],
  );
}

class _TaskDraft {
  const _TaskDraft({
    required this.title,
    required this.description,
    required this.categoryId,
    required this.priority,
    required this.dueAt,
    required this.duration,
  });
  final String title;
  final String? description;
  final int? categoryId;
  final String priority;
  final DateTime? dueAt;
  final int? duration;
}

String _filterLabel(TaskFilter filter) => switch (filter) {
  TaskFilter.allActive => 'Active',
  TaskFilter.pending => 'Pending',
  TaskFilter.inProgress => 'In progress',
  TaskFilter.overdue => 'Overdue',
  TaskFilter.completed => 'Completed',
  TaskFilter.cancelled => 'Cancelled',
};

String _statusLabel(TaskStatus status) => switch (status) {
  TaskStatus.pending => 'Pending',
  TaskStatus.inProgress => 'In progress',
  TaskStatus.completed => 'Completed',
  TaskStatus.cancelled => 'Cancelled',
};

String _formatDue(DateTime? value, String timezone) {
  if (value == null) return 'No deadline';
  return _formatWall(accountTimeFromUtc(value, timezone));
}

String _formatWall(DateTime value) =>
    '${value.year.toString().padLeft(4, '0')}-'
    '${value.month.toString().padLeft(2, '0')}-'
    '${value.day.toString().padLeft(2, '0')} '
    '${value.hour.toString().padLeft(2, '0')}:${value.minute.toString().padLeft(2, '0')}';

String _monthDay(DateTime value) => '${value.month}/${value.day}';
