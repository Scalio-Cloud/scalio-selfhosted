# Scalio Self-hosted

Öffentliches Repo für die Installation der Scalio-Apps auf eigener Infrastruktur (Linux). Hier liegen:

- `get.sh`: das Installationsscript hinter `https://get.scaliocloud.com`. Es installiert Docker und startet den
  **Scalio Installer**; alles Weitere läuft im Browser.
- `index.html`, `CNAME`, `.nojekyll`: GitHub Pages hinter `get.scaliocloud.com` (Pages aus `main`, Wurzel). `index.html`
  ist eine Kopie von `get.sh` (nach jeder Änderung `cp get.sh index.html`); `tests/test_site.py` prüft das.
  `get.sh` installiert im Kanal `public` eine feste Version des Installers (`SETUP_VERSION`, kein `:latest`); «Publish
  Release» von scalio-setup setzt sie bei jedem Release.
- `get.sh.sig`: Ed25519-Signatur über die Bytes von `get.sh`, mit demselben Schlüssel wie der Index. Der Workflow
  «Sign get.sh» schreibt sie nach jeder Änderung an `get.sh` auf `main` (braucht die Org-Secrets
  `SELFHOSTED_SIGNING_KEY` und `SELFHOSTED_INDEX_TOKEN`). `scalio-update` (ISO, VM-Images) führt eine geladene `get.sh`
  nur mit gültiger Signatur aus, sonst die vorhandene.
- `index/`: der signierte Release-Index. Der Scalio Installer liest ihn, prüft die Signatur und holt die Images der
  Apps nur über ihren Digest.
- `tools/`: Prüfung des App-Manifests und Werkzeug für den Index (Python 3.12+, `pyyaml`, `cryptography`).
- Releases: `installer-<version>` für den Scalio Installer und `<app>-<version>` für jede App, mit Release Notes.

Hier liegen keine Geheimnisse, keine Kundendaten und keine internen Adressen.

## App-Manifest

Jede App legt `selfhosted/scalio-app.yml` (Format `scalio.app/v1`) in ihr Repo und ihr Image. Der Scalio Installer baut
daraus `docker-compose.yml` und `.env` der App.

```yaml
apiVersion: scalio.app/v1
app: citadel
product: Scalio Citadel
setup: 0.1.0          # kleinste Version des Scalio Installers
memory_mb: 1536       # RAM inkl. Datenbank
database: postgres    # PostgreSQL (postgres:16), nur für diese App
public: frontend      # Dienst hinter dem Hostnamen der App (über Caddy)
port: 8080
secrets:              # erzeugt der Installer einmal, stehen auf dem Notfallblatt
  - {name: JWT_SECRET, format: hex}       # hex | b64 | fernet, je 32 Byte
  - {name: ENCRYPTION_KEY, format: hex}
license_env: CITADEL_LICENSE_KEY
env:                  # für alle Dienste mit «env: common»
  DATABASE_URL: "{{postgres_url}}"
  JWT_SECRET: "{{secret.JWT_SECRET}}"
  ENCRYPTION_KEY: "{{secret.ENCRYPTION_KEY}}"
  APP_PUBLIC_URL: "{{public_url}}"
  FRONTEND_URL: "{{public_url}}"
  SETUP_CODE: "{{setup_code}}"
  SCALIO_APP_LINKS: "{{app_links}}"
  ALLOW_REGISTRATION: "false"
services:
  backend:  {image: backend, env: common, healthcheck: /api/health, expose: 8001}
  frontend: {image: frontend, environment: {BACKEND_URL: "http://backend:8001"}}
```

Aktuelle Scalio-Apps (`0.5.x` bzw. `1.5.x`) laufen auf Rust und PostgreSQL: kein MongoDB, keine AVX-CPU-Anforderung und
kein MongoDB-zu-PostgreSQL-Migrationspfad nötig.

Platzhalter: `{{postgres_url}}`, `{{public_url}}`, `{{setup_code}}`, `{{app_links}}`, `{{secret.<NAME>}}`. Keine Ports
auf dem Host, kein Docker-Socket, keine Host-Pfade. Prüfen:

```sh
python tools/selfhosted_manifest.py check <app-repo>
```

Das vergleicht das Manifest zusätzlich mit der SaaS-Vorlage der App (`backend/tenant_template/docker.json`), damit
beide dieselben Dienste und Variablen kennen.

## Release-Index

`index/index.json` (`scalio.selfhosted-index/v1`) listet pro App die Versionen, neueste zuerst, mit Digest jedes
Images, der Prüfsumme des Manifests (`index/<app>/<version>.yml`) und der Mindestversion des Installers.
`index/index.json.sig` ist die Ed25519-Signatur über die Bytes von `index.json`. Eine Version wird nie geändert, nur
zurückgezogen (`withdrawn`).

Kanäle: Einträge ohne Feld `channel` sind Releases (`stable`, finale Versionen wie `1.3.0`). Eine **Vorabversion**
(Release Candidate wie `1.3.0rc2`) trägt `"channel": "prerelease"`; der Scalio Installer bietet sie nur Apps an, deren
Admin «Vorabversionen anzeigen» eingeschaltet hat. Reihenfolge: `1.3.0rc1` < `1.3.0rc2` < `1.3.0`. Eine Vorabversion
muss neuer sein als das neueste Release. Wird sie zum Release, kommt ein neuer Eintrag `1.3.0` mit denselben Digests
dazu; die Vorabversionen bleiben unverändert. Zurückgezogene Versionen (`withdrawn` mit Grund) bietet der Installer
nicht mehr an; wer sie installiert hat, bleibt darauf bis zum nächsten Update.

```sh
python tools/selfhosted_index.py verify --public-key <öffentlicher Schlüssel>
python tools/selfhosted_index.py verify-file get.sh --public-key <öffentlicher Schlüssel>
```

Neue Versionen trägt nur der Release-Workflow von Scalio ein. Hinweis zum Stand: Der signierte Index in `index/` enthält
derzeit noch die veröffentlichten `0.4.x`-/`1.4.9`-Versionen; die Rust/PostgreSQL-Releases (`0.5.x`/`1.5.x`) sowie
weitere Apps (z. B. `kontor`, `crew`, `gateway`) folgen über den signierten Release-Workflow, sobald ihre
`selfhosted-*`-Images gebaut und freigegeben sind (Vorab-Builds auf Rust/PostgreSQL liegen bereits im Kanal `rc`).

### Labor-Kanäle

Die Branches `channel-dev` und `channel-rc` enthalten je einen eigenen Index mit `"channel": "dev"` bzw. `"rc"`:
pro App nur den neusten Dev-Build (`dev-<commit>`) oder Release Candidate, signiert mit einem eigenen
Staging-Schlüssel. Sie sind nur für die Laborserver von Scalio (die Images sind privat). Ein Installer im Kanal
`public` nimmt diese Indizes nie an. Start auf einem Laborserver:

```sh
sudo docker login ghcr.io
curl -fsSL https://raw.githubusercontent.com/Scalio-Cloud/scalio-selfhosted/main/get.sh -o get.sh
sudo SCALIO_CHANNEL=dev bash get.sh
```

## ISO (Ubuntu Server mit Scalio)

`image/` baut ein ISO aus dem offiziellen Ubuntu-Server-ISO (Prüfsumme gegen die signierte `SHA256SUMS` von Ubuntu)
mit Autoinstall: Es fragt nur Sprache und Tastatur, Netzwerk, das Administrator-Konto und SSH (kein Standardkonto,
kein Standardpasswort), nimmt die ganze erste Platte, schaltet die Firewall (22, 80, 443) und die automatischen
Sicherheitsupdates ein. SSH: Wird bei der Installation ein Schlüssel importiert (z. B. von GitHub), geht SSH nur noch mit
Schlüssel, sonst bleibt die Anmeldung mit Passwort offen (fail2ban). Beim ersten Start holt `scalio-update` die neuste `get.sh` samt `get.sh.sig`, prüft die Signatur (öffentlicher Schlüssel des Index, fest im Image) und führt sie aus (ohne Internet oder ohne gültige Signatur die vom ISO); danach zeigt
die Konsole vor der Anmeldung die Adresse und Hinweise (ohne den Einmal-Code im Klartext oder im Log). Nach der Anmeldung (Konsole, SSH) zeigt `motd` Adresse und, solange noch niemand angemeldet war, den Einmal-Code. `sudo scalio-code` gibt einen neuen Anmelde-Code (einmal, 30 Minuten), `sudo scalio-update` aktualisiert den Installer später jederzeit (Apps und Daten
bleiben). Der Kanal steht in `/opt/scalio-image/channel` (Build mit `SCALIO_CHANNEL`, Standard public).

```sh
image/build-iso.sh            # braucht curl, gpg und xorriso
```

Workflow «ISO» baut es von Hand oder bei jedem Release `installer-<version>` und legt es 14 Tage als Artefakt ab.
Ein Release lädt es ausserdem in den öffentlichen Cloudflare-R2-Bucket `scalio-iso`, nach `<version>/` mit `SHA256SUMS`,
dazu `latest.txt`; die zwei neusten Versionen bleiben. Prüfen nach dem Download:

```sh
sha256sum -c SHA256SUMS
```

## VM-Images (VHDX, OVA, qcow2)

`image/build-vm.sh` baut aus dem offiziellen Ubuntu-Cloud-Image (Prüfsumme gegen die signierte `SHA256SUMS` von
cloud-images.ubuntu.com) fertige Platten mit 40 GB (wächst beim ersten Start mit), 2 vCPU und 4 GB RAM in der OVA:

- `…-amd64.vhdx.zip` für Hyper-V: VM der **Generation 2**, Secure-Boot-Vorlage «Microsoft UEFI Certificate Authority».
- `…-amd64.ova` für VMware (ESXi, Workstation), Proxmox VE (Import einer OVA) und VirtualBox.
- `…-amd64.qcow2` für Proxmox (`qm importdisk`) und KVM.

Wie beim ISO: kein Standardkonto, kein Standardpasswort, Firewall 22/80/443, fail2ban, automatische Sicherheitsupdates
(Neustart nur im Wartungsfenster des Installers). Ein Konto kommt entweder über cloud-init (Proxmox «Cloud-Init», VMware
vApp-Felder «password» / «public-keys») oder beim ersten Start auf der Konsole: Tastatur, Benutzername, Passwort und auf
Wunsch die SSH-Schlüssel eines GitHub-Kontos. SSH geht nur mit Schlüssel. Danach richtet `scalio-firstboot` den Installer
ein und die Konsole zeigt vor der Anmeldung die Adresse; der Einmal-Code erscheint erst nach der Anmeldung oder über `sudo scalio-code`.

```sh
image/build-vm.sh             # braucht curl, gpg, qemu-utils, libguestfs-tools, zip (als root)
image/boot-test.sh <platte> [bios|uefi]
```

Workflow «VM images» baut die Platten von Hand, bei jedem Release `installer-<version>` und bei Änderungen in einem PR,
startet die OVA-Platte (BIOS) und die VHDX (UEFI) in QEMU/KVM und prüft Anmeldung, Firewall, fail2ban, Plattengrösse
und den ersten Start; die Platten bleiben 14 Tage als Artefakt, ein Release legt sie neben das ISO in `scalio-iso/<version>/`
(je mit `.sha256`).

## Entwicklung

```sh
python -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
.venv/bin/pytest -q && .venv/bin/ruff check tools tests && bash -n get.sh image/*.sh
```
