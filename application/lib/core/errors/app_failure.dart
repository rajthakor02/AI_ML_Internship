sealed class AppFailure implements Exception {
  const AppFailure(this.message);
  final String message;

  @override
  String toString() => message;
}

final class StorageFailure extends AppFailure {
  const StorageFailure(super.message);
}

final class MediaAccessFailure extends AppFailure {
  const MediaAccessFailure(super.message);
}
