import 'dart:typed_data';

import 'package:image_picker/image_picker.dart';

class SelectedAsset {
  const SelectedAsset(
      {required this.name, required this.readBytes, this.sourceAssetId});
  final String name;
  final String? sourceAssetId;
  final Future<Uint8List> Function() readBytes;
}

abstract interface class PhotoLibrary {
  Future<List<SelectedAsset>> pickMultipleImages();
}

class ImagePickerPhotoLibrary implements PhotoLibrary {
  ImagePickerPhotoLibrary({ImagePicker? picker})
      : _picker = picker ?? ImagePicker();
  final ImagePicker _picker;

  @override
  Future<List<SelectedAsset>> pickMultipleImages() async {
    final files = await _picker.pickMultiImage();
    return files
        .map((file) => SelectedAsset(
              name: file.name,
              sourceAssetId: null,
              readBytes: file.readAsBytes,
            ))
        .toList(growable: false);
  }
}
