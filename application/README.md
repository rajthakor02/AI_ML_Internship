# Gathered — Offline Event Gallery

An Android and iOS Flutter app for organizing selected device photos into local event galleries. Event metadata and imported images remain on the device. The app has no account, server, cloud sync, notifications, or face-processing code.

## Local setup

Flutter 3.50.0 stable and Dart 3.14.0 are installed in `.tooling/flutter` for this workspace. The SDK directory is ignored by Git. In PowerShell, prepend it to `PATH` and keep Flutter's writable state in the workspace:

```powershell
. .\scripts\enter-dev.ps1
flutter --version
```

## Development

```powershell
flutter pub get
dart run build_runner build --delete-conflicting-outputs
flutter analyze
flutter test
```

The `material_ui` package is used by Flutter 3.50's Material library split. Drift stores event and photo records in SQLite. The system photo picker grants access only to photos the user selects; copies and generated thumbnails are stored under the app documents directory in `events/<eventId>/originals/` and `events/<eventId>/thumbnails/`.

## Project structure

- `lib/app/`: Material themes and GoRouter setup.
- `lib/core/`: photo picker boundary, app file storage, and failures.
- `lib/database/`: Drift tables, migrations, and database access.
- `lib/features/events/`: event domain, repository, use cases, and screens.
- `lib/features/gallery/`: gallery domain, repository, use cases, and screens.
- `lib/features/people/`: reserved for a later phase; biometric data is not stored.
- `test/features/`: repository, use case, and widget tests.
