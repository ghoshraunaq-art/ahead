import 'package:material_ui/material_ui.dart';

import '../../tasks/application/task_controller.dart';
import '../../tasks/presentation/task_management_page.dart';
import '../../assistant/application/assistant_controller.dart';
import '../../assistant/presentation/assistant_page.dart';
import '../../routines/application/routine_controller.dart';
import '../../routines/presentation/routine_page.dart';

class AuthenticatedShell extends StatelessWidget {
  const AuthenticatedShell({
    required this.userName,
    required this.onSignOut,
    this.timezone = 'UTC',
    this.taskController,
    this.assistantController,
    this.routineController,
    super.key,
  });

  final String userName;
  final VoidCallback onSignOut;
  final String timezone;
  final TaskController? taskController;
  final AssistantController? assistantController;
  final RoutineController? routineController;

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: const Text('Ahead'),
        actions: [
          IconButton(
            key: const Key('sign-out'),
            tooltip: 'Sign out',
            onPressed: onSignOut,
            icon: const Icon(Icons.logout),
          ),
        ],
      ),
      body: taskController == null
          ? Center(
              child: Padding(
                padding: const EdgeInsets.all(24),
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Text(
                      'Welcome, $userName',
                      style: Theme.of(context).textTheme.headlineSmall,
                    ),
                    const SizedBox(height: 8),
                    const Text(
                      'The first daily planning workflow is the next step.',
                    ),
                  ],
                ),
              ),
            )
          : assistantController == null
          ? TaskManagementPage(controller: taskController!, timezone: timezone)
          : DefaultTabController(
              length: routineController == null ? 2 : 3,
              child: Column(
                children: [
                  TabBar(
                    tabs: [
                      Tab(text: 'Tasks'),
                      Tab(text: 'Assistant'),
                      if (routineController != null)
                        const Tab(text: 'Routines'),
                    ],
                  ),
                  Expanded(
                    child: TabBarView(
                      children: [
                        TaskManagementPage(
                          controller: taskController!,
                          timezone: timezone,
                        ),
                        AssistantPage(controller: assistantController!),
                        if (routineController != null)
                          RoutinePage(controller: routineController!),
                      ],
                    ),
                  ),
                ],
              ),
            ),
    );
  }
}
