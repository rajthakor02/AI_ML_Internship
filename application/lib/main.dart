import 'package:flutter/widgets.dart';

import 'app/app.dart';
import 'database/app_database.dart';

void main() {
  WidgetsFlutterBinding.ensureInitialized();
  runApp(OfflineEventGalleryApp(database: AppDatabase()));
}
