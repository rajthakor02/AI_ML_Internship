import 'event.dart';

abstract interface class EventRepository {
  Stream<List<Event>> watchEvents();
  Future<Event> createEvent(String name);
}
