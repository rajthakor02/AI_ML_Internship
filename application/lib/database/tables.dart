import 'package:drift/drift.dart';

class Events extends Table {
  TextColumn get id => text()();
  TextColumn get name => text().withLength(min: 1, max: 120)();
  DateTimeColumn get createdAt => dateTime()();
  DateTimeColumn get updatedAt => dateTime()();

  @override
  Set<Column<Object>> get primaryKey => {id};
}

class Photos extends Table {
  TextColumn get id => text()();
  TextColumn get eventId =>
      text().references(Events, #id, onDelete: KeyAction.cascade)();
  TextColumn get originalPath => text()();
  TextColumn get thumbnailPath => text()();
  IntColumn get width => integer().nullable()();
  IntColumn get height => integer().nullable()();
  TextColumn get contentHash => text()();
  DateTimeColumn get capturedAt => dateTime().nullable()();
  DateTimeColumn get importedAt => dateTime()();
  TextColumn get sourceAssetId => text().nullable()();

  @override
  Set<Column<Object>> get primaryKey => {id};
}
