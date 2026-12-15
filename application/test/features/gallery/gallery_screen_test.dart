import 'package:material_ui/material_ui.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:offline_event_gallery/features/gallery/presentation/gallery_providers.dart';
import 'package:offline_event_gallery/features/gallery/presentation/gallery_screen.dart';

void main() {
  testWidgets('shows the empty gallery prompt', (tester) async {
    await tester.pumpWidget(ProviderScope(
      overrides: [
        galleryProvider.overrideWith((ref, eventId) => Stream.value(const []))
      ],
      child: const MaterialApp(home: GalleryScreen(eventId: 'event-1')),
    ));
    await tester.pumpAndSettle();

    expect(find.text('A fresh canvas'), findsOneWidget);
    expect(find.text('Choose photos'), findsOneWidget);
  });
}
