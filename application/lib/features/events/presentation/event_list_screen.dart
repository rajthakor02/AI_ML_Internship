import 'package:material_ui/material_ui.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import 'event_providers.dart';

class EventListScreen extends ConsumerWidget {
  const EventListScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final events = ref.watch(eventsProvider);
    return Scaffold(
      appBar: AppBar(title: const Text('Gathered')),
      floatingActionButton: FloatingActionButton.extended(
        onPressed: () => context.push('/events/new'),
        icon: const Icon(Icons.add_photo_alternate_outlined),
        label: const Text('New event'),
      ),
      body: events.when(
        loading: () => const _EventShimmer(),
        error: (error, _) =>
            Center(child: Text('Could not load events: $error')),
        data: (items) => items.isEmpty
            ? _EmptyEvents(onCreate: () => context.push('/events/new'))
            : LayoutBuilder(builder: (context, constraints) {
                final columns = constraints.maxWidth > 700 ? 3 : 1;
                return GridView.builder(
                  padding: const EdgeInsets.all(20),
                  gridDelegate: SliverGridDelegateWithFixedCrossAxisCount(
                      crossAxisCount: columns,
                      mainAxisExtent: 104,
                      crossAxisSpacing: 14,
                      mainAxisSpacing: 14),
                  itemCount: items.length,
                  itemBuilder: (context, index) {
                    final event = items[index];
                    return Card(
                      child: ListTile(
                        leading: const CircleAvatar(
                            child: Icon(Icons.collections_outlined)),
                        title: Text(event.name,
                            maxLines: 1, overflow: TextOverflow.ellipsis),
                        subtitle: Text(
                            '${event.createdAt.day}/${event.createdAt.month}/${event.createdAt.year}'),
                        trailing: const Icon(Icons.chevron_right),
                        onTap: () => context.push('/events/${event.id}'),
                      ),
                    );
                  },
                );
              }),
      ),
    );
  }
}

class _EmptyEvents extends StatelessWidget {
  const _EmptyEvents({required this.onCreate});
  final VoidCallback onCreate;
  @override
  Widget build(BuildContext context) => Center(
        child: Padding(
          padding: const EdgeInsets.all(28),
          child: Column(mainAxisSize: MainAxisSize.min, children: [
            const Icon(Icons.auto_awesome_mosaic_outlined, size: 56),
            const SizedBox(height: 16),
            Text('Start with a moment',
                style: Theme.of(context).textTheme.headlineSmall),
            const SizedBox(height: 8),
            const Text(
                'Create an event, then gather its photos in one private place.'),
            const SizedBox(height: 20),
            FilledButton.icon(
                onPressed: onCreate,
                icon: const Icon(Icons.add),
                label: const Text('Create event')),
          ]),
        ),
      );
}

class _EventShimmer extends StatefulWidget {
  const _EventShimmer();
  @override
  State<_EventShimmer> createState() => _EventShimmerState();
}

class _EventShimmerState extends State<_EventShimmer>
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
        opacity: Tween<double>(begin: .35, end: .75).animate(_controller),
        child: ListView.builder(
            padding: const EdgeInsets.all(20),
            itemCount: 5,
            itemBuilder: (_, __) => const Card(child: SizedBox(height: 88))),
      );
}
