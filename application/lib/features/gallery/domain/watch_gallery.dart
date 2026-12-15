import 'gallery_repository.dart';
import 'photo.dart';

class WatchGallery {
  const WatchGallery(this._repository);
  final GalleryRepository _repository;
  Stream<List<Photo>> call(String eventId) => _repository.watchGallery(eventId);
}
