class Photo {
  const Photo({
    required this.id,
    required this.eventId,
    required this.originalPath,
    required this.thumbnailPath,
    required this.contentHash,
    required this.importedAt,
    this.width,
    this.height,
    this.capturedAt,
    this.sourceAssetId,
  });

  final String id;
  final String eventId;
  final String originalPath;
  final String thumbnailPath;
  final String contentHash;
  final DateTime importedAt;
  final int? width;
  final int? height;
  final DateTime? capturedAt;
  final String? sourceAssetId;
}
