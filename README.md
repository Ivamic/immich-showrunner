<p align="center">
  <img src="docs/images/logo.svg" width="96" height="96" alt="Showrunner for Immich logo">
</p>

<h1 align="center">Showrunner for Immich</h1>

<p align="center">
  Your Immich albums as TV shows in Jellyfin and Kodi — every video an episode, no files copied.
</p>

<p align="center">
  <a href="https://github.com/Ivamic/immich-showrunner/releases"><img src="https://img.shields.io/github/v/release/Ivamic/immich-showrunner?include_prereleases&sort=semver" alt="Release"></a>
  <a href="https://github.com/Ivamic/immich-showrunner/actions/workflows/ci.yml"><img src="https://github.com/Ivamic/immich-showrunner/actions/workflows/ci.yml/badge.svg?branch=main" alt="CI"></a>
  <a href="LICENSE"><img src="https://img.shields.io/github/license/Ivamic/immich-showrunner" alt="License: AGPL-3.0"></a>
  <img src="https://img.shields.io/badge/self--hosted-Docker%20Compose-2496ED?logo=docker&logoColor=white" alt="Self-hosted with Docker Compose">
</p>

<p align="center">
  <b>English</b> · <a href="README.de.md">Deutsch</a> · <a href="README.fr.md">Français</a> · <a href="README.it.md">Italiano</a> · <a href="README.ru.md">Русский</a>
</p>

> **Status: early development.** Shared albums become shows in Jellyfin and Kodi with posters,
> pictures and people, follow the changes in Immich, and can be corrected on a web page. Expect bugs and
> changes between versions.

Works with Immich 4 and 3 (Immich 3 is still supported, but was last tested actively with 0.7.1),
Jellyfin 12 and Kodi 21; Jellyfin may run in Docker or be installed as a package, Kodi reads its
folder over SMB.

A self-hosted companion app for [Immich](https://immich.app). It makes the videos of your Immich
albums appear in [Jellyfin](https://jellyfin.org) and [Kodi](https://kodi.tv) as ordinary library
items: an album becomes a show, each video an episode, in the order they were filmed. The video
files stay where they are; each media server gets a folder of links with metadata next to them.

Typical use case: a family video archive kept in Immich, watched on the TV through Jellyfin or
Kodi.

## Screenshots

<table>
  <tr>
    <td colspan="2" width="100%"><a href="docs/images/screenshots/artwork-styles.webp"><img src="docs/images/screenshots/artwork-styles.webp" alt="One album in each of the nine styles of the drawn pictures"></a><br><sub>One album in each of the nine styles of the drawn pictures</sub></td>
  </tr>
  <tr>
    <td width="50%"><a href="docs/images/screenshots/jellyfin-artwork-shows.webp"><img src="docs/images/screenshots/jellyfin-artwork-shows.webp" alt="Jellyfin: the shows with their drawn posters"></a><br><sub>Jellyfin: the shows with their drawn posters</sub></td>
    <td width="50%"><a href="docs/images/screenshots/jellyfin-artwork-show.webp"><img src="docs/images/screenshots/jellyfin-artwork-show.webp" alt="Jellyfin: a show with its drawn poster, backdrop and logo"></a><br><sub>Jellyfin: a show with its drawn poster, backdrop and logo</sub></td>
  </tr>
  <tr>
    <td width="50%"><a href="docs/images/screenshots/app-artwork.webp"><img src="docs/images/screenshots/app-artwork.webp" alt="The page: the pictures of an album, each with other frames and a pin"></a><br><sub>The page: the pictures of an album, each with other frames and a pin</sub></td>
    <td width="50%"><a href="docs/images/screenshots/app-artwork-look.webp"><img src="docs/images/screenshots/app-artwork-look.webp" alt="The page: another style, side by side before it is applied"></a><br><sub>The page: another style, side by side before it is applied</sub></td>
  </tr>
</table>

<table>
  <tr>
    <td width="50%"><a href="docs/images/screenshots/jellyfin-shows.webp"><img src="docs/images/screenshots/jellyfin-shows.webp" alt="Jellyfin: albums as shows"></a><br><sub>Jellyfin: albums as shows</sub></td>
    <td width="50%"><a href="docs/images/screenshots/jellyfin-season.webp"><img src="docs/images/screenshots/jellyfin-season.webp" alt="Jellyfin: a season, titles from the descriptions in Immich"></a><br><sub>Jellyfin: a season, titles from the descriptions in Immich</sub></td>
  </tr>
  <tr>
    <td width="50%"><a href="docs/images/screenshots/kodi-shows.webp"><img src="docs/images/screenshots/kodi-shows.webp" alt="Kodi: the same shows, from a folder of its own"></a><br><sub>Kodi: the same shows, from a folder of its own</sub></td>
    <td width="50%"><a href="docs/images/screenshots/kodi-episode.webp"><img src="docs/images/screenshots/kodi-episode.webp" alt="Kodi: people with their faces from Immich"></a><br><sub>Kodi: people with their faces from Immich</sub></td>
  </tr>
  <tr>
    <td width="50%"><a href="docs/images/screenshots/app-album.webp"><img src="docs/images/screenshots/app-album.webp" alt="The page: an album, its seasons and episodes"></a><br><sub>The page: an album, its seasons and episodes</sub></td>
    <td width="50%"><a href="docs/images/screenshots/app-people.webp"><img src="docs/images/screenshots/app-people.webp" alt="The page: people and their names"></a><br><sub>The page: people and their names</sub></td>
  </tr>
</table>

<sub>The videos in the screenshots are made from pictures of Wikimedia Commons in the public domain or under CC0.</sub>

## Idea

- **You choose in Immich, not in another app.** Create one Immich user for the media server and
  share an album with it: its videos show up in the media server. Stop sharing, and they are gone.
- **Album = show, video = episode.** Seasons are the years of filming, or one season per album.
  The title of an episode is the first line of the video's description in Immich, or the time
  it was filmed; the pictures of the episodes are those of Immich.
- **Pictures of its own.** The poster, landscape picture, backdrop and logo of a show and a
  poster for every season are drawn from frames of the album's videos, with the faces kept in view,
  in one of nine styles. No AI image generation: it all runs on the CPU of your server. On the page,
  try another style or other frames, for all the pictures or just one, and pin the ones you like.
- **Slideshows of the photos** (on by default, switched off on the page): one video a year from the photos of an
  album, among the specials of its show, with music from a free set or your own, the photos changing
  on the beats and the camera moving slowly towards the faces. Screenshots, documents and near copies
  are left out. It all runs on the CPU of your server; your photos never leave it.
- **People from Immich**, under names of their own for the media server ("Mum" can stay "Mum"
  in your library), marked with a short prefix so that they never mix with the actors of your
  film library.
- **Works by itself**, with a web page for the cases where it guessed wrong: rename a show or
  an episode, change the order, hide a video, name people and describe them. In English, German,
  French, Italian and Russian.
- **Jellyfin, Kodi, or both.** A folder for each, from the same albums and the same corrections,
  and both are told about every change. Kodi needs no add-on and looks nothing up on the
  internet; Kodi with the Jellyfin add-on sees the shows through Jellyfin.

## Principles

- **No copies.** Not a single video file is duplicated.
- **The Immich library is read-only.** The app never changes, moves or deletes files of Immich.
  It writes only to its own folders and removes only what it created there.
- **Nothing is written to Immich on its own.** The background sync uses a read-only API key,
  and your corrections are kept in the app's own database. The exceptions are what you do
  yourself on the app's page for the media server's user: naming a person shared with it, for
  that user only, and accepting an invitation into a group.
- **Rebuildable.** The folders for the media servers can be deleted and built again.
- **Asks GitHub only for the latest version.** Twice a day the server asks GitHub for the number
  of the latest release, to show on the page that a newer one is out. GitHub sees the IP address
  of the server; no photos, names or addresses are sent. It can be turned off on the status page.

## Slideshows

The photos of every album become videos with music, made on the CPU of your server: one for each
year, "Photos 2024", among the specials (Season 0) of its show, after the episodes of that year.
They are on by default; switch them off on the Slideshows page, or for one album on its page.

1. **The photos are looked at** once, in the background of the syncs: what each shows, by an image
   model (CLIP) on the CPU, the faces from Immich, the near copies.
2. **A cut list**: the photos in the order they were taken, cut into scenes by pauses and moves.
   Near copies become their best photo; screenshots, documents and receipts are left out, never a
   photo with a face. A year gets a slideshow for each 150 photos left, each one piece of music
   and as many photos as the piece holds; each day gives a share of them, chosen by what they are
   worth and where they were taken.
3. **The music** follows what the photos show (calm, bright, upbeat, cinematic), from a free set of
   35 pieces or your own. Its beats and bars are found by a music model on the CPU: the photos
   change on the first beat of a bar, each photo of a scene for the same number of bars, a new
   scene where the music begins a new part, and the video ends with its piece.
4. **The picture**: the camera moves slowly towards the faces, a standing photo is shown whole over
   a blurred copy of itself, a panorama is travelled along; dissolves within a scene, fades between
   scenes.
5. **The title and the credits** in the style of the album: its name; under it, smaller, the date
   ("March–July 2024" for a part of a year); and where the photos were taken, up to three cities.
   The text of slideshows can be in any of the five languages of the page.

On the page of an album: its slideshows, to watch or download, the mood of its music, and why each
photo was left out. The first time, a large library takes hours; slideshows appear one by one, the
newest years first. `showrunner preview-titles` draws only their titles, in minutes, to look them
over. [More on slideshows](docs/install.md#9-slideshows).

## Installation

Showrunner runs with Docker Compose on the machine that holds the Immich library; Jellyfin may run
in Docker or be installed as a system package, and Kodi reads its folder over SMB. The image is
ready-made, for `amd64` and `arm64`:

```sh
mkdir immich-showrunner && cd immich-showrunner
curl -L -o compose.yaml https://github.com/Ivamic/immich-showrunner/releases/latest/download/compose.yaml
curl -L -o example.env https://github.com/Ivamic/immich-showrunner/releases/latest/download/example.env
cp example.env .env      # addresses and keys of Immich, Jellyfin and Kodi, folders
docker compose run --rm app check
docker compose run --rm app sync --dry-run
docker compose up -d
```

Updating is `docker compose pull && docker compose up -d`. [Installation step by step](docs/install.md):
the user and the API key in Immich, the path mapping, the libraries in Jellyfin and Kodi, the web
page, people.

## Architecture

- Python (FastAPI), PostgreSQL; one container for the app and one for its database.
- The web page is a SvelteKit app built into the image and served by the app.
- The app container mounts only its output folders. It reads Immich over the API with a read-only
  key and never sees the files of the library.
- A sync first makes a plan from what Immich reports and from the registry of the files the app
  created, then carries it out; `sync --dry-run` stops after the plan.

## Support the project

Showrunner is free and developed in spare time. If you find it useful, you can support its
development with a donation in cryptocurrency. Starring the repository, reporting bugs and
sharing the project help too.

| Currency | Network | Address |
|---|---|---|
| USDT | TRON (TRC-20) | `TAqGEvmDTw2ro4BKQmcPPtqK5xEMfNaiSX` |
| ETH, USDT and other tokens | Ethereum and EVM networks (Base, Polygon, Arbitrum…) | `0x783C192d69fE5E9DAfa1dC2c41FeE272122AE031` |
| SOL | Solana | `38gidbL2ocv5c6CK7zP7c3QWVHisYyqhnrMV3tuaYpgp` |
| BTC | Bitcoin | `bc1qsdys5hvx7vlxp25mz77hfgz2l35x8klc8z2npx` |

Please double-check the network before sending: funds sent over a different network may be lost.

## License

Copyright (C) 2026 Ivamic.

[GNU Affero General Public License v3.0 or later](LICENSE) (`AGPL-3.0-or-later`).

**Name and logo.** The name "Showrunner for Immich" and its logo (`docs/images/logo.svg`,
`frontend/src/lib/assets/favicon.svg` and the mark drawn in `frontend/src/lib/ui/Brand.svelte`) are
not licensed under the AGPL; all rights are reserved by the author. You may use them to refer to
this project. Forks and modified versions must use a different name and logo.

## AI assistance

This project is developed with the help of AI tools (Claude by Anthropic).
All code is reviewed and maintained by a human author.

## Disclaimer

This is an independent community project. It is not affiliated with or endorsed by the
Immich project, FUTO, the Jellyfin project or the Kodi Foundation.
