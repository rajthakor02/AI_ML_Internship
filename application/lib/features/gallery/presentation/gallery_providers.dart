import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/media/photo_library.dart';
import '../../../core/storage/app_file_store.dart';
import '../../events/presentation/event_providers.dart'
    show appDatabaseProvider;
import '../data/local_gallery_repository.dart';
import '../domain/delete_photo.dart';
import '../domain/gallery_repository.dart';
import '../domain/import_photos.dart';
import '../domain/photo.dart';
import '../domain/watch_gallery.dart';

final photoLibraryProvider =
    Provider<PhotoLibrary>((ref) => ImagePickerPhotoLibrary());
final appFileStoreProvider = Provider<AppFileStore>((ref) => AppFileStore());
final galleryRepositoryProvider = Provider<GalleryRepository>((ref) =>
    LocalGalleryRepository(
        ref.watch(appDatabaseProvider), ref.watch(appFileStoreProvider)));
final watchGalleryProvider = Provider<WatchGallery>(
    (ref) => WatchGallery(ref.watch(galleryRepositoryProvider)));
final importPhotosProvider = Provider<ImportPhotos>(
    (ref) => ImportPhotos(ref.watch(galleryRepositoryProvider)));
final deletePhotoProvider = Provider<DeletePhoto>(
    (ref) => DeletePhoto(ref.watch(galleryRepositoryProvider)));
final galleryProvider = StreamProvider.family<List<Photo>, String>(
    (ref, eventId) => ref.watch(watchGalleryProvider)(eventId));
