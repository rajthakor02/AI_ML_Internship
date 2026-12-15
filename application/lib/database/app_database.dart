import 'dart:io';

import 'package:drift/drift.dart';
import 'package:drift/native.dart';
import 'package:path/path.dart' as p;
import 'package:path_provider/path_provider.dart';

import 'tables.dart';

part 'app_database.g.dart';

@DriftDatabase(tables: [Events, Photos])
class AppDatabase extends _$AppDatabase {
  AppDatabase() : super(_openConnection());
  AppDatabase.forTesting(super.executor);

  @override
  int get schemaVersion => 1;

  @override
  MigrationStrategy get migration => MigrationStrategy(
        onCreate: (m) async {
          await m.createAll();
          await customStatement(
              'CREATE UNIQUE INDEX photos_event_hash_unique ON photos (event_id, content_hash)');
        },
        beforeOpen: (_) async => customStatement('PRAGMA foreign_keys = ON'),
      );

  Stream<List<Event>> watchAllEvents() =>
      (select(events)..orderBy([(t) => OrderingTerm.desc(t.updatedAt)]))
          .watch();

  Future<void> insertEvent(EventsCompanion event) => into(events).insert(event);

  Future<Event?> findEvent(String id) =>
      (select(events)..where((t) => t.id.equals(id))).getSingleOrNull();

  Stream<List<Photo>> watchEventPhotos(String eventId) => (select(photos)
        ..where((t) => t.eventId.equals(eventId))
        ..orderBy([(t) => OrderingTerm.desc(t.importedAt)]))
      .watch();

  Future<bool> containsHash(String eventId, String hash) async =>
      (await (select(photos)
            ..where(
                (t) => t.eventId.equals(eventId) & t.contentHash.equals(hash)))
          .getSingleOrNull()) !=
      null;

  Future<void> insertPhoto(PhotosCompanion photo) => into(photos).insert(photo);

  Future<Photo?> findPhoto(String id) =>
      (select(photos)..where((t) => t.id.equals(id))).getSingleOrNull();

  Future<void> removePhoto(String id) =>
      (delete(photos)..where((t) => t.id.equals(id))).go();

  Future<void> removeEvent(String id) =>
      (delete(events)..where((t) => t.id.equals(id))).go();
}

QueryExecutor _openConnection() => LazyDatabase(() async {
      final directory = await getApplicationDocumentsDirectory();
      final file = File(p.join(directory.path, 'offline_event_gallery.sqlite'));
      return NativeDatabase.createInBackground(file);
    });
