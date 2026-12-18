<p align="center">
  <img src="docs/images/logo.svg" width="96" height="96" alt="Logo von Showrunner for Immich">
</p>

<h1 align="center">Showrunner for Immich</h1>

<p align="center">
  Ihre Immich-Alben als Serien in Jellyfin und Kodi – jedes Video eine Folge, keine Datei kopiert.
</p>

<p align="center">
  <a href="https://github.com/Ivamic/immich-showrunner/releases"><img src="https://img.shields.io/github/v/release/Ivamic/immich-showrunner?include_prereleases&sort=semver" alt="Release"></a>
  <a href="https://github.com/Ivamic/immich-showrunner/actions/workflows/ci.yml"><img src="https://github.com/Ivamic/immich-showrunner/actions/workflows/ci.yml/badge.svg?branch=main" alt="CI"></a>
  <a href="LICENSE"><img src="https://img.shields.io/github/license/Ivamic/immich-showrunner" alt="Lizenz: AGPL-3.0"></a>
  <img src="https://img.shields.io/badge/self--hosted-Docker%20Compose-2496ED?logo=docker&logoColor=white" alt="Selbst gehostet mit Docker Compose">
</p>

<p align="center">
  <a href="README.md">English</a> · <b>Deutsch</b> · <a href="README.fr.md">Français</a> · <a href="README.it.md">Italiano</a> · <a href="README.ru.md">Русский</a>
</p>

> **Status: frühe Entwicklung.** Geteilte Alben werden zu Serien in Jellyfin und Kodi mit Postern,
> Bildern und Personen, folgen den Änderungen in Immich und lassen sich auf einer Webseite korrigieren.
> Rechnen Sie mit Fehlern und Änderungen zwischen den Versionen.

Funktioniert mit Immich 4 und 3 (Immich 3 wird weiter unterstützt, zuletzt aktiv getestet mit
0.7.1), Jellyfin 12 und Kodi 21; Jellyfin kann in Docker laufen oder als Paket installiert sein, Kodi
liest seinen Ordner über SMB.

Eine selbst gehostete Begleit-App für [Immich](https://immich.app). Sie lässt die Videos Ihrer
Immich-Alben in [Jellyfin](https://jellyfin.org) und [Kodi](https://kodi.tv) als ganz normale
Bibliothekseinträge erscheinen: ein Album wird zur Serie, jedes Video zu einer Folge, in der
Reihenfolge der Aufnahme. Die Videodateien bleiben, wo sie sind; jeder Medienserver bekommt einen
Ordner mit Verknüpfungen und Metadaten daneben.

Typischer Einsatz: ein Familien-Videoarchiv in Immich, angeschaut auf dem Fernseher über Jellyfin
oder Kodi.

## Bildschirmfotos

<table>
  <tr>
    <td colspan="2" width="100%"><a href="docs/images/screenshots/artwork-styles.webp"><img src="docs/images/screenshots/artwork-styles.webp" alt="Ein Album in jedem der neun Stile der gezeichneten Bilder"></a><br><sub>Ein Album in jedem der neun Stile der gezeichneten Bilder</sub></td>
  </tr>
  <tr>
    <td width="50%"><a href="docs/images/screenshots/jellyfin-artwork-shows.webp"><img src="docs/images/screenshots/jellyfin-artwork-shows.webp" alt="Jellyfin: die Serien mit ihren gezeichneten Postern"></a><br><sub>Jellyfin: die Serien mit ihren gezeichneten Postern</sub></td>
    <td width="50%"><a href="docs/images/screenshots/jellyfin-artwork-show.webp"><img src="docs/images/screenshots/jellyfin-artwork-show.webp" alt="Jellyfin: eine Serie mit gezeichnetem Poster, Hintergrund und Logo"></a><br><sub>Jellyfin: eine Serie mit gezeichnetem Poster, Hintergrund und Logo</sub></td>
  </tr>
  <tr>
    <td width="50%"><a href="docs/images/screenshots/app-artwork.webp"><img src="docs/images/screenshots/app-artwork.webp" alt="Die Seite: die Bilder eines Albums, jedes mit anderen Einzelbildern und einer Nadel"></a><br><sub>Die Seite: die Bilder eines Albums, jedes mit anderen Einzelbildern und einer Nadel</sub></td>
    <td width="50%"><a href="docs/images/screenshots/app-artwork-look.webp"><img src="docs/images/screenshots/app-artwork-look.webp" alt="Die Seite: ein anderer Stil, nebeneinander, bevor er übernommen wird"></a><br><sub>Die Seite: ein anderer Stil, nebeneinander, bevor er übernommen wird</sub></td>
  </tr>
</table>

<table>
  <tr>
    <td width="50%"><a href="docs/images/screenshots/jellyfin-shows.webp"><img src="docs/images/screenshots/jellyfin-shows.webp" alt="Jellyfin: Alben als Serien"></a><br><sub>Jellyfin: Alben als Serien</sub></td>
    <td width="50%"><a href="docs/images/screenshots/jellyfin-season.webp"><img src="docs/images/screenshots/jellyfin-season.webp" alt="Jellyfin: eine Staffel, Titel aus den Beschreibungen in Immich"></a><br><sub>Jellyfin: eine Staffel, Titel aus den Beschreibungen in Immich</sub></td>
  </tr>
  <tr>
    <td width="50%"><a href="docs/images/screenshots/kodi-shows.webp"><img src="docs/images/screenshots/kodi-shows.webp" alt="Kodi: dieselben Serien, aus einem eigenen Ordner"></a><br><sub>Kodi: dieselben Serien, aus einem eigenen Ordner</sub></td>
    <td width="50%"><a href="docs/images/screenshots/kodi-episode.webp"><img src="docs/images/screenshots/kodi-episode.webp" alt="Kodi: Personen mit ihren Gesichtern aus Immich"></a><br><sub>Kodi: Personen mit ihren Gesichtern aus Immich</sub></td>
  </tr>
  <tr>
    <td width="50%"><a href="docs/images/screenshots/app-album.webp"><img src="docs/images/screenshots/app-album.webp" alt="Die Seite: ein Album, seine Staffeln und Folgen"></a><br><sub>Die Seite: ein Album, seine Staffeln und Folgen</sub></td>
    <td width="50%"><a href="docs/images/screenshots/app-people.webp"><img src="docs/images/screenshots/app-people.webp" alt="Die Seite: Personen und ihre Namen"></a><br><sub>Die Seite: Personen und ihre Namen</sub></td>
  </tr>
</table>

<sub>Die Videos auf den Bildschirmfotos sind aus gemeinfreien oder CC0-Bildern von Wikimedia Commons gemacht.</sub>

## Idee

- **Sie wählen in Immich, nicht in einer weiteren App.** Legen Sie in Immich einen Benutzer für
  den Medienserver an und teilen Sie ein Album mit ihm: seine Videos erscheinen im Medienserver. Teilen
  Sie es nicht mehr, verschwinden sie.
- **Album = Serie, Video = Folge.** Staffeln sind die Aufnahmejahre oder eine Staffel pro Album.
  Der Titel einer Folge ist die erste Zeile der Videobeschreibung in Immich oder der
  Aufnahmezeitpunkt; die Bilder der Folgen sind die aus Immich.
- **Eigene Bilder.** Poster, Querformatbild, Hintergrund und Logo einer Serie und ein Poster für
  jede Staffel werden aus Einzelbildern der Videos des Albums gezeichnet, die Gesichter im Blick, in
  einem von neun Stilen. Ohne KI-Bildgenerierung: alles läuft auf der CPU Ihres Servers. Auf der
  Seite probieren Sie einen anderen Stil oder andere Einzelbilder, für alle Bilder oder nur eines,
  und heften die an, die Ihnen gefallen.
- **Diashows aus den Fotos** (standardmäßig an, auf der Webseite abschaltbar): ein Video pro Jahr aus den Fotos
  eines Albums, unter den Specials seiner Serie, mit Musik aus einer freien Auswahl oder eigener
  Musik; die Fotos wechseln im Takt, die Kamera fährt langsam auf die Gesichter zu. Screenshots,
  Dokumente und fast gleiche Fotos bleiben weg. Alles läuft auf der CPU Ihres Servers; Ihre Fotos
  verlassen ihn nicht.
- **Personen aus Immich**, unter eigenen Namen für den Medienserver („Mama“ darf bei Ihnen „Mama“
  bleiben), mit einem kurzen Präfix markiert, damit sie sich nie mit den Schauspielern Ihrer
  Filmbibliothek vermischen.
- **Läuft von selbst**, mit einer Webseite für die Fälle, in denen es falsch geraten hat: eine
  Serie oder Folge umbenennen, die Reihenfolge ändern, ein Video ausblenden, Personen benennen und
  beschreiben. Auf Englisch, Deutsch, Französisch, Italienisch und Russisch.
- **Jellyfin, Kodi oder beide.** Für jeden ein eigener Ordner, aus denselben Alben und mit
  denselben Korrekturen, und beide erfahren von jeder Änderung. Kodi braucht kein Add-on und sucht
  nichts im Internet; Kodi mit dem Jellyfin-Add-on sieht die Serien über Jellyfin.

## Grundsätze

- **Keine Kopien.** Keine einzige Videodatei wird dupliziert.
- **Die Immich-Bibliothek ist schreibgeschützt.** Die App ändert, verschiebt oder löscht niemals
  Dateien von Immich. Sie schreibt nur in ihre eigenen Ordner und entfernt dort nur, was sie
  selbst angelegt hat.
- **Nichts wird von selbst in Immich geschrieben.** Die Synchronisierung im Hintergrund nutzt
  einen API-Schlüssel nur zum Lesen, und Ihre Korrekturen liegen in der eigenen Datenbank der App.
  Ausnahmen sind, was Sie selbst auf der Seite für den Benutzer des Medienservers tun: einer mit
  ihm geteilten Person einen Namen geben (nur für diesen Benutzer) und eine Einladung in eine
  Gruppe annehmen.
- **Wiederherstellbar.** Die Ordner für die Medienserver können gelöscht und neu aufgebaut werden.
- **Fragt GitHub nur nach der neuesten Version.** Zweimal am Tag fragt der Server bei GitHub die
  Nummer der neuesten Version ab, um auf der Seite zu zeigen, dass eine neuere da ist. GitHub sieht
  die IP-Adresse des Servers; Fotos, Namen oder Adressen werden nicht gesendet. Abschaltbar auf der
  Seite „Status“.

## Diashows

Aus den Fotos jedes Albums werden Videos mit Musik, auf dem Prozessor Ihres Servers erstellt: eines
pro Jahr, „Photos 2024“, unter den Specials (Staffel 0) der Serie, nach den Folgen dieses Jahres.
Sie sind standardmäßig an; ausschalten lassen sie sich auf der Seite Diashows oder für ein Album
auf dessen Seite.

1. **Die Fotos werden angesehen**, einmal, im Hintergrund der Abgleiche: was jedes zeigt, mit einem
   Bildmodell (CLIP) auf dem Prozessor, die Gesichter aus Immich, die Beinahe-Kopien.
2. **Ein Schnittplan**: die Fotos in der Reihenfolge der Aufnahme, in Szenen geteilt nach Pausen und
   Ortswechseln. Beinahe-Kopien werden zu ihrem besten Foto; Bildschirmfotos, Dokumente und
   Quittungen bleiben draußen, nie ein Foto mit Gesicht. Ein Jahr dauert höchstens zwanzig Minuten,
   in Teilen von drei bis fünf; reichen zwanzig Minuten nicht für alle Fotos, gibt jeder Tag einen
   Anteil.
3. **Die Musik** folgt dem, was die Fotos zeigen (ruhig, hell, beschwingt, filmisch), aus einer
   freien Sammlung von 35 Stücken oder Ihren eigenen. Schläge und Takte findet ein Musikmodell auf
   der CPU: Die Fotos wechseln auf die Eins des Takts, jedes Foto einer Szene gleich viele Takte
   lang, eine neue Szene dort, wo ein neuer Teil der Musik beginnt, und das Video endet mit einer
   Phrase.
4. **Das Bild**: Die Kamera fährt langsam auf die Gesichter zu, ein Hochformat wird ganz über einer
   unscharfen Kopie seiner selbst gezeigt, ein Panorama wird abgefahren; Überblendungen innerhalb
   einer Szene, Abblenden zwischen den Szenen.
5. **Titel und Abspann** im Stil des Albums: sein Name; darunter, kleiner, das Datum („März–Juli
   2024“ für einen Teil eines Jahres); und wo die Fotos entstanden sind, bis zu drei Städte. Der
   Text der Diashows kann in jeder der fünf Sprachen der Seite sein.

Auf der Seite eines Albums: seine Diashows zum Ansehen oder Herunterladen, die Stimmung seiner
Musik und warum ein Foto weggelassen wurde. Beim ersten Mal braucht eine große Bibliothek Stunden;
die Diashows erscheinen nacheinander, die neuesten Jahre zuerst. `showrunner preview-titles`
zeichnet in wenigen Minuten nur ihre Titel, zum Durchsehen. [Mehr zu Diashows](docs/install.md#9-slideshows)
(auf Englisch).

## Installation

Showrunner läuft mit Docker Compose auf dem Rechner, auf dem die Immich-Bibliothek liegt; Jellyfin
kann in Docker laufen oder als Paket installiert sein, und Kodi liest seinen Ordner über SMB. Das
Image ist fertig gebaut, für `amd64` und `arm64`:

```sh
mkdir immich-showrunner && cd immich-showrunner
curl -L -o compose.yaml https://github.com/Ivamic/immich-showrunner/releases/latest/download/compose.yaml
curl -L -o example.env https://github.com/Ivamic/immich-showrunner/releases/latest/download/example.env
cp example.env .env      # Adressen und Schlüssel von Immich, Jellyfin und Kodi, Ordner
docker compose run --rm app check
docker compose run --rm app sync --dry-run
docker compose up -d
```

Aktualisieren: `docker compose pull && docker compose up -d`. [Installation Schritt für
Schritt](docs/install.md) (auf Englisch): der Benutzer und der API-Schlüssel in Immich, die
Pfadzuordnung, die Bibliotheken in Jellyfin und Kodi, die Webseite, Personen.

## Aufbau

- Python (FastAPI), PostgreSQL; ein Container für die App und einer für ihre Datenbank.
- Die Webseite ist eine SvelteKit-App, ins Image gebaut und von der App ausgeliefert.
- Der App-Container bindet nur seine Ausgabeordner ein. Immich liest er über die API mit einem
  Schlüssel nur zum Lesen und sieht die Dateien der Bibliothek nie.
- Eine Synchronisierung erstellt zuerst einen Plan aus dem, was Immich meldet, und aus dem
  Verzeichnis der von der App angelegten Dateien, und führt ihn dann aus; `sync --dry-run` hält
  nach dem Plan an.

## Das Projekt unterstützen

Showrunner ist kostenlos und entsteht in der Freizeit. Wenn es Ihnen nützt, können Sie die
Entwicklung mit einer Spende in Kryptowährung unterstützen. Ein Stern für das Repository,
Fehlermeldungen und das Weitererzählen helfen ebenfalls.

| Währung | Netzwerk | Adresse |
|---|---|---|
| USDT | TRON (TRC-20) | `TAqGEvmDTw2ro4BKQmcPPtqK5xEMfNaiSX` |
| ETH, USDT und andere Token | Ethereum und EVM-Netzwerke (Base, Polygon, Arbitrum…) | `0x783C192d69fE5E9DAfa1dC2c41FeE272122AE031` |
| SOL | Solana | `38gidbL2ocv5c6CK7zP7c3QWVHisYyqhnrMV3tuaYpgp` |
| BTC | Bitcoin | `bc1qsdys5hvx7vlxp25mz77hfgz2l35x8klc8z2npx` |

Prüfen Sie vor dem Senden das Netzwerk: Über ein anderes Netzwerk gesendete Beträge können
verloren gehen.

## Lizenz

Copyright (C) 2026 Ivamic.

[GNU Affero General Public License v3.0 oder neuer](LICENSE) (`AGPL-3.0-or-later`).

**Name und Logo.** Der Name „Showrunner for Immich“ und sein Logo (`docs/images/logo.svg`,
`frontend/src/lib/assets/favicon.svg` und das in `frontend/src/lib/ui/Brand.svelte` gezeichnete
Zeichen) stehen nicht unter der AGPL; alle Rechte liegen beim Autor. Sie dürfen sie verwenden, um
auf dieses Projekt zu verweisen. Forks und veränderte Versionen müssen einen anderen Namen und ein
anderes Logo verwenden.

## KI-Unterstützung

Dieses Projekt wird mit Hilfe von KI-Werkzeugen (Claude von Anthropic) entwickelt. Der gesamte
Code wird von einem menschlichen Autor geprüft und gepflegt.

## Haftungsausschluss

Dies ist ein unabhängiges Community-Projekt. Es steht in keiner Verbindung zum Immich-Projekt, zu
FUTO, zum Jellyfin-Projekt oder zur Kodi Foundation und wird von ihnen nicht unterstützt.
