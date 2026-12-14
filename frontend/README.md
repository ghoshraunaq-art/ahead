# Ahead Flutter client

The `lib/` tree is organized by app/core infrastructure and user-facing features. The app currently contains the shared theme, configurable API client, in-memory authentication, a minimal sign-in screen, and typed task/event response models and read repositories. It does not yet implement a planning dashboard or task analytics.

## Development

Run Flutter commands from `frontend/`:

```powershell
flutter pub get
flutter analyze
flutter test
flutter run -d chrome --dart-define=AHEAD_API_BASE_URL=http://localhost:8000
```

For Android Emulator, pass the host's emulator-reachable API address, for example `--dart-define=AHEAD_API_BASE_URL=http://10.0.2.2:8000`. That HTTP address is for local development only. Use HTTPS for a deployed API. Flutter Web's actual development origin must be added to the backend's `CORS_ALLOWED_ORIGINS` when it is cross-origin; do not assume the development server's port.

The Web access token exists only in memory. Reloading the page signs the user out. The backend currently has no refresh or revocation endpoint. Android persistent token storage is deferred until the Android workflow is implemented and its secure-storage dependency is reviewed.

See [the frontend architecture and task analytics contract](../docs/FRONTEND_ARCHITECTURE.md) for feature boundaries, backend gaps, and testing strategy.
