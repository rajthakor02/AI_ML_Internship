import 'dart:io';

import 'package:material_ui/material_ui.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import 'gallery_providers.dart';

class PhotoViewerScreen extends ConsumerStatefulWidget {
  const PhotoViewerScreen(
      {required this.eventId, required this.photoId, super.key});
  final String eventId;
  final String photoId;

  @override
  ConsumerState<PhotoViewerScreen> createState() => _PhotoViewerScreenState();
}

class _PhotoViewerScreenState extends ConsumerState<PhotoViewerScreen> {
  late final PageController _controller;
  int _index = 0;
  bool _initialPageSet = false;
  @override
  void initState() {
    super.initState();
    _controller = PageController();
  }

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  Future<void> _delete(String photoId) async {
    final confirmed = await showDialog<bool>(
        context: context,
        builder: (context) => AlertDialog(
              title: const Text('Delete this photo?'),
              content: const Text(
                  'The imported copy and its thumbnail will be removed from this app.'),
              actions: [
                TextButton(
                    onPressed: () => Navigator.pop(context, false),
                    child: const Text('Cancel')),
                FilledButton(
                    onPressed: () => Navigator.pop(context, true),
                    child: const Text('Delete'))
              ],
            ));
    if (confirmed != true || !mounted) return;
    await ref.read(deletePhotoProvider)(photoId);
    if (mounted) context.pop();
  }

  @override
  Widget build(BuildContext context) {
    final gallery = ref.watch(galleryProvider(widget.eventId));
    return Scaffold(
      backgroundColor: Colors.black,
      appBar: AppBar(
        backgroundColor: Colors.black,
        foregroundColor: Colors.white,
        title: gallery.maybeWhen(
            data: (photos) =>
                Text('${photos.isEmpty ? 0 : _index + 1} / ${photos.length}'),
            orElse: () => const SizedBox.shrink()),
        actions: [
          gallery.maybeWhen(
              data: (photos) => photos.isNotEmpty
                  ? IconButton(
                      tooltip: 'Delete photo',
                      onPressed: () => _delete(photos[_index].id),
                      icon: const Icon(Icons.delete_outline))
                  : const SizedBox.shrink(),
              orElse: () => const SizedBox.shrink()),
        ],
      ),
      body: gallery.when(
        loading: () => const Center(child: CircularProgressIndicator()),
        error: (error, _) => Center(
            child: Text('$error', style: const TextStyle(color: Colors.white))),
        data: (photos) {
          if (photos.isEmpty) {
            return const Center(
                child: Text('No photos remain',
                    style: TextStyle(color: Colors.white)));
          }
          if (!_initialPageSet) {
            _initialPageSet = true;
            final initial =
                photos.indexWhere((photo) => photo.id == widget.photoId);
            _index = initial < 0 ? 0 : initial;
            WidgetsBinding.instance.addPostFrameCallback((_) {
              if (mounted && _controller.hasClients) {
                _controller.jumpToPage(_index);
              }
            });
          }
          if (_index >= photos.length) _index = photos.length - 1;
          return PageView.builder(
            controller: _controller,
            itemCount: photos.length,
            onPageChanged: (index) => setState(() => _index = index),
            itemBuilder: (context, index) => InteractiveViewer(
              minScale: .8,
              maxScale: 4,
              child: Center(
                  child: Image.file(File(photos[index].originalPath),
                      fit: BoxFit.contain,
                      errorBuilder: (_, __, ___) => const Icon(
                          Icons.broken_image_outlined,
                          color: Colors.white,
                          size: 64))),
            ),
          );
        },
      ),
    );
  }
}
