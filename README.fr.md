<p align="center">
  <img src="docs/images/logo.svg" width="96" height="96" alt="Logo de Showrunner for Immich">
</p>

<h1 align="center">Showrunner for Immich</h1>

<p align="center">
  Vos albums Immich comme séries dans Jellyfin et Kodi — chaque vidéo un épisode, aucun fichier copié.
</p>

<p align="center">
  <a href="https://github.com/Ivamic/immich-showrunner/releases"><img src="https://img.shields.io/github/v/release/Ivamic/immich-showrunner?include_prereleases&sort=semver" alt="Version"></a>
  <a href="https://github.com/Ivamic/immich-showrunner/actions/workflows/ci.yml"><img src="https://github.com/Ivamic/immich-showrunner/actions/workflows/ci.yml/badge.svg?branch=main" alt="CI"></a>
  <a href="LICENSE"><img src="https://img.shields.io/github/license/Ivamic/immich-showrunner" alt="Licence : AGPL-3.0"></a>
  <img src="https://img.shields.io/badge/self--hosted-Docker%20Compose-2496ED?logo=docker&logoColor=white" alt="Auto-hébergé avec Docker Compose">
</p>

<p align="center">
  <a href="README.md">English</a> · <a href="README.de.md">Deutsch</a> · <b>Français</b> · <a href="README.it.md">Italiano</a> · <a href="README.ru.md">Русский</a>
</p>

> **État : développement précoce.** Les albums partagés deviennent des séries dans Jellyfin et Kodi
> avec affiches, images et personnes, suivent les changements dans Immich et se corrigent sur une page
> web. Attendez-vous à des bogues et à des changements entre les versions.

Fonctionne avec Immich 4 et 3 (Immich 3 reste pris en charge, mais n'a été testé activement que
jusqu'à la 0.7.1), Jellyfin 12 et Kodi 21 ; Jellyfin peut tourner dans Docker ou être installé comme
paquet, Kodi lit son dossier par SMB.

Une application compagnon auto-hébergée pour [Immich](https://immich.app). Elle fait apparaître les
vidéos de vos albums Immich dans [Jellyfin](https://jellyfin.org) et [Kodi](https://kodi.tv) comme
des éléments ordinaires de la médiathèque : un album devient une série, chaque vidéo un épisode,
dans l’ordre du tournage. Les fichiers vidéo restent là où ils sont ; chaque serveur multimédia
reçoit un dossier de liens avec les métadonnées à côté.

Cas typique : des archives vidéo familiales conservées dans Immich, regardées à la télévision via
Jellyfin ou Kodi.

## Captures d’écran

<table>
  <tr>
    <td colspan="2" width="100%"><a href="docs/images/screenshots/artwork-styles.webp"><img src="docs/images/screenshots/artwork-styles.webp" alt="Un album dans chacun des neuf styles des illustrations dessinées"></a><br><sub>Un album dans chacun des neuf styles des illustrations dessinées</sub></td>
  </tr>
  <tr>
    <td width="50%"><a href="docs/images/screenshots/jellyfin-artwork-shows.webp"><img src="docs/images/screenshots/jellyfin-artwork-shows.webp" alt="Jellyfin : les séries avec leurs affiches dessinées"></a><br><sub>Jellyfin : les séries avec leurs affiches dessinées</sub></td>
    <td width="50%"><a href="docs/images/screenshots/jellyfin-artwork-show.webp"><img src="docs/images/screenshots/jellyfin-artwork-show.webp" alt="Jellyfin : une série avec son affiche, son fond et son logo dessinés"></a><br><sub>Jellyfin : une série avec son affiche, son fond et son logo dessinés</sub></td>
  </tr>
  <tr>
    <td width="50%"><a href="docs/images/screenshots/app-artwork.webp"><img src="docs/images/screenshots/app-artwork.webp" alt="La page : les illustrations d’un album, chacune avec d’autres images et une épingle"></a><br><sub>La page : les illustrations d’un album, chacune avec d’autres images et une épingle</sub></td>
    <td width="50%"><a href="docs/images/screenshots/app-artwork-look.webp"><img src="docs/images/screenshots/app-artwork-look.webp" alt="La page : un autre style, côte à côte avant de l’appliquer"></a><br><sub>La page : un autre style, côte à côte avant de l’appliquer</sub></td>
  </tr>
</table>

<table>
  <tr>
    <td width="50%"><a href="docs/images/screenshots/jellyfin-shows.webp"><img src="docs/images/screenshots/jellyfin-shows.webp" alt="Jellyfin : les albums comme séries"></a><br><sub>Jellyfin : les albums comme séries</sub></td>
    <td width="50%"><a href="docs/images/screenshots/jellyfin-season.webp"><img src="docs/images/screenshots/jellyfin-season.webp" alt="Jellyfin : une saison, titres tirés des descriptions dans Immich"></a><br><sub>Jellyfin : une saison, titres tirés des descriptions dans Immich</sub></td>
  </tr>
  <tr>
    <td width="50%"><a href="docs/images/screenshots/kodi-shows.webp"><img src="docs/images/screenshots/kodi-shows.webp" alt="Kodi : les mêmes séries, depuis un dossier à lui"></a><br><sub>Kodi : les mêmes séries, depuis un dossier à lui</sub></td>
    <td width="50%"><a href="docs/images/screenshots/kodi-episode.webp"><img src="docs/images/screenshots/kodi-episode.webp" alt="Kodi : les personnes avec leur visage venu d’Immich"></a><br><sub>Kodi : les personnes avec leur visage venu d’Immich</sub></td>
  </tr>
  <tr>
    <td width="50%"><a href="docs/images/screenshots/app-album.webp"><img src="docs/images/screenshots/app-album.webp" alt="La page : un album, ses saisons et ses épisodes"></a><br><sub>La page : un album, ses saisons et ses épisodes</sub></td>
    <td width="50%"><a href="docs/images/screenshots/app-people.webp"><img src="docs/images/screenshots/app-people.webp" alt="La page : les personnes et leurs noms"></a><br><sub>La page : les personnes et leurs noms</sub></td>
  </tr>
</table>

<sub>Les vidéos des captures sont faites à partir d’images de Wikimedia Commons du domaine public ou sous CC0.</sub>

## Idée

- **Vous choisissez dans Immich, pas dans une application de plus.** Créez un utilisateur Immich
  pour le serveur multimédia et partagez un album avec lui : ses vidéos apparaissent dans le
  serveur multimédia. Arrêtez de le partager, et elles disparaissent.
- **Album = série, vidéo = épisode.** Les saisons sont les années de tournage, ou une seule saison
  par album. Le titre d’un épisode est la première ligne de la description de la vidéo dans
  Immich, ou l’heure du tournage ; les images des épisodes sont celles d’Immich.
- **Des illustrations à elles.** L’affiche, l’image en paysage, le fond et le logo d’une série et
  une affiche pour chaque saison sont dessinés à partir d’images des vidéos de l’album, en gardant
  les visages en vue, dans l’un de neuf styles. Sans génération d’images par IA : tout tourne sur
  le processeur de votre serveur. Sur la page, essayez un autre style ou d’autres images, pour
  toutes les illustrations ou une seule, et épinglez celles qui vous plaisent.
- **Des diaporamas des photos** (activés par défaut, désactivables sur la page web) : une vidéo par année à partir des
  photos d’un album, parmi les épisodes spéciaux de sa série, sur une musique libre fournie ou la
  vôtre ; les photos changent en rythme et la caméra s’approche lentement des visages. Captures
  d’écran, documents et quasi-doublons sont écartés. Tout tourne sur le processeur de votre serveur ;
  vos photos ne le quittent pas.
- **Les personnes d’Immich**, sous des noms à elles pour le serveur multimédia (« Maman » peut
  rester « Maman » chez vous), marquées d’un court préfixe pour ne jamais se mêler aux acteurs de
  votre filmothèque.
- **Fonctionne tout seul**, avec une page web pour les cas où il a mal deviné : renommer une série
  ou un épisode, changer l’ordre, masquer une vidéo, nommer et décrire des personnes. En anglais,
  allemand, français, italien et russe.
- **Jellyfin, Kodi ou les deux.** Un dossier pour chacun, à partir des mêmes albums et des mêmes
  corrections, et chacun est prévenu de chaque changement. Kodi n’a besoin d’aucune extension et
  ne cherche rien sur internet ; Kodi avec l’extension Jellyfin voit les séries par Jellyfin.

## Principes

- **Pas de copies.** Aucun fichier vidéo n’est dupliqué.
- **La bibliothèque Immich est en lecture seule.** L’application ne modifie, ne déplace ni ne
  supprime jamais les fichiers d’Immich. Elle n’écrit que dans ses propres dossiers et n’y supprime
  que ce qu’elle a créé.
- **Rien n’est écrit dans Immich de lui-même.** La synchronisation en arrière-plan utilise une clé
  d’API en lecture seule, et vos corrections sont conservées dans la base de données de
  l’application. Les exceptions sont ce que vous faites vous-même sur la page pour l’utilisateur
  du serveur multimédia : nommer une personne partagée avec lui (pour cet utilisateur seulement)
  et accepter une invitation dans un groupe.
- **Reconstructible.** Les dossiers des serveurs multimédias peuvent être supprimés et reconstruits.
- **Ne demande à GitHub que la dernière version.** Deux fois par jour, le serveur demande à GitHub
  le numéro de la dernière version, pour signaler sur la page qu'une version plus récente est sortie.
  GitHub voit l'adresse IP du serveur ; aucune photo, aucun nom ni aucune adresse n'est envoyé.
  Désactivable sur la page « État ».

## Diaporamas

Les photos de chaque album deviennent des vidéos en musique, faites sur le processeur de votre
serveur : une par année, « Photos 2024 », parmi les épisodes spéciaux (saison 0) de sa série,
après les épisodes de cette année. Ils sont activés par défaut ; on les désactive sur la page
Diaporamas, ou pour un album sur sa page.

1. **Les photos sont regardées** une fois, en arrière-plan des synchronisations : ce que chacune
   montre, par un modèle d'image (CLIP) sur le processeur, les visages venus d'Immich, les
   quasi-doublons.
2. **Un découpage** : les photos dans l'ordre de la prise de vue, découpées en scènes par les pauses
   et les déplacements. Les quasi-doublons deviennent leur meilleure photo ; captures d'écran,
   documents et tickets sont écartés, jamais une photo avec un visage. Une année dure au plus vingt
   minutes, en parties de trois à cinq ; quand vingt minutes ne suffisent pas pour toutes ses
   photos, chaque jour en donne une part.
3. **La musique** suit ce que montrent les photos (calme, lumineuse, entraînante, cinématographique),
   tirée d'un ensemble libre de 35 morceaux ou des vôtres. Ses temps et ses mesures sont trouvés par
   un modèle musical sur le processeur : les photos changent sur le premier temps de la mesure,
   chaque photo d'une scène pendant le même nombre de mesures, une nouvelle scène là où la musique
   commence une nouvelle partie, et la vidéo s'achève sur une phrase.
4. **L'image** : la caméra s'approche lentement des visages, une photo en hauteur est montrée en
   entier sur une copie floue d'elle-même, un panorama est parcouru ; fondus enchaînés dans une
   scène, fondus au noir entre les scènes.
5. **Le titre et le générique** dans le style de l'album : son nom ; dessous, plus petit, la date
   (« mars–juillet 2024 » pour une partie d'année) ; et où les photos ont été prises, jusqu'à trois
   villes. Le texte des diaporamas peut être dans chacune des cinq langues de la page.

Sur la page d'un album : ses diaporamas, à regarder ou à télécharger, l'humeur de sa musique, et
pourquoi une photo a été écartée. La première fois, une grande bibliothèque demande des heures ;
les diaporamas apparaissent un par un, les années les plus récentes d'abord.
`showrunner preview-titles` ne dessine que leurs titres, en quelques minutes, pour les passer en
revue. [En savoir plus sur les diaporamas](docs/install.md#9-slideshows) (en anglais).

## Installation

Showrunner tourne avec Docker Compose sur la machine qui contient la bibliothèque Immich ; Jellyfin
peut tourner dans Docker ou être installé comme paquet, et Kodi lit son dossier par SMB. L’image
est prête, pour `amd64` et `arm64` :

```sh
mkdir immich-showrunner && cd immich-showrunner
curl -L -o compose.yaml https://github.com/Ivamic/immich-showrunner/releases/latest/download/compose.yaml
curl -L -o example.env https://github.com/Ivamic/immich-showrunner/releases/latest/download/example.env
cp example.env .env      # adresses et clés d'Immich, de Jellyfin et de Kodi, dossiers
docker compose run --rm app check
docker compose run --rm app sync --dry-run
docker compose up -d
```

Mise à jour : `docker compose pull && docker compose up -d`. [Installation pas à
pas](docs/install.md) (en anglais) : l’utilisateur et la clé d’API dans Immich, la correspondance
des chemins, les médiathèques dans Jellyfin et Kodi, la page web, les personnes.

## Architecture

- Python (FastAPI), PostgreSQL ; un conteneur pour l’application et un pour sa base de données.
- La page web est une application SvelteKit intégrée à l’image et servie par l’application.
- Le conteneur de l’application ne monte que ses dossiers de sortie. Il lit Immich par l’API avec
  une clé en lecture seule et ne voit jamais les fichiers de la bibliothèque.
- Une synchronisation établit d’abord un plan à partir de ce que dit Immich et du registre des
  fichiers créés par l’application, puis l’exécute ; `sync --dry-run` s’arrête après le plan.

## Soutenir le projet

Showrunner est gratuit et développé sur le temps libre. S’il vous est utile, vous pouvez soutenir
son développement par un don en cryptomonnaie. Une étoile sur le dépôt, les rapports de bogues et
le partage du projet aident aussi.

| Monnaie | Réseau | Adresse |
|---|---|---|
| USDT | TRON (TRC-20) | `TAqGEvmDTw2ro4BKQmcPPtqK5xEMfNaiSX` |
| ETH, USDT et autres jetons | Ethereum et réseaux EVM (Base, Polygon, Arbitrum…) | `0x783C192d69fE5E9DAfa1dC2c41FeE272122AE031` |
| SOL | Solana | `38gidbL2ocv5c6CK7zP7c3QWVHisYyqhnrMV3tuaYpgp` |
| BTC | Bitcoin | `bc1qsdys5hvx7vlxp25mz77hfgz2l35x8klc8z2npx` |

Vérifiez le réseau avant d’envoyer : des fonds envoyés par un autre réseau peuvent être perdus.

## Licence

Copyright (C) 2026 Ivamic.

[GNU Affero General Public License v3.0 ou ultérieure](LICENSE) (`AGPL-3.0-or-later`).

**Nom et logo.** Le nom « Showrunner for Immich » et son logo (`docs/images/logo.svg`,
`frontend/src/lib/assets/favicon.svg` et la marque dessinée dans `frontend/src/lib/ui/Brand.svelte`)
ne sont pas sous licence AGPL ; tous les droits sont réservés à l’auteur. Vous pouvez les utiliser
pour faire référence à ce projet. Les forks et versions modifiées doivent utiliser un autre nom et
un autre logo.

## Assistance de l’IA

Ce projet est développé avec l’aide d’outils d’IA (Claude d’Anthropic). Tout le code est relu et
maintenu par un auteur humain.

## Avertissement

Ceci est un projet communautaire indépendant. Il n’est ni affilié ni approuvé par le projet Immich,
FUTO, le projet Jellyfin ou la Kodi Foundation.
