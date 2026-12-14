import 'package:material_ui/material_ui.dart';

import '../application/routine_controller.dart';
import '../domain/routine.dart';

class RoutinePage extends StatefulWidget {
  const RoutinePage({required this.controller, super.key});
  final RoutineController controller;
  @override
  State<RoutinePage> createState() => _RoutinePageState();
}

class _RoutinePageState extends State<RoutinePage> {
  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback(
      (_) => widget.controller.load(),
    );
  }

  Future<void> _edit(RoutineRecord routine) async {
    final result = await showDialog<Map<String, String?>>(
      context: context,
      builder: (_) => _RoutineFormDialog(
        initialTitle: routine.title,
        initialStart: routine.startTime,
        initialEnd: routine.endTime,
      ),
    );
    if (result == null || result['title']!.trim().isEmpty) return;
    await widget.controller.update(routine, {
      'title': result['title']!.trim(),
      'start_time': result['start']!.trim(),
      'end_time': result['end']?.trim().isEmpty ?? true
          ? null
          : result['end']!.trim(),
    });
  }

  Future<void> _create() async {
    final result = await showDialog<Map<String, String?>>(
      context: context,
      builder: (_) => const _RoutineFormDialog(),
    );
    if (result != null &&
        (result['title'] ?? '').toString().trim().isNotEmpty) {
      await widget.controller.create(
        title: result['title']!.toString().trim(),
        weekdays: const [0, 1, 2, 3, 4, 5, 6],
        startTime: result['start']!.toString().trim(),
        endTime: result['end']?.toString().trim().isEmpty ?? true
            ? null
            : result['end']!.toString().trim(),
        timezone: 'UTC',
      );
    }
  }

  @override
  Widget build(BuildContext context) => AnimatedBuilder(
    animation: widget.controller,
    builder: (context, _) => Scaffold(
      appBar: AppBar(
        title: const Text('Routines'),
        actions: [IconButton(onPressed: _create, icon: const Icon(Icons.add))],
      ),
      body: widget.controller.loading
          ? const Center(child: CircularProgressIndicator())
          : widget.controller.errorMessage != null
          ? Center(child: Text(widget.controller.errorMessage!))
          : widget.controller.routines.isEmpty
          ? const Center(child: Text('No routines yet.'))
          : ListView(children: widget.controller.routines.map(_card).toList()),
    ),
  );

  Widget _card(RoutineRecord routine) => Card(
    child: ListTile(
      title: Text(routine.title),
      subtitle: Text(
        '${routine.startTime}${routine.endTime == null ? '' : ' – ${routine.endTime}'} · ${routine.timezone}',
      ),
      leading: Icon(
        routine.isActive ? Icons.repeat : Icons.pause_circle_outline,
      ),
      trailing: Wrap(
        children: [
          Switch(
            value: routine.isActive,
            onChanged: (_) => widget.controller.toggle(routine),
          ),
          IconButton(
            icon: const Icon(Icons.edit_outlined),
            onPressed: () => _edit(routine),
          ),
          IconButton(
            icon: const Icon(Icons.delete_outline),
            onPressed: () => widget.controller.remove(routine),
          ),
        ],
      ),
    ),
  );
}

class _RoutineFormDialog extends StatefulWidget {
  const _RoutineFormDialog({
    this.initialTitle = '',
    this.initialStart = '09:00:00',
    this.initialEnd,
  });
  final String initialTitle;
  final String initialStart;
  final String? initialEnd;
  @override
  State<_RoutineFormDialog> createState() => _RoutineFormDialogState();
}

class _RoutineFormDialogState extends State<_RoutineFormDialog> {
  late final _title = TextEditingController(text: widget.initialTitle);
  late final _start = TextEditingController(text: widget.initialStart);
  late final _end = TextEditingController(text: widget.initialEnd ?? '');
  @override
  void dispose() {
    _title.dispose();
    _start.dispose();
    _end.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => AlertDialog(
    title: const Text('New routine'),
    content: Column(
      mainAxisSize: MainAxisSize.min,
      children: [
        TextField(
          controller: _title,
          decoration: const InputDecoration(labelText: 'Title'),
        ),
        TextField(
          controller: _start,
          decoration: const InputDecoration(labelText: 'Start time (HH:MM:SS)'),
        ),
        TextField(
          controller: _end,
          decoration: const InputDecoration(labelText: 'End time (optional)'),
        ),
      ],
    ),
    actions: [
      TextButton(
        onPressed: () => Navigator.pop(context),
        child: const Text('Cancel'),
      ),
      FilledButton(
        onPressed: () => Navigator.pop(context, {
          'title': _title.text,
          'start': _start.text,
          'end': _end.text.isEmpty ? null : _end.text,
        }),
        child: const Text('Create'),
      ),
    ],
  );
}
