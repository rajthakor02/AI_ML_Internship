import 'package:material_ui/material_ui.dart';
import 'package:go_router/go_router.dart';

import '../features/events/presentation/create_event_screen.dart';
import '../features/events/presentation/event_list_screen.dart';
import '../features/gallery/presentation/gallery_screen.dart';
import '../features/gallery/presentation/photo_viewer_screen.dart';

final GoRouter appRouter = GoRouter(
  routes: [
    GoRoute(path: '/', builder: (context, state) => const EventListScreen()),
    GoRoute(
        path: '/events/new',
        pageBuilder: (context, state) =>
            _page(state, const CreateEventScreen())),
    GoRoute(
        path: '/events/:eventId',
        pageBuilder: (context, state) => _page(
            state, GalleryScreen(eventId: state.pathParameters['eventId']!))),
    GoRoute(
        path: '/events/:eventId/photos/:photoId',
        pageBuilder: (context, state) => _page(
            state,
            PhotoViewerScreen(
                eventId: state.pathParameters['eventId']!,
                photoId: state.pathParameters['photoId']!))),
  ],
);

CustomTransitionPage<void> _page(GoRouterState state, Widget child) =>
    CustomTransitionPage<void>(
      key: state.pageKey,
      child: child,
      transitionsBuilder: (context, animation, secondaryAnimation, child) =>
          FadeTransition(
        opacity: animation,
        child: SlideTransition(
            position:
                Tween<Offset>(begin: const Offset(.025, 0), end: Offset.zero)
                    .animate(animation),
            child: child),
      ),
    );
