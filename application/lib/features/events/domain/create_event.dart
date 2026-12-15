import 'event.dart';
import 'event_repository.dart';

class CreateEvent {
  const CreateEvent(this._repository);
  final EventRepository _repository;

  Future<Event> call(String name) {
    final normalized = name.trim();
    if (normalized.isEmpty) {
      throw ArgumentError.value(name, 'name', 'Event name cannot be empty.');
    }
    if (normalized.length > 120) {
      throw ArgumentError.value(
          name, 'name', 'Event name must be 120 characters or fewer.');
    }
    return _repository.createEvent(normalized);
  }
}
