import 'package:flutter_test/flutter_test.dart';
import 'package:offline_event_gallery/database/app_database.dart';
import 'package:offline_event_gallery/features/events/data/local_event_repository.dart';
import 'package:offline_event_gallery/features/events/domain/create_event.dart';
import 'package:drift/native.dart';

void main() {
  late AppDatabase database;
  late LocalEventRepository repository;

  setUp(() {
    database = AppDatabase.forTesting(NativeDatabase.memory());
    repository = LocalEventRepository(database);
  });

  tearDown(() async => database.close());

  test('creates an event with a normalized name and persists it', () async {
    final event = await CreateEvent(repository)('  Family picnic  ');

    expect(event.name, 'Family picnic');
    expect((await database.findEvent(event.id))?.name, 'Family picnic');
  });

  test('rejects an empty event name', () {
    expect(() => CreateEvent(repository)('  '), throwsArgumentError);
  });

  test('database enables foreign key enforcement', () async {
    final result =
        await database.customSelect('PRAGMA foreign_keys').getSingle();
    expect(result.read<int>('foreign_keys'), 1);
  });
}
