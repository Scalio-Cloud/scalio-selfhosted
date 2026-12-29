# Scalio Self-hosted (`scalio-selfhosted`)

Öffentliches Repository für die Self-hosted-Installation der Scalio-Apps auf Linux (`get.sh`, `index.html`, `get.sh.sig`, signierter Release-Index `index/`, Werkzeuge in `tools/`, ISO-/VM-Skripte in `image/`).

## Architektur und Grundsätze

- Aktuelle Scalio-Apps (`0.5.x` bzw. `1.5.x`) laufen auf Rust und PostgreSQL (`database: postgres`). Es werden weder MongoDB noch AVX-CPU-Erweiterungen vorausgesetzt, und es ist kein MongoDB-zu-PostgreSQL-Migrationspfad erforderlich.
- Deutsche Texte strikt in Schweizer Rechtschreibung (immer `ss`).
- Öffentliches Repository: **keine** Geheimnisse, Schlüssel, Kundendaten, internen Adressen oder internen Ticket-/Doku-/Architektur-Verweise.

## Verbindliche Invarianten

1. **`get.sh` und `index.html`:** Nach jeder Änderung an `get.sh` sofort `cp get.sh index.html` ausführen (`tests/test_site.py`).
2. **Signaturen:**
   - `get.sh.sig` wird nach einem Merge an `get.sh` auf `main` automatisch vom Workflow «Sign get.sh» neu signiert.
   - `index/index.json` und `index/index.json.sig` werden ausschliesslich über den signierten Release-Workflow aktualisiert; bestehende Manifeste unter `index/<app>/<version>.yml` nie nachträglich verändern (`manifest_sha256` und Ed25519-Signatur).
3. **Sicherheit im Erststart (`image/scalio-firstboot.sh`):** Der Einmal-Code (`first-code`) darf niemals im Klartext in `/etc/issue.d/scalio.issue` oder ungeschützt bzw. unmaskiert in `/var/log/scalio-firstboot.log` landen.
4. **Manifest-Prüfung (`tools/selfhosted_manifest.py`):** Format `scalio.app/v1`; vor Änderungen die Gleichheit mit dem gemeinsamen Release-Werkzeug abstimmen.

## Tests und Prüfungen

```sh
ruff check tools tests
pytest -q
bash -n get.sh image/*.sh
```

## Git und Pull Requests

- Niemals direkt auf `main` arbeiten oder pushen; immer einen eigenen Branch und einen Pull Request erstellen.
- Änderungen unter `.github/` in der PR-Beschreibung oben deutlich markieren (werden vom Maintainer gemergt).
- Neue Bug- und Security-Fixes enthalten einen automatisierten Regressionstest.
