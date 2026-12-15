import 'dart:io';

import 'package:material_ui/material_ui.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../domain/photo.dart';
import 'gallery_providers.dart';

class GalleryScreen extends ConsumerWidget {
  const GalleryScreen({required this.eventId, super.key});
  final String eventId;

  Future<void> _pick(BuildContext context, WidgetRef ref) async {
    try {
      final assets = await ref.read(photoLibraryProvider).pickMultipleImages();
      if (assets.isNotEmpty) {
        final imported = await ref.read(importPhotosProvider)(eventId, assets);
        if (context.mounted) {
          final skipped = assets.length - imported.length;
          ScaffoldMessenger.of(context).showSnackBar(SnackBar(
            content: Text(skipped > 0
                ? '${imported.length} added · $skipped duplicate${skipped == 1 ? '' : 's'} skipped'
                : '${imported.length} photos added'),
          ));
        }
      }
    } catch (error) {
      if (context.mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
            SnackBar(content: Text('Could not import photos: $error')));
      }
    }
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final gallery = ref.watch(galleryProvider(eventId));
    return Scaffold(
      appBar: AppBar(title: const Text('Event gallery')),
      floatingActionButton: FloatingActionButton.extended(
        onPressed: () => _pick(context, ref),
        icon: const Icon(Icons.add_photo_alternate_outlined),
        label: const Text('Add photos'),
      ),
      body: gallery.when(
        loading: () => const _PhotoShimmer(),
        error: (error, _) =>
            Center(child: Text('Could not load gallery: $error')),
        data: (photos) => photos.isEmpty
            ? _EmptyGallery(onPick: () => _pick(context, ref))
            : LayoutBuilder(builder: (context, constraints) {
                final columns = constraints.maxWidth > 900
                    ? 6
                    : constraints.maxWidth > 600
                        ? 4
                        : 3;
                return GridView.builder(
                  padding: const EdgeInsets.fromLTRB(12, 12, 12, 96),
                  gridDelegate: SliverGridDelegateWithFixedCrossAxisCount(
                      crossAxisCount: columns,
                      crossAxisSpacing: 8,
                      mainAxisSpacing: 8),
                  itemCount: photos.length,
                  itemBuilder: (context, index) => _PhotoTile(
                    photo: photos[index],
                    onTap: () => context
                        .push('/events/$eventId/photos/${photos[index].id}'),
                  ),
                );
              }),
      ),
    );
  }
}

class _PhotoTile extends StatelessWidget {
  const _PhotoTile({required this.photo, required this.onTap});
  final Photo photo;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) => Card(
        clipBehavior: Clip.antiAlias,
        child: InkWell(
          onTap: onTap,
          child: Image.file(
            File(photo.thumbnailPath),
            fit: BoxFit.cover,
            errorBuilder: (_, __, ___) => const ColoredBox(
                color: Color(0xFFE9ECF6),
                child: Center(child: Icon(Icons.image_not_supported_outlined))),
          ),
        ),
      );
}

class _EmptyGallery extends StatelessWidget {
  const _EmptyGallery({required this.onPick});
  final VoidCallback onPick;
  @override
  Widget build(BuildContext context) => Center(
          child: Padding(
        padding: const EdgeInsets.all(24),
        child: Column(mainAxisSize: MainAxisSize.min, children: [
          const Icon(Icons.photo_library_outlined, size: 58),
          const SizedBox(height: 16),
          Text('A fresh canvas',
              style: Theme.of(context).textTheme.headlineSmall),
          const SizedBox(height: 8),
          const Text('Choose a handful of photos to begin this event gallery.'),
          const SizedBox(height: 20),
          FilledButton.icon(
              onPressed: onPick,
              icon: const Icon(Icons.add_photo_alternate_outlined),
              label: const Text('Choose photos')),
        ]),
      ));
}

class _PhotoShimmer extends StatefulWidget {
  const _PhotoShimmer();
  @override
  State<_PhotoShimmer> createState() => _PhotoShimmerState();
}

class _PhotoShimmerState extends State<_PhotoShimmer>
    with SingleTickerProviderStateMixin {
  late final AnimationController _controller = AnimationController(
      vsync: this, duration: const Duration(milliseconds: 900))
    ..repeat(reverse: true);
  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => FadeTransition(
        opacity: Tween<double>(begin: .3, end: .75).animate(_controller),
        child: GridView.builder(
            padding: const EdgeInsets.all(12),
            itemCount: 12,
            gridDelegate: const SliverGridDelegateWithFixedCrossAxisCount(
                crossAxisCount: 3, crossAxisSpacing: 8, mainAxisSpacing: 8),
            itemBuilder: (_, __) => const Card()),
      );
}
