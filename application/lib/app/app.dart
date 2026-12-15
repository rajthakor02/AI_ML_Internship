import 'package:material_ui/material_ui.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../database/app_database.dart';
import '../features/events/presentation/event_providers.dart';
import 'router.dart';
import 'theme.dart';

class OfflineEventGalleryApp extends StatelessWidget {
  const OfflineEventGalleryApp({required this.database, super.key});
  final AppDatabase database;

  @override
  Widget build(BuildContext context) => ProviderScope(
        overrides: [appDatabaseProvider.overrideWithValue(database)],
        child: MaterialApp.router(
          title: 'Gathered',
          theme: AppTheme.light(),
          darkTheme: AppTheme.dark(),
          themeMode: ThemeMode.system,
          routerConfig: appRouter,
        ),
      );
}
