# Networking & Offline (Flutter)

## API client (`core/network/api_client.dart`)

An authenticated JSON HTTP client with the boilerplate every app rewrites:

- injects a bearer token from a pluggable `TokenProvider`,
- on a **401**, calls a `TokenRefresher` once and retries with the new token,
- normalizes error bodies (`detail` as a string **or** `{message, code}` map —
  the shape this scaffold's backend returns) into a typed **`ApiException`**
  carrying `statusCode` + `code`,
- optionally attaches a persistent `X-Installation-Id` header (from the
  security kit's `InstallationIdentityService`) for anonymous attribution.

It is auth-agnostic — wire it to whatever provider your app uses. With the
scaffold's default Supabase:

```dart
final api = ApiClient(
  tokenProvider: () async =>
      Supabase.instance.client.auth.currentSession?.accessToken,
  tokenRefresher: () async =>
      (await Supabase.instance.client.auth.refreshSession()).session?.accessToken,
);

// Calls return the decoded JSON map, or throw ApiException.
final me = await api.get('/api/v1/users/me');
await api.post('/api/v1/items', body: {'name': 'x'}, includeInstallationId: true);

try {
  await api.post('/api/v1/secure-action');
} on ApiException catch (e) {
  if (e.code == 'entitlement_required') { /* show paywall */ }
}
```

Base URL defaults to `API_BASE_URL` from `.env`. Inject a `http.Client` (e.g.
`MockClient`) in tests. `ApiException.toString()` is the format the Sentry
`shouldDropEvent` filter matches to drop 401/403/422 noise.

## Offline-first data layer (`core/offline/`)

Local-first storage with a durable sync queue that drains automatically when
connectivity returns. Generic over your domain models — no entity types are
hard-coded.

> **Opt-in.** This slice (and `hive`/`hive_flutter`/`connectivity_plus`) is only
> generated when `features.offline.enabled: true` in `scaffold.config.yaml` at
> setup time. Best for mobile apps; skip it for dashboards/SaaS. The `ApiClient`
> above is always shipped.

- **`SyncableEntity`** — implement on your model (`id`, `userId`, `updatedAt`,
  `toJson`). `updatedAt` drives last-write-wins.
- **`EntitySyncConfig<T>`** — registers a type: `fromJson` + pluggable
  `fetchRemote` / `upsertRemote` / `deleteRemote` closures (wire to Supabase or
  the `ApiClient` — the engine is backend-agnostic).
- **`OfflineStore`** — encrypted Hive boxes (one per type, JSON values) + sync
  queue + preferences. AES key generated once, kept in secure storage; falls
  back to unencrypted rather than crashing if the keychain is unavailable.
- **`SyncEngine` / `SyncRepository<T>`** — connectivity monitoring + local-first
  CRUD.

```dart
final engine = SyncEngine(configs: [
  EntitySyncConfig<Note>(
    typeKey: 'notes',
    fromJson: Note.fromJson,
    fetchRemote: (uid) async =>
        (await api.get('/api/v1/notes', queryParams: {'user': uid}))['items']
            .cast<Map<String, dynamic>>(),
    upsertRemote: (json) => api.post('/api/v1/notes', body: json),
    deleteRemote: (id) => api.delete('/api/v1/notes/$id'),
  ),
]);
await engine.init();

final notes = engine.repository<Note>('notes');
await notes.save(note);            // local immediately; remote when online, else queued
final all = await notes.getAll(userId);   // local-first, merged with remote when online
engine.onlineStream.listen((online) { /* update a banner */ });
```

**Behavior**

- **Writes:** local first, then remote when online; on failure the op is queued
  and retried on reconnect (`processQueue`).
- **Reads:** return local immediately; when online, merge with remote
  (remote wins, local-only unsynced rows preserved) and refresh the cache.
- **Conflict policy:** last-write-wins by `updatedAt`. For stronger guarantees
  (server-authoritative merge, vector clocks), customize `SyncRepository.getAll`.
- **Sign-out:** call `engine.clearLocalData()` to wipe the encrypted cache + queue.

**Storage choice / forui note:** this uses Hive at runtime only (JSON values, no
`hive_generator`), so it does **not** trigger the forui analyzer conflict. If you
prefer `isar` or `sqflite` (see `scaffold.config.yaml` → `offline.local_storage`),
reimplement `OfflineStore` against that backend — the engine and `SyncableEntity`
contract stay the same.
