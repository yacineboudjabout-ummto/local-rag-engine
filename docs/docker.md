# Running with Docker

```bash
docker compose up --build
```

Then open <http://localhost:3000>. The two search models (about 220 MB) are downloaded into a volume when they are first
needed, so the first document and the first search take longer.
Both ports are published on 127.0.0.1, so other computers on your network cannot reach the application. Do not change
this: it has no login.

The library lives in the volume `library`, not in `data/`. `docker compose down` keeps it, `docker compose down -v`
deletes it.

## Ollama

If Ollama runs on the same computer, it usually listens on 127.0.0.1 only, where a container cannot reach it. Let it
listen on Docker's address as well, then choose Ollama in Settings with the address `http://host.docker.internal:11434`:

```bash
OLLAMA_HOST=172.17.0.1 ollama serve
```

Do not use `0.0.0.0` on a network you do not trust, because everybody on it could then use your Ollama.

## Backup

```bash
docker compose exec backend python -m app.backup create /tmp/library.zip
```

```bash
docker compose cp backend:/tmp/library.zip .
```
