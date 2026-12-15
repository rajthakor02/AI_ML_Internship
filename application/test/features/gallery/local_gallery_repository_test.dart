import 'dart:io';
import 'dart:typed_data';

import 'package:flutter_test/flutter_test.dart';
import 'package:image/image.dart' as imaging;
import 'package:drift/native.dart';
import 'package:offline_event_gallery/core/media/photo_library.dart';
import 'package:offline_event_gallery/core/storage/app_file_store.dart';
import 'package:offline_event_gallery/database/app_database.dart';
import 'package:offline_event_gallery/features/events/data/local_event_repository.dart';
import 'package:offline_event_gallery/features/gallery/data/local_gallery_repository.dart';

void main() {
  late AppDatabase database;
  late Directory tempDirectory;
  late LocalGalleryRepository gallery;
  late String eventId;
  late Uint8List pngBytes;

  setUp(() async {
    database = AppDatabase.forTesting(NativeDatabase.memory());
    tempDirectory = await Directory.systemTemp.createTemp('gallery-test-');
    final event =
        await LocalEventRepository(database).createEvent('Test event');
    eventId = event.id;
    final image = imaging.Image(width: 4, height: 4);
    image.setPixelRgb(0, 0, 20, 100, 220);
    pngBytes = Uint8List.fromList(imaging.encodePng(image));
    gallery = LocalGalleryRepository(
        database, AppFileStore(documentsDirectory: () async => tempDirectory));
  });

  tearDown(() async {
    await database.close();
    await tempDirectory.delete(recursive: true);
  });

  SelectedAsset asset() =>
      SelectedAsset(name: 'sample.png', readBytes: () async => pngBytes);

  test(
      'imports photo, generates thumbnail, and skips duplicate SHA-256 content',
      () async {
    final first = await gallery.importPhotos(eventId, [asset()]);
    final duplicate = await gallery.importPhotos(eventId, [asset()]);

    expect(first, hasLength(1));
    expect(duplicate, isEmpty);
    expect(first.single.contentHash, hasLength(64));
    expect(await File(first.single.originalPath).exists(), isTrue);
    expect((await File(first.single.thumbnailPath).length()), greaterThan(0));
    expect((await database.watchEventPhotos(eventId).first), hasLength(1));
  });

  test('deleting a photo removes metadata and both stored files', () async {
    final photo = (await gallery.importPhotos(eventId, [asset()])).single;

    await gallery.deletePhoto(photo.id);

    expect(await File(photo.originalPath).exists(), isFalse);
    expect(await File(photo.thumbnailPath).exists(), isFalse);
    expect(await database.findPhoto(photo.id), isNull);
  });
}
