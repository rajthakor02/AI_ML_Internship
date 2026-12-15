import 'dart:async';
import 'dart:typed_data';

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:offline_event_gallery/app/router.dart';
import 'package:offline_event_gallery/core/media/photo_library.dart';
import 'package:offline_event_gallery/features/events/domain/event.dart';
import 'package:offline_event_gallery/features/events/domain/event_repository.dart';
import 'package:offline_event_gallery/features/events/presentation/event_providers.dart';
import 'package:offline_event_gallery/features/gallery/domain/gallery_repository.dart';
import 'package:offline_event_gallery/features/gallery/domain/photo.dart';
import 'package:offline_event_gallery/features/gallery/presentation/gallery_providers.dart';

class _FakeEvents implements EventRepository {
  final _events = <Event>[];

  @override
  Future<Event> createEvent(String name) async {
    final now = DateTime(2026, 11, 27);
    final event =
        Event(id: 'event-1', name: name, createdAt: now, updatedAt: now);
    _events.add(event);
    return event;
  }

  @override
  Stream<List<Event>> watchEvents() => Stream.value(List.unmodifiable(_events));
}

class _FakePhotoLibrary implements PhotoLibrary {
  @override
  Future<List<SelectedAsset>> pickMultipleImages() async => [
        SelectedAsset(
            name: 'fixture.png',
            readBytes: () async => Uint8List.fromList([1, 2, 3])),
      ];
}

class _FakeGallery implements GalleryRepository {
  final _photos = <Photo>[];
  final _updates = StreamController<List<Photo>>.broadcast();

  @override
  Stream<List<Photo>> watchGallery(String eventId) async* {
    yield List.unmodifiable(_photos);
    yield* _updates.stream;
  }

  @override
  Future<List<Photo>> importPhotos(
      String eventId, List<SelectedAsset> assets) async {
    final now = DateTime(2026, 11, 27);
    final imported = Photo(
      id: 'photo-1',
      eventId: eventId,
      originalPath: 'fixture-original.jpg',
      thumbnailPath: 'fixture-thumbnail.jpg',
      contentHash: 'fixture-hash',
      importedAt: now,
    );
    _photos.add(imported);
    _updates.add(List.unmodifiable(_photos));
    return [imported];
  }

  @override
  Future<void> deletePhoto(String photoId) async {
    _photos.removeWhere((photo) => photo.id == photoId);
    _updates.add(List.unmodifiable(_photos));
  }
}

void main() {
  testWidgets('create event, import a photo, and open it in the viewer',
      (tester) async {
    final events = _FakeEvents();
    final gallery = _FakeGallery();
    addTearDown(gallery._updates.close);

    await tester.pumpWidget(ProviderScope(
      overrides: [
        eventRepositoryProvider.overrideWithValue(events),
        galleryRepositoryProvider.overrideWithValue(gallery),
        photoLibraryProvider.overrideWithValue(_FakePhotoLibrary()),
      ],
      child: MaterialApp.router(routerConfig: appRouter),
    ));
    await tester.pump();
    await tester.pump(const Duration(milliseconds: 300));

    await tester.tap(find.text('New event'));
    await _pumpUntil(tester, find.byType(TextFormField));
    await tester.enterText(find.byType(TextFormField), 'Launch night');
    await tester.tap(find.widgetWithText(FilledButton, 'Create event').last);
    await _pumpUntil(tester, find.text('A fresh canvas'));

    await tester.tap(find.text('Choose photos'));
    await _pumpUntil(tester, find.byType(Image));
    expect(find.byType(Image), findsOneWidget);

    await tester.tap(find.ancestor(
      of: find.byType(Image),
      matching: find.byType(InkWell),
    ));
    await _pumpUntil(tester, find.text('1 / 1'));
  });
}

Future<void> _pumpUntil(WidgetTester tester, Finder finder) async {
  for (var i = 0; i < 30; i++) {
    await tester.pump(const Duration(milliseconds: 100));
    if (finder.evaluate().isNotEmpty) return;
  }
  fail('Timed out waiting for $finder');
}
