import 'package:material_ui/material_ui.dart';

import '../../../core/time/user_timezone.dart';
import '../application/routine_controller.dart';
import '../domain/routine.dart';
import '../domain/routine_occurrence.dart';

class RoutinePage extends StatefulWidget {
  const RoutinePage({
    required this.controller,
    required this.timezone,
    super.key,
  });
  final RoutineController controller;
  final String timezone;

  @override
  State<RoutinePage> createState() => _RoutinePageState();
}

class _RoutinePageState extends State<RoutinePage> {
  late final DateTime _rangeStart = _dateOnly(accountTimeNow(widget.timezone));
  late final DateTime _rangeEnd = _rangeStart.add(const Duration(days: 13));

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) {
      widget.controller.load();
      _loadOccurrences();
    });
  }

  String _dateString(DateTime value) =>
      '${value.year.toString().padLeft(4, '0')}-'
      '${value.month.toString().padLeft(2, '0')}-'
      '${value.day.toString().padLeft(2, '0')}';

  DateTime _dateOnly(DateTime value) =>
      DateTime(value.year, value.month, value.day);

  Future<void> _loadOccurrences() => widget.controller.loadOccurrences(
    startDate: _dateString(_rangeStart),
    endDate: _dateString(_rangeEnd),
  );

  Future<void> _generateUpcoming() async {
    await widget.controller.generateOccurrences(
      startDate: _dateString(_rangeStart),
      endDate: _dateString(_rangeEnd),
    );
  }

  Future<void> _edit(RoutineRecord routine) async {
    final result = await showDialog<Map<String, Object?>>(
      context: context,
      builder: (_) => _RoutineFormDialog(initialRoutine: routine),
    );
    if (result == null || (result['title'] as String).trim().isEmpty) return;
    await widget.controller.update(routine, result);
    await _generateUpcoming();
  }

  Future<void> _toggle(RoutineRecord routine) async {
    await widget.controller.toggle(routine);
    await _generateUpcoming();
  }

  Future<void> _remove(RoutineRecord routine) async {
    await widget.controller.remove(routine);
    await _loadOccurrences();
  }

  Future<void> _create() async {
    final result = await showDialog<Map<String, Object?>>(
      context: context,
      builder: (_) => const _RoutineFormDialog(),
    );
    if (result == null || (result['title'] as String).trim().isEmpty) return;
    await widget.controller.create(
      title: (result['title'] as String).trim(),
      weekdays: result['weekdays'] as List<int>,
      startTime: result['start_time'] as String,
      endTime: result['end_time'] as String?,
      timezone: widget.timezone,
      recurrenceRule: result['recurrence_rule'] as String,
      startDate: result['start_date'] as String?,
      endDate: result['end_date'] as String?,
      description: result['description'] as String?,
    );
    await _generateUpcoming();
  }

  @override
  Widget build(BuildContext context) => AnimatedBuilder(
    animation: widget.controller,
    builder: (context, _) => Scaffold(
      appBar: AppBar(
        title: const Text('Routines'),
        actions: [
          IconButton(
            tooltip: 'Add routine',
            onPressed: _create,
            icon: const Icon(Icons.add),
          ),
        ],
      ),
      body: widget.controller.loading
          ? const Center(child: CircularProgressIndicator())
          : widget.controller.errorMessage != null
          ? Center(child: Text(widget.controller.errorMessage!))
          : ListView(
              padding: const EdgeInsets.all(16),
              children: [
                Text(
                  'Your routines',
                  style: Theme.of(context).textTheme.titleLarge,
                ),
                const SizedBox(height: 8),
                if (widget.controller.routines.isEmpty)
                  const Card(
                    child: Padding(
                      padding: EdgeInsets.all(20),
                      child: Text('No routines yet. Add one to get started.'),
                    ),
                  )
                else
                  ...widget.controller.routines.map(_routineCard),
                const SizedBox(height: 24),
                Row(
                  children: [
                    Expanded(
                      child: Text(
                        'Upcoming occurrences',
                        style: Theme.of(context).textTheme.titleLarge,
                      ),
                    ),
                    TextButton.icon(
                      onPressed: _generateUpcoming,
                      icon: const Icon(Icons.auto_awesome),
                      label: const Text('Generate 14 days'),
                    ),
                  ],
                ),
                Text(
                  '${_dateString(_rangeStart)} to ${_dateString(_rangeEnd)} · ${widget.timezone}',
                  style: Theme.of(context).textTheme.bodySmall,
                ),
                const SizedBox(height: 8),
                if (widget.controller.occurrences.isEmpty)
                  const Card(
                    child: Padding(
                      padding: EdgeInsets.all(20),
                      child: Text(
                        'No saved occurrences in this range. Generate them to manage individual days.',
                      ),
                    ),
                  )
                else
                  ...widget.controller.occurrences.map(_occurrenceCard),
              ],
            ),
    ),
  );

  Widget _routineCard(RoutineRecord routine) => Card(
    child: ListTile(
      title: Text(routine.title),
      subtitle: Text(
        '${_recurrenceLabel(routine.recurrenceRule)} · '
        '${routine.startTime}${routine.endTime == null ? '' : ' – ${routine.endTime}'}\n'
        '${routine.startDate ?? 'No start date'} → ${routine.endDate ?? 'No end date'}',
      ),
      isThreeLine: true,
      leading: Icon(
        routine.isActive ? Icons.repeat : Icons.pause_circle_outline,
      ),
      trailing: Wrap(
        children: [
          Switch(value: routine.isActive, onChanged: (_) => _toggle(routine)),
          IconButton(
            tooltip: 'Edit routine',
            icon: const Icon(Icons.edit_outlined),
            onPressed: () => _edit(routine),
          ),
          IconButton(
            tooltip: 'Delete routine',
            icon: const Icon(Icons.delete_outline),
            onPressed: () => _remove(routine),
          ),
        ],
      ),
    ),
  );

  Widget _occurrenceCard(RoutineOccurrenceRecord occurrence) {
    RoutineRecord? routine;
    for (final item in widget.controller.routines) {
      if (item.id == occurrence.routineId) {
        routine = item;
        break;
      }
    }
    final localStart = accountTimeFromUtc(occurrence.startsAt, widget.timezone);
    final localEnd = occurrence.endsAt == null
        ? null
        : accountTimeFromUtc(occurrence.endsAt!, widget.timezone);
    final timeLabel =
        '${_clock(localStart)}'
        '${localEnd == null ? '' : ' – ${_clock(localEnd)}'}';
    return Card(
      child: ListTile(
        title: Text(routine?.title ?? 'Routine #${occurrence.routineId}'),
        subtitle: Text(
          '${_dateString(occurrence.localDate)} · $timeLabel · ${occurrence.status}',
        ),
        trailing: occurrence.status == 'scheduled'
            ? Wrap(
                children: [
                  IconButton(
                    tooltip: 'Mark completed',
                    onPressed: () => widget.controller.updateOccurrence(
                      occurrence,
                      'completed',
                    ),
                    icon: const Icon(Icons.check_circle_outline),
                  ),
                  IconButton(
                    tooltip: 'Skip occurrence',
                    onPressed: () => widget.controller.updateOccurrence(
                      occurrence,
                      'skipped',
                    ),
                    icon: const Icon(Icons.skip_next),
                  ),
                ],
              )
            : null,
      ),
    );
  }

  String _clock(DateTime value) =>
      '${value.hour.toString().padLeft(2, '0')}:'
      '${value.minute.toString().padLeft(2, '0')}';

  String _recurrenceLabel(String rule) => switch (rule) {
    'daily' => 'Every day',
    'weekdays' => 'Weekdays',
    'weekends' => 'Weekends',
    'biweekly' => 'Every two weeks',
    'monthly' => 'Monthly',
    _ => 'Weekly',
  };
}

class _RoutineFormDialog extends StatefulWidget {
  const _RoutineFormDialog({this.initialRoutine});
  final RoutineRecord? initialRoutine;

  @override
  State<_RoutineFormDialog> createState() => _RoutineFormDialogState();
}

class _RoutineFormDialogState extends State<_RoutineFormDialog> {
  static const _dayNames = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];
  static const _rules = {
    'daily': 'Every day',
    'weekly': 'Weekly',
    'weekdays': 'Weekdays',
    'weekends': 'Weekends',
    'biweekly': 'Every two weeks',
    'monthly': 'Monthly',
  };

  late final _title = TextEditingController(
    text: widget.initialRoutine?.title ?? '',
  );
  late final _description = TextEditingController(
    text: widget.initialRoutine?.description ?? '',
  );
  late final _start = TextEditingController(
    text: widget.initialRoutine?.startTime ?? '09:00:00',
  );
  late final _end = TextEditingController(
    text: widget.initialRoutine?.endTime ?? '',
  );
  late String _rule = widget.initialRoutine?.recurrenceRule ?? 'weekly';
  late Set<int> _weekdays =
      widget.initialRoutine?.weekdays.toSet() ?? {DateTime.now().weekday - 1};
  late DateTime? _startDate = widget.initialRoutine?.startDate == null
      ? null
      : DateTime.tryParse(widget.initialRoutine!.startDate!);
  late DateTime? _endDate = widget.initialRoutine?.endDate == null
      ? null
      : DateTime.tryParse(widget.initialRoutine!.endDate!);

  @override
  void dispose() {
    _title.dispose();
    _description.dispose();
    _start.dispose();
    _end.dispose();
    super.dispose();
  }

  String _dateString(DateTime value) =>
      '${value.year.toString().padLeft(4, '0')}-'
      '${value.month.toString().padLeft(2, '0')}-'
      '${value.day.toString().padLeft(2, '0')}';

  Future<void> _pickDate({required bool isStart}) async {
    final current = isStart ? _startDate : _endDate;
    final picked = await showDatePicker(
      context: context,
      initialDate: current ?? DateTime.now(),
      firstDate: DateTime(2000),
      lastDate: DateTime(2100),
    );
    if (picked == null) return;
    setState(() {
      if (isStart) {
        _startDate = picked;
      } else {
        _endDate = picked;
      }
    });
  }

  List<int> _selectedWeekdays() {
    if (_weekdays.isNotEmpty) return _weekdays.toList()..sort();
    if (_rule == 'weekdays') return [0, 1, 2, 3, 4];
    if (_rule == 'weekends') return [5, 6];
    return [DateTime.now().weekday - 1];
  }

  void _save() {
    if (_title.text.trim().isEmpty || _start.text.trim().isEmpty) return;
    if (_endDate != null &&
        _startDate != null &&
        _endDate!.isBefore(_startDate!)) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(
          content: Text('End date must not be before start date.'),
        ),
      );
      return;
    }
    final weekdays = _selectedWeekdays();
    Navigator.pop(context, <String, Object?>{
      'title': _title.text.trim(),
      'description': _description.text.trim().isEmpty
          ? null
          : _description.text.trim(),
      'start_time': _start.text.trim(),
      'end_time': _end.text.trim().isEmpty ? null : _end.text.trim(),
      'recurrence_rule': _rule,
      'weekdays': weekdays,
      'start_date': _startDate == null ? null : _dateString(_startDate!),
      'end_date': _endDate == null ? null : _dateString(_endDate!),
    });
  }

  @override
  Widget build(BuildContext context) => AlertDialog(
    title: Text(widget.initialRoutine == null ? 'New routine' : 'Edit routine'),
    content: SizedBox(
      width: 440,
      child: SingleChildScrollView(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            TextField(
              controller: _title,
              decoration: const InputDecoration(labelText: 'Title'),
            ),
            const SizedBox(height: 8),
            TextField(
              controller: _description,
              maxLines: 2,
              decoration: const InputDecoration(
                labelText: 'Description (optional)',
              ),
            ),
            const SizedBox(height: 12),
            TextField(
              controller: _start,
              decoration: const InputDecoration(
                labelText: 'Start time (HH:MM:SS)',
              ),
            ),
            const SizedBox(height: 8),
            TextField(
              controller: _end,
              decoration: const InputDecoration(
                labelText: 'End time (optional)',
              ),
            ),
            const SizedBox(height: 12),
            DropdownButtonFormField<String>(
              initialValue: _rule,
              decoration: const InputDecoration(labelText: 'Recurrence'),
              items: _rules.entries
                  .map(
                    (entry) => DropdownMenuItem(
                      value: entry.key,
                      child: Text(entry.value),
                    ),
                  )
                  .toList(),
              onChanged: (value) => setState(() {
                _rule = value ?? 'weekly';
                if (_rule == 'weekdays') {
                  _weekdays = {0, 1, 2, 3, 4};
                } else if (_rule == 'weekends') {
                  _weekdays = {5, 6};
                } else if (_rule == 'daily') {
                  _weekdays = {0, 1, 2, 3, 4, 5, 6};
                } else if (_weekdays.isEmpty) {
                  _weekdays = {DateTime.now().weekday - 1};
                }
              }),
            ),
            const SizedBox(height: 12),
            Text('Days of week', style: Theme.of(context).textTheme.labelLarge),
            Wrap(
              spacing: 4,
              children: List.generate(
                7,
                (index) => FilterChip(
                  label: Text(_dayNames[index]),
                  selected: _weekdays.contains(index),
                  onSelected: (selected) => setState(() {
                    if (selected) {
                      _weekdays.add(index);
                    } else {
                      _weekdays.remove(index);
                    }
                  }),
                ),
              ),
            ),
            const SizedBox(height: 12),
            Text('Date range', style: Theme.of(context).textTheme.labelLarge),
            Row(
              children: [
                Expanded(
                  child: Text(
                    'Start: ${_startDate == null ? 'Any date' : _dateString(_startDate!)}',
                  ),
                ),
                TextButton(
                  onPressed: () => _pickDate(isStart: true),
                  child: const Text('Choose'),
                ),
                if (_startDate != null)
                  IconButton(
                    onPressed: () => setState(() => _startDate = null),
                    icon: const Icon(Icons.clear),
                  ),
              ],
            ),
            Row(
              children: [
                Expanded(
                  child: Text(
                    'End: ${_endDate == null ? 'No end' : _dateString(_endDate!)}',
                  ),
                ),
                TextButton(
                  onPressed: () => _pickDate(isStart: false),
                  child: const Text('Choose'),
                ),
                if (_endDate != null)
                  IconButton(
                    onPressed: () => setState(() => _endDate = null),
                    icon: const Icon(Icons.clear),
                  ),
              ],
            ),
          ],
        ),
      ),
    ),
    actions: [
      TextButton(
        onPressed: () => Navigator.pop(context),
        child: const Text('Cancel'),
      ),
      FilledButton(onPressed: _save, child: const Text('Save')),
    ],
  );
}
