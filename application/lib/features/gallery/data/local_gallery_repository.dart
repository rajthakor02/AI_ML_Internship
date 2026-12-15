import 'package:crypto/crypto.dart';
import 'package:drift/drift.dart' show Value;

import '../../../core/media/photo_library.dart';
import '../../../core/storage/app_file_store.dart';
import '../../../database/app_database.dart';
import '../domain/gallery_repository.dart';
import '../domain/photo.dart' as domain;

class LocalGalleryRepository implements GalleryRepository {
  LocalGalleryRepository(this._database, this._fileStore);
  final AppDatabase _database;
  final AppFileStore _fileStore;

  @override
  Stream<List<domain.Photo>> watchGallery(String eventId) =>
      _database.watchEventPhotos(eventId).map(
            (rows) => rows.map(_toDomain).toList(growable: false),
          );

  @override
  Future<List<domain.Photo>> importPhotos(
      String eventId, List<SelectedAsset> assets) async {
    final imported = <domain.Photo>[];
    for (final asset in assets) {
      final bytes = await asset.readBytes();
      final hash = sha256.convert(bytes).toString();
      if (await _database.containsHash(eventId, hash)) continue;

      final stored = await _fileStore.persistImport(
          eventId: eventId, sourceName: asset.name, bytes: bytes);
      final importedAt = DateTime.now();
      final photo = domain.Photo(
        id: stored.id,
        eventId: eventId,
        originalPath: stored.originalPath,
        thumbnailPath: stored.thumbnailPath,
        contentHash: hash,
        importedAt: importedAt,
        width: stored.width,
        height: stored.height,
        sourceAssetId: asset.sourceAssetId,
      );
      try {
        await _database.insertPhoto(PhotosCompanion.insert(
          id: photo.id,
          eventId: eventId,
          originalPath: photo.originalPath,
          thumbnailPath: photo.thumbnailPath,
          width: Value(photo.width),
          height: Value(photo.height),
          contentHash: hash,
          capturedAt: const Value.absent(),
          importedAt: importedAt,
          sourceAssetId: Value(photo.sourceAssetId),
        ));
        imported.add(photo);
      } on Object {
        // A racing duplicate import may win the unique constraint; remove the orphaned files.
        await _fileStore.deleteImage(
            originalPath: stored.originalPath,
            thumbnailPath: stored.thumbnailPath);
        if (!await _database.containsHash(eventId, hash)) rethrow;
      }
    }
    return imported;
  }

  @override
  Future<void> deletePhoto(String photoId) async {
    final row = await _database.findPhoto(photoId);
    if (row == null) return;
    await _database.removePhoto(photoId);
    await _fileStore.deleteImage(
        originalPath: row.originalPath, thumbnailPath: row.thumbnailPath);
  }

  domain.Photo _toDomain(Photo row) => domain.Photo(
        id: row.id,
        eventId: row.eventId,
        originalPath: row.originalPath,
        thumbnailPath: row.thumbnailPath,
        contentHash: row.contentHash,
        importedAt: row.importedAt,
        width: row.width,
        height: row.height,
        capturedAt: row.capturedAt,
        sourceAssetId: row.sourceAssetId,
      );
}
