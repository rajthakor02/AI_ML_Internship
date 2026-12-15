import '../../../core/media/photo_library.dart';
import 'gallery_repository.dart';
import 'photo.dart';

class ImportPhotos {
  const ImportPhotos(this._repository);
  final GalleryRepository _repository;
  Future<List<Photo>> call(String eventId, List<SelectedAsset> assets) =>
      _repository.importPhotos(eventId, assets);
}
