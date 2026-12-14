import 'package:flutter/foundation.dart';

import '../../../core/api/api_exception.dart';
import '../data/assistant_repository.dart';
import '../domain/assistant.dart';

class AssistantController extends ChangeNotifier {
  AssistantController(this.repository);

  final AssistantRepository repository;
  final messages = <AssistantMessage>[];
  AssistantDraft? draft;
  String? conversationId;
  bool sending = false;
  bool confirming = false;
  String? errorMessage;

  Future<void> send(String text) async {
    final message = text.trim();
    if (message.isEmpty || sending) return;
    sending = true;
    errorMessage = null;
    messages.add(AssistantMessage(text: message, fromUser: true));
    notifyListeners();
    try {
      conversationId ??= await repository.createConversation();
      final result = await repository.intake(
        message: message,
        conversationId: conversationId,
      );
      conversationId = result.conversationId ?? conversationId;
      draft = result;
      messages.add(
        AssistantMessage(
          text: result.clarifications.isEmpty
              ? 'I prepared a draft for your review.'
              : result.clarifications.join('\n'),
          fromUser: false,
        ),
      );
    } on ApiException catch (error) {
      errorMessage = error.message;
    } on FormatException {
      errorMessage = 'The assistant returned an unexpected response.';
    } finally {
      sending = false;
      notifyListeners();
    }
  }

  Future<bool> editItem(int index, String title) async {
    final current = draft;
    final id = conversationId;
    if (current == null ||
        id == null ||
        index < 0 ||
        index >= current.items.length) {
      return false;
    }
    final items = current.items
        .map(
          (item) => AssistantDraftItem(
            kind: item.kind,
            title: item.title,
            priority: item.priority,
            dueAt: item.dueAt,
            startsAt: item.startsAt,
            endsAt: item.endsAt,
            recurrence: item.recurrence,
            weekdays: item.weekdays,
            timezone: item.timezone,
            startTime: item.startTime,
            endTime: item.endTime,
            clarification: item.clarification,
            source: item.source,
          ),
        )
        .toList();
    items[index].title = title.trim();
    try {
      draft = await repository.editDraft(conversationId: id, items: items);
      notifyListeners();
      return true;
    } on ApiException catch (error) {
      errorMessage = error.message;
      notifyListeners();
      return false;
    }
  }

  Future<AssistantConfirmationResult?> confirm() async {
    final current = draft;
    final id = conversationId;
    if (current == null ||
        id == null ||
        !current.requiresConfirmation ||
        confirming) {
      return null;
    }
    confirming = true;
    errorMessage = null;
    notifyListeners();
    try {
      final result = await repository.confirm(
        items: current.items,
        conversationId: id,
      );
      messages.add(
        AssistantMessage(
          text:
              'Saved ${result.createdTaskCount} task(s), ${result.createdEventCount} event(s) and ${result.createdRoutineCount} routine(s).',
          fromUser: false,
        ),
      );
      draft = null;
      return result;
    } on ApiException catch (error) {
      errorMessage = error.message;
      return null;
    } on FormatException {
      errorMessage = 'The assistant returned an unexpected response.';
      return null;
    } finally {
      confirming = false;
      notifyListeners();
    }
  }

  void clearForLogout() {
    messages.clear();
    draft = null;
    conversationId = null;
    errorMessage = null;
    sending = false;
    confirming = false;
    notifyListeners();
  }

  void clearError() {
    errorMessage = null;
    notifyListeners();
  }
}
