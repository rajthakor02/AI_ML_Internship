import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../database/app_database.dart' show AppDatabase;
import '../data/local_event_repository.dart';
import '../domain/create_event.dart';
import '../domain/event_repository.dart';
import '../domain/event.dart';
import '../domain/watch_events.dart';

final appDatabaseProvider = Provider<AppDatabase>(
    (ref) => throw UnimplementedError('Override at app startup'));
final eventRepositoryProvider = Provider<EventRepository>(
    (ref) => LocalEventRepository(ref.watch(appDatabaseProvider)));
final createEventProvider = Provider<CreateEvent>(
    (ref) => CreateEvent(ref.watch(eventRepositoryProvider)));
final watchEventsProvider = Provider<WatchEvents>(
    (ref) => WatchEvents(ref.watch(eventRepositoryProvider)));
final eventsProvider =
    StreamProvider<List<Event>>((ref) => ref.watch(watchEventsProvider)());
