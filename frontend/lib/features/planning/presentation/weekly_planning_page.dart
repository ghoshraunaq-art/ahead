import 'package:material_ui/material_ui.dart';

import '../../../core/time/user_timezone.dart';
import '../../../core/widgets/confirm_action_dialog.dart';
import '../../tasks/application/task_controller.dart';
import '../../tasks/domain/task.dart';
import '../../routines/application/routine_controller.dart';
import '../../routines/domain/routine_occurrence.dart';
import '../application/planning_controller.dart';

class WeeklyPlanningPage extends StatefulWidget {
  const WeeklyPlanningPage({
    required this.controller,
    required this.timezone,
    required this.taskController,
    required this.routineController,
    super.key,
  });

  final PlanningController controller;
  final String timezone;
  final TaskController taskController;
  final RoutineController routineController;

  @override
  State<WeeklyPlanningPage> createState() => _WeeklyPlanningPageState();
}

class _WeeklyPlanningPageState extends State<WeeklyPlanningPage> {
  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) {
      _loadAll();
    });
  }

  Future<void> _loadAll() async {
    await widget.controller.load();
    final plan = widget.controller.weeklyPlan;
    if (plan == null || !mounted) return;
    await widget.taskController.load();
    await widget.routineController.loadOccurrences(
      startDate: plan['start_date'] as String,
      endDate: plan['end_date'] as String,
    );
  }

  List<Map<String, dynamic>> _objects(Object? value) => value is List
      ? value.whereType<Map<String, dynamic>>().toList()
      : const [];

  DateTime _local(String value) =>
      accountTimeFromUtc(DateTime.parse(value), widget.timezone);

  String _time(String value) {
    final local = _local(value);
    return '${local.hour.toString().padLeft(2, '0')}:'
        '${local.minute.toString().padLeft(2, '0')}';
  }

  TaskRecord? _findTask(int id) {
    for (final task in widget.taskController.tasks) {
      if (task.id == id) return task;
    }
    return null;
  }

  RoutineOccurrenceRecord? _findOccurrence(int id) {
    for (final occurrence in widget.routineController.occurrences) {
      if (occurrence.id == id) return occurrence;
    }
    return null;
  }

  String _dateLabel(DateTime value) =>
      '${value.year.toString().padLeft(4, '0')}-'
      '${value.month.toString().padLeft(2, '0')}-'
      '${value.day.toString().padLeft(2, '0')}';

  Future<void> _applyProposal(Map<String, dynamic> proposal) async {
    final targetType = proposal['target_type'];
    if (targetType == 'task' && proposal['entity_id'] is int) {
      final taskId = proposal['entity_id'] as int;
      final task = _findTask(taskId);
      final proposedDue = proposal['proposed_due_at'];
      if (task == null || proposedDue is! String) return;
      final dueAt = DateTime.parse(proposedDue).toUtc();
      final accepted = await confirmAction(
        context,
        title: 'Apply task deadline suggestion?',
        message:
            'Change the deadline for "${task.title}" to ${_dateLabel(_local(proposedDue))} at ${_time(proposedDue)}? This will be recorded in task history.',
        confirmLabel: 'Apply suggestion',
      );
      if (!accepted || !mounted) return;
      final updated = await widget.taskController.reschedule(
        task,
        dueAt,
        'Accepted weekly planning suggestion',
      );
      if (updated) await _loadAll();
      return;
    }

    if (targetType == 'routine_occurrence' &&
        proposal['entity_id'] is int &&
        proposal['proposed_starts_at'] is String) {
      final occurrenceId = proposal['entity_id'] as int;
      final occurrence = _findOccurrence(occurrenceId);
      if (occurrence == null) return;
      final start = DateTime.parse(proposal['proposed_starts_at'] as String)
          .toUtc();
      final endValue = proposal['proposed_ends_at'];
      final end = endValue is String ? DateTime.parse(endValue).toUtc() : null;
      final accepted = await confirmAction(
        context,
        title: 'Move this routine occurrence?',
        message:
            'Move "${proposal['title']}" to ${_time(proposal['proposed_starts_at'] as String)} on ${proposal['local_date']}? The recurring routine itself will not change.',
        confirmLabel: 'Move occurrence',
      );
      if (!accepted || !mounted) return;
      final updated = await widget.routineController.rescheduleOccurrence(
        occurrence,
        startsAt: start,
        endsAt: end,
      );
      if (updated) await widget.controller.load();
    }
  }

  String _minutes(Object? value) {
    final minutes = value is int ? value : 0;
    final hours = minutes ~/ 60;
    final remainder = minutes % 60;
    if (hours == 0) return '${remainder}m';
    if (remainder == 0) return '${hours}h';
    return '${hours}h ${remainder}m';
  }

  @override
  Widget build(BuildContext context) => AnimatedBuilder(
    animation: widget.controller,
    builder: (context, _) {
      final controller = widget.controller;
      if (controller.loading && controller.weeklyPlan == null) {
        return const Center(child: CircularProgressIndicator());
      }
      if (controller.errorMessage != null && controller.weeklyPlan == null) {
        return Center(
          child: Padding(
            padding: const EdgeInsets.all(24),
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                Text(controller.errorMessage!),
                const SizedBox(height: 12),
                FilledButton(
                  onPressed: _loadAll,
                  child: const Text('Try again'),
                ),
              ],
            ),
          ),
        );
      }
      final plan = controller.weeklyPlan;
      if (plan == null) return const Center(child: Text('No weekly plan.'));
      final days = _objects(plan['days']);
      final proposals = _objects(plan['reschedule_proposals']);
      final unscheduled = _objects(plan['unscheduled_tasks']);

      return RefreshIndicator(
        onRefresh: _loadAll,
        child: ListView(
          padding: const EdgeInsets.all(16),
          children: [
            Row(
              children: [
                Expanded(
                  child: Text(
                    'Weekly plan',
                    style: Theme.of(context).textTheme.headlineSmall,
                  ),
                ),
                IconButton(
                  tooltip: 'Refresh weekly plan',
                  onPressed: _loadAll,
                  icon: const Icon(Icons.refresh),
                ),
              ],
            ),
            Text(
              '${plan['start_date']} – ${plan['end_date']} · ${widget.timezone}',
              style: Theme.of(context).textTheme.bodySmall,
            ),
            const SizedBox(height: 12),
            Wrap(
              spacing: 8,
              runSpacing: 8,
              children: [
                _summaryCard(
                  'Free time',
                  _minutes(plan['total_free_minutes']),
                  Icons.hourglass_empty,
                ),
                _summaryCard(
                  'Task time',
                  _minutes(plan['total_scheduled_task_minutes']),
                  Icons.task_alt,
                ),
                _summaryCard(
                  'Conflicts',
                  '${plan['conflict_count'] ?? 0}',
                  Icons.warning_amber_outlined,
                ),
              ],
            ),
            const SizedBox(height: 20),
            Text(
              'Daily schedules',
              style: Theme.of(context).textTheme.titleLarge,
            ),
            const SizedBox(height: 8),
            ...days.map(_dayCard),
            const SizedBox(height: 20),
            Text(
              'Rescheduling suggestions',
              style: Theme.of(context).textTheme.titleLarge,
            ),
            if (proposals.isEmpty)
              const Card(
                child: Padding(
                  padding: EdgeInsets.all(16),
                  child: Text('No rescheduling suggestions for this week.'),
                ),
              )
            else
              ...proposals.map(_proposalCard),
            const SizedBox(height: 20),
            Text(
              'Tasks without a weekly slot',
              style: Theme.of(context).textTheme.titleLarge,
            ),
            if (unscheduled.isEmpty)
              const Card(
                child: Padding(
                  padding: EdgeInsets.all(16),
                  child: Text('All eligible tasks fit into the weekly plan.'),
                ),
              )
            else
              ...unscheduled.map(
                (task) => Card(
                  child: ListTile(
                    leading: const Icon(Icons.schedule),
                    title: Text(task['title'] as String? ?? 'Untitled task'),
                    subtitle: Text(
                      (task['explanation'] as String?) ??
                          'No suitable interval was found.',
                    ),
                  ),
                ),
              ),
          ],
        ),
      );
    },
  );

  Widget _summaryCard(String title, String value, IconData icon) => SizedBox(
    width: 170,
    child: Card(
      child: Padding(
        padding: const EdgeInsets.all(14),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Icon(icon),
            const SizedBox(height: 8),
            Text(value, style: Theme.of(context).textTheme.titleLarge),
            Text(title, style: Theme.of(context).textTheme.bodySmall),
          ],
        ),
      ),
    ),
  );

  Widget _dayCard(Map<String, dynamic> day) {
    final events = _objects(day['events']);
    final routines = _objects(day['routine_occurrences']);
    final tasks = _objects(day['scheduled_tasks']);
    final conflicts = _objects(day['conflicts']);
    final free = _objects(day['free_intervals']);
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(14),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              day['plan_date'] as String? ?? 'Unknown date',
              style: Theme.of(context).textTheme.titleMedium,
            ),
            Text(
              '${free.length} free interval(s) · ${tasks.length} task(s) scheduled',
              style: Theme.of(context).textTheme.bodySmall,
            ),
            if (events.isEmpty && routines.isEmpty && tasks.isEmpty)
              const Padding(
                padding: EdgeInsets.only(top: 8),
                child: Text('No fixed events, routines, or task blocks.'),
              ),
            ...events.map(
              (event) => _scheduleLine(
                Icons.event,
                event['title'] as String? ?? 'Event',
                '${_time(event['starts_at'] as String)}'
                '${event['ends_at'] is String ? ' – ${_time(event['ends_at'] as String)}' : ''}',
              ),
            ),
            ...routines.map(
              (routine) => _scheduleLine(
                Icons.repeat,
                routine['title'] as String? ?? 'Routine',
                '${_time(routine['starts_at'] as String)}'
                '${routine['ends_at'] is String ? ' – ${_time(routine['ends_at'] as String)}' : ''}'
                ' · ${routine['status']}',
              ),
            ),
            ...tasks.map(
              (task) => _scheduleLine(
                Icons.task_alt,
                task['title'] as String? ?? 'Task',
                '${_time(task['starts_at'] as String)}'
                ' – ${_time(task['ends_at'] as String)}',
              ),
            ),
            if (conflicts.isNotEmpty) ...[
              const Divider(),
              ...conflicts.map(
                (conflict) => _scheduleLine(
                  Icons.warning_amber,
                  conflict['conflict_type'] as String? ?? 'Conflict',
                  conflict['message'] as String? ?? '',
                ),
              ),
            ],
          ],
        ),
      ),
    );
  }

  Widget _scheduleLine(IconData icon, String title, String subtitle) => Padding(
    padding: const EdgeInsets.only(top: 10),
    child: Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Icon(icon, size: 18),
        const SizedBox(width: 10),
        Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(title),
              Text(subtitle, style: Theme.of(context).textTheme.bodySmall),
            ],
          ),
        ),
      ],
    ),
  );

  Widget _proposalCard(Map<String, dynamic> proposal) {
    final proposedDue = proposal['proposed_due_at'];
    final task = proposal['entity_id'] is int
        ? _findTask(proposal['entity_id'] as int)
        : null;
    final canApplyTask =
        proposal['target_type'] == 'task' &&
        task != null &&
        task.dueAt != null &&
        proposedDue is String &&
        !task.dueAt!.isAtSameMomentAs(DateTime.parse(proposedDue).toUtc());
    final canApplyRoutine =
        proposal['target_type'] == 'routine_occurrence' &&
        proposal['entity_id'] is int &&
        proposal['proposed_starts_at'] is String &&
        widget.routineController.occurrences.any(
          (item) => item.id == proposal['entity_id'],
        );
    return Card(
      child: ListTile(
        leading: const Icon(Icons.lightbulb_outline),
        title: Text(proposal['title'] as String? ?? 'Schedule suggestion'),
        subtitle: Text(
          proposal['explanation'] as String? ??
              'Review this suggestion before changing your schedule.',
        ),
        trailing: canApplyTask || canApplyRoutine
            ? TextButton(
                onPressed: () => _applyProposal(proposal),
                child: const Text('Apply'),
              )
            : null,
      ),
    );
  }
}
