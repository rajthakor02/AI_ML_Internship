import 'photo.dart';
import '../../../core/media/photo_library.dart';

abstract interface class GalleryRepository {
  Stream<List<Photo>> watchGallery(String eventId);
  Future<List<Photo>> importPhotos(String eventId, List<SelectedAsset> assets);
  Future<void> deletePhoto(String photoId);
}
