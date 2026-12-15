import 'dart:io';
import 'dart:typed_data';

import 'package:image/image.dart' as imaging;
import 'package:path/path.dart' as p;
import 'package:path_provider/path_provider.dart';
import 'package:uuid/uuid.dart';

import '../errors/app_failure.dart';

class StoredImage {
  const StoredImage(
      {required this.id,
      required this.originalPath,
      required this.thumbnailPath,
      this.width,
      this.height});
  final String id;
  final String originalPath;
  final String thumbnailPath;
  final int? width;
  final int? height;
}

class AppFileStore {
  AppFileStore(
      {Future<Directory> Function()? documentsDirectory,
      Uuid uuid = const Uuid()})
      : _documentsDirectory =
            documentsDirectory ?? getApplicationDocumentsDirectory,
        _uuid = uuid;

  final Future<Directory> Function() _documentsDirectory;
  final Uuid _uuid;

  Future<StoredImage> persistImport(
      {required String eventId,
      required String sourceName,
      required Uint8List bytes}) async {
    final id = _uuid.v4();
    final root = Directory(
        p.join((await _documentsDirectory()).path, 'events', eventId));
    final originals = Directory(p.join(root.path, 'originals'));
    final thumbnails = Directory(p.join(root.path, 'thumbnails'));
    await originals.create(recursive: true);
    await thumbnails.create(recursive: true);

    final extension = p.extension(sourceName).toLowerCase();
    final original = File(
        p.join(originals.path, '$id${extension.isEmpty ? '.img' : extension}'));
    final thumbnail = File(p.join(thumbnails.path, '$id.jpg'));
    try {
      await original.writeAsBytes(bytes, flush: true);
      final decoded = imaging.decodeImage(bytes);
      int? width;
      int? height;
      if (decoded != null) {
        final oriented = imaging.bakeOrientation(decoded);
        width = oriented.width;
        height = oriented.height;
        final resized = imaging.copyResize(oriented,
            width: oriented.width > 720 ? 720 : oriented.width);
        await thumbnail.writeAsBytes(imaging.encodeJpg(resized, quality: 82),
            flush: true);
      } else {
        // Preserve unsupported originals (for example RAW/HEIC); the gallery can show a fallback tile.
        await thumbnail.writeAsBytes(const <int>[], flush: true);
      }
      return StoredImage(
          id: id,
          originalPath: original.path,
          thumbnailPath: thumbnail.path,
          width: width,
          height: height);
    } on Object catch (error) {
      await _deleteIfExists(original);
      await _deleteIfExists(thumbnail);
      throw StorageFailure('Could not save the selected photo: $error');
    }
  }

  Future<void> deleteImage(
      {required String originalPath, required String thumbnailPath}) async {
    await _deleteIfExists(File(originalPath));
    await _deleteIfExists(File(thumbnailPath));
  }

  Future<void> _deleteIfExists(File file) async {
    if (await file.exists()) await file.delete();
  }
}
