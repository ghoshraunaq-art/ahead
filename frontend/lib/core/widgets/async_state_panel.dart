import 'package:material_ui/material_ui.dart';

class AsyncStatePanel extends StatelessWidget {
  const AsyncStatePanel({
    required this.loading,
    required this.errorMessage,
    required this.isEmpty,
    required this.child,
    this.emptyMessage = 'Nothing here yet.',
    this.onRetry,
    super.key,
  });

  final bool loading;
  final String? errorMessage;
  final bool isEmpty;
  final Widget child;
  final String emptyMessage;
  final VoidCallback? onRetry;

  @override
  Widget build(BuildContext context) {
    if (loading) {
      return Center(
        child: Semantics(label: 'Loading', child: CircularProgressIndicator()),
      );
    }
    if (errorMessage case final message?) {
      return Center(
        child: Padding(
          padding: const EdgeInsets.all(24),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              Text(message, textAlign: TextAlign.center),
              if (onRetry != null) ...[
                const SizedBox(height: 12),
                OutlinedButton(onPressed: onRetry, child: const Text('Retry')),
              ],
            ],
          ),
        ),
      );
    }
    if (isEmpty) return Center(child: Text(emptyMessage));
    return child;
  }
}
