import 'event.dart';
import 'event_repository.dart';

class WatchEvents {
  const WatchEvents(this._repository);
  final EventRepository _repository;
  Stream<List<Event>> call() => _repository.watchEvents();
}
