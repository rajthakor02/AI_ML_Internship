import 'gallery_repository.dart';

class DeletePhoto {
  const DeletePhoto(this._repository);
  final GalleryRepository _repository;
  Future<void> call(String photoId) => _repository.deletePhoto(photoId);
}
