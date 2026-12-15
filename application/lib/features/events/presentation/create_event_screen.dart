import 'package:material_ui/material_ui.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import 'event_providers.dart';

class CreateEventScreen extends ConsumerStatefulWidget {
  const CreateEventScreen({super.key});
  @override
  ConsumerState<CreateEventScreen> createState() => _CreateEventScreenState();
}

class _CreateEventScreenState extends ConsumerState<CreateEventScreen> {
  final _formKey = GlobalKey<FormState>();
  final _nameController = TextEditingController();
  bool _saving = false;

  @override
  void dispose() {
    _nameController.dispose();
    super.dispose();
  }

  Future<void> _create() async {
    if (!_formKey.currentState!.validate()) return;
    setState(() => _saving = true);
    try {
      final event = await ref.read(createEventProvider)(_nameController.text);
      if (mounted) context.go('/events/${event.id}');
    } catch (error) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
            SnackBar(content: Text('Could not create event: $error')));
      }
    } finally {
      if (mounted) setState(() => _saving = false);
    }
  }

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: const Text('New event')),
        body: Center(
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 560),
            child: Padding(
              padding: const EdgeInsets.all(24),
              child: Form(
                key: _formKey,
                child: Column(
                    mainAxisSize: MainAxisSize.min,
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      Text('Name this collection',
                          style: Theme.of(context).textTheme.headlineSmall),
                      const SizedBox(height: 20),
                      TextFormField(
                        controller: _nameController,
                        autofocus: true,
                        maxLength: 120,
                        decoration: const InputDecoration(
                            labelText: 'Event name',
                            hintText: 'Summer by the lake'),
                        validator: (value) =>
                            value == null || value.trim().isEmpty
                                ? 'Give your event a name.'
                                : null,
                        onFieldSubmitted: (_) => _create(),
                      ),
                      const SizedBox(height: 12),
                      FilledButton(
                          onPressed: _saving ? null : _create,
                          child: Text(_saving ? 'Creating…' : 'Create event')),
                    ]),
              ),
            ),
          ),
        ),
      );
}
