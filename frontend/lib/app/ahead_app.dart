import 'package:material_ui/material_ui.dart';

import '../features/auth/application/auth_controller.dart';
import '../features/auth/presentation/sign_in_page.dart';
import '../features/shell/presentation/authenticated_shell.dart';
import '../features/tasks/application/task_controller.dart';
import '../features/assistant/application/assistant_controller.dart';
import '../features/routines/application/routine_controller.dart';
import '../features/planning/application/planning_controller.dart';
import 'ahead_theme.dart';

class AheadApp extends StatelessWidget {
  const AheadApp({
    required this.authController,
    this.taskController,
    this.assistantController,
    this.routineController,
    this.planningController,
    super.key,
  });

  final AuthController authController;
  final TaskController? taskController;
  final AssistantController? assistantController;
  final RoutineController? routineController;
  final PlanningController? planningController;

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'Ahead',
      theme: buildAheadTheme(),
      home: AnimatedBuilder(
        animation: authController,
        builder: (context, _) {
          final user = authController.user;
          if (user == null) {
            taskController?.clearForLogout();
            assistantController?.clearForLogout();
            routineController?.clearForLogout();
            planningController?.clearForLogout();
            return SignInPage(controller: authController);
          }
          return AuthenticatedShell(
            userName: user.name,
            onSignOut: authController.logout,
            timezone: user.timezone,
            taskController: taskController,
            assistantController: assistantController,
            routineController: routineController,
            planningController: planningController,
          );
        },
      ),
    );
  }
}
