import 'package:uuid/uuid.dart';

import '../../../database/app_database.dart';
import '../domain/event.dart' as domain;
import '../domain/event_repository.dart';

class LocalEventRepository implements EventRepository {
  LocalEventRepository(this._database, {Uuid uuid = const Uuid()})
      : _uuid = uuid;
  final AppDatabase _database;
  final Uuid _uuid;

  @override
  Stream<List<domain.Event>> watchEvents() => _database.watchAllEvents().map(
        (rows) => rows
            .map((row) => domain.Event(
                  id: row.id,
                  name: row.name,
                  createdAt: row.createdAt,
                  updatedAt: row.updatedAt,
                ))
            .toList(growable: false),
      );

  @override
  Future<domain.Event> createEvent(String name) async {
    final now = DateTime.now();
    final event = domain.Event(
        id: _uuid.v4(), name: name, createdAt: now, updatedAt: now);
    await _database.insertEvent(EventsCompanion.insert(
      id: event.id,
      name: event.name,
      createdAt: event.createdAt,
      updatedAt: event.updatedAt,
    ));
    return event;
  }
}
