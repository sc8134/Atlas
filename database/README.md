# Atlas local database

Alembic owns the SQLite schema used by the service. Apply migrations with:

```powershell
.\.venv\Scripts\python.exe -m alembic -c database\alembic.ini upgrade head
```

The connection URL resolves in this order: the `sqlalchemy.url` option in
`alembic.ini`, the `ATLAS_DATABASE_URL` environment variable, and the service
default under `%LOCALAPPDATA%\AtlasAI\atlas.db`. The service also applies
`upgrade head` on startup, using the migrations folder bundled next to the
executable for frozen builds.
