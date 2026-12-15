import 'package:material_ui/material_ui.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:offline_event_gallery/features/events/presentation/event_list_screen.dart';
import 'package:offline_event_gallery/features/events/presentation/event_providers.dart';

void main() {
  testWidgets('shows helpful empty state when there are no events',
      (tester) async {
    await tester.pumpWidget(ProviderScope(
      overrides: [eventsProvider.overrideWith((ref) => Stream.value(const []))],
      child: const MaterialApp(home: EventListScreen()),
    ));
    await tester.pumpAndSettle();

    expect(find.text('Start with a moment'), findsOneWidget);
    expect(find.text('Create event'), findsOneWidget);
  });
}
