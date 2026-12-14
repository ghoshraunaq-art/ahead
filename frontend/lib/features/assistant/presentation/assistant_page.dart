import 'package:material_ui/material_ui.dart';

import '../application/assistant_controller.dart';
import '../domain/assistant.dart';

class AssistantPage extends StatefulWidget {
  const AssistantPage({required this.controller, super.key});

  final AssistantController controller;

  @override
  State<AssistantPage> createState() => _AssistantPageState();
}

class _AssistantPageState extends State<AssistantPage> {
  final _input = TextEditingController();

  @override
  void dispose() {
    _input.dispose();
    super.dispose();
  }

  Future<void> _send() async {
    final value = _input.text;
    _input.clear();
    await widget.controller.send(value);
  }

  Future<void> _edit(int index, AssistantDraftItem item) async {
    final title = await showDialog<String>(
      context: context,
      builder: (dialogContext) => _DraftEditorDialog(initialTitle: item.title),
    );
    if (title != null && title.trim().isNotEmpty) {
      await widget.controller.editItem(index, title);
    }
  }

  @override
  Widget build(BuildContext context) {
    return AnimatedBuilder(
      animation: widget.controller,
      builder: (context, _) {
        final controller = widget.controller;
        return Scaffold(
          appBar: AppBar(title: const Text('Ahead assistant')),
          body: Column(
            children: [
              if (controller.errorMessage != null)
                MaterialBanner(
                  content: Text(controller.errorMessage!),
                  actions: [
                    TextButton(
                      onPressed: controller.clearError,
                      child: const Text('Dismiss'),
                    ),
                  ],
                ),
              Expanded(
                child: ListView(
                  padding: const EdgeInsets.all(16),
                  children: [
                    if (controller.messages.isEmpty)
                      const Padding(
                        padding: EdgeInsets.symmetric(vertical: 48),
                        child: Center(
                          child: Text('Tell Ahead what you need to organise.'),
                        ),
                      ),
                    ...controller.messages.map(_messageBubble),
                    if (controller.draft != null) _draftCard(controller.draft!),
                    if (controller.sending) const LinearProgressIndicator(),
                  ],
                ),
              ),
              SafeArea(
                child: Padding(
                  padding: const EdgeInsets.all(12),
                  child: Row(
                    children: [
                      Expanded(
                        child: TextField(
                          controller: _input,
                          minLines: 1,
                          maxLines: 4,
                          onSubmitted: (_) => _send(),
                          decoration: const InputDecoration(
                            hintText: 'What should Ahead organise?',
                            border: OutlineInputBorder(),
                          ),
                        ),
                      ),
                      const SizedBox(width: 8),
                      IconButton.filled(
                        tooltip: 'Send message',
                        onPressed: controller.sending ? null : _send,
                        icon: const Icon(Icons.send),
                      ),
                    ],
                  ),
                ),
              ),
            ],
          ),
        );
      },
    );
  }

  Widget _messageBubble(AssistantMessage message) => Align(
    alignment: message.fromUser ? Alignment.centerRight : Alignment.centerLeft,
    child: Container(
      constraints: const BoxConstraints(maxWidth: 640),
      margin: const EdgeInsets.only(bottom: 10),
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: message.fromUser
            ? Theme.of(context).colorScheme.primaryContainer
            : Theme.of(context).colorScheme.surfaceContainerHighest,
        borderRadius: BorderRadius.circular(16),
      ),
      child: Text(message.text),
    ),
  );

  Widget _draftCard(AssistantDraft draft) => Card(
    margin: const EdgeInsets.only(bottom: 16),
    child: Padding(
      padding: const EdgeInsets.all(16),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const Text(
            'Review this draft',
            style: TextStyle(fontWeight: FontWeight.bold),
          ),
          const SizedBox(height: 8),
          ...draft.items.asMap().entries.map((entry) {
            final item = entry.value;
            return ListTile(
              contentPadding: EdgeInsets.zero,
              title: Text(item.title),
              subtitle: Text(
                '${item.kind} · ${item.priority}${item.recurrence == null ? '' : ' · ${item.recurrence}'}',
              ),
              trailing: IconButton(
                icon: const Icon(Icons.edit_outlined),
                onPressed: () => _edit(entry.key, item),
              ),
            );
          }),
          if (draft.clarifications.isNotEmpty)
            Text(
              draft.clarifications.join('\n'),
              style: TextStyle(color: Theme.of(context).colorScheme.error),
            ),
          const SizedBox(height: 8),
          FilledButton.icon(
            onPressed: widget.controller.confirming
                ? null
                : widget.controller.confirm,
            icon: const Icon(Icons.check),
            label: Text(
              widget.controller.confirming ? 'Saving…' : 'Confirm and save',
            ),
          ),
        ],
      ),
    ),
  );
}

class _DraftEditorDialog extends StatefulWidget {
  const _DraftEditorDialog({required this.initialTitle});

  final String initialTitle;

  @override
  State<_DraftEditorDialog> createState() => _DraftEditorDialogState();
}

class _DraftEditorDialogState extends State<_DraftEditorDialog> {
  late final TextEditingController _editor;

  @override
  void initState() {
    super.initState();
    _editor = TextEditingController(text: widget.initialTitle);
  }

  @override
  void dispose() {
    _editor.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => AlertDialog(
    title: const Text('Edit draft'),
    content: TextField(controller: _editor, autofocus: true),
    actions: [
      TextButton(
        onPressed: () => Navigator.pop(context),
        child: const Text('Cancel'),
      ),
      FilledButton(
        onPressed: () => Navigator.pop(context, _editor.text),
        child: const Text('Save'),
      ),
    ],
  );
}
