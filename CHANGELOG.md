# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project uses
[Semantic Versioning](https://semver.org/). While the version is 0.x, anything may change
between releases.

## [0.7.1] - 2026-12-19

### Added

- **Immich 4 is supported**, checked against Immich 4.0.0 and 3.4.1. Immich 3 stays supported,
  but from now on the app is tested actively on Immich 4 only: 0.7.1 is the last version tested
  actively on Immich 3. Update the app first, then Immich: 0.7.0 and earlier let nobody sign in
  to the page with Immich 4. Nothing else changes when Immich moves to 4: the same keys and
  permissions, the same folder of the library (`/data`); the new machine learning models of
  Immich 4 and its new database (PostgreSQL 19) do not concern the app.

### Changed

- Ready for what Immich 5 is to drop: people are renamed with PATCH (Immich takes it since 3.0,
  and from 5 on only it), names and descriptions that come as null are read as empty, and the
  videos and photos of an album are read by cursor whenever Immich gives one.

### Fixed

- A photo whose horizon GeoCalib could say nothing about (an even picture) stopped every sync
  with "invalid input syntax for type json": its uncertainty was infinite, which PostgreSQL does
  not take. It is now kept as the largest uncertainty, and the photo is turned only when its
  straight lines say so, as before. Any other value that is not a number is written as empty,
  with a warning in the log, instead of stopping the sync.

### Security

- No new dependency. Known vulnerabilities, checked for 0.7.1: none in the Python packages and none
  in what the web page ships. Two moderate ones in minimatch under eslint, in the tools that check
  the code of the page, remain as in 0.7.0, and do not reach the image.

## [0.7.0] - 2026-12-18

### Added

- **The page tells when a newer version is out**: a note in the header with a link to the release
  notes, which can be hidden until the next version, and an Updates section on the status page
  with the version installed, the last check and Check now. Twice a day the server asks GitHub for
  the number of the latest release; GitHub sees the IP address of the server, and nothing else is
  sent. On by default; it can be turned off there, for the whole installation.
- **Slideshows level the horizon of tilted photos**: a photo taken slightly tilted (0.7 to 10
  degrees) is turned level and a little enlarged, and the camera moves over the levelled picture.
  How a photo is turned is measured once, with GeoCalib (ECCV 2024; its network runs in OpenCV)
  and the straight lines of the photo, and a photo is turned only when they agree, or GeoCalib is
  sure and the lines do not say otherwise; never when a face that matters would be cut, or a
  panorama. The model (116 MB, CC BY 4.0) is downloaded on first use; photos looked at before are
  measured again on the next full syncs. On by default; each album can switch it off on its page
  (Level the horizon automatically).
- **Photos are looked at with SigLIP 2** (Google, Apache-2.0; it runs in OpenCV), for what each
  photo shows and how much it is worth showing among the photos of its album: a happy moment
  above an empty wall or a document. The model (372 MB) is downloaded on first use; photos looked
  at before get it on the next full syncs.
- **The files of one shot show once in a slideshow**: RAW and JPEG, edits, crops and stitched
  panoramas of one photo (the same number of file, taken at the same time) are one photo, shown
  by the panorama when there is one, else by the best of them.
- **Two new choices for the slideshows of an album**, on its page: the order of the photos,
  by date or by meaning (alike photos together, for an album with no story in time: nature,
  the best shots of the years; no more than three close shots in a row); and Leave out weak
  photos, on by default. Switched off, for an album chosen by hand, every photo but near
  copies and junk is shown, on longer music or in more slideshows.
- **The status page tells what the sync is doing**: while it runs, what it does now and how far it
  is (reading the albums of Immich, looking at photos, at the music, choosing the photos of
  slideshows, drawing one, telling Jellyfin or Kodi); after it, how many photos and pieces of music
  are still to be looked at, how many slideshows wait for them, and when the hours for drawing begin
  if the slideshows wait for those. The page of an album tells what each slideshow waits for and how
  much of it is left, and whether the one drawn before is shown meanwhile.

### Changed

- **An edit saved with another date is still one photo**: files of one number found at
  another time (an edit saved weeks later, a copy with another time zone) are one shot when very
  alike, shown by the best of them at the time the photo was taken. Phone names that are a date
  (IMG_20190708_173320) are not taken for the number of a shot.
- **Near copies are told by SigLIP 2** once photos have its vector: photos taken one after
  another are one when very alike, or fairly alike and taken within five seconds; without the
  vector, as before.
- **Slideshows choose photos by what they are worth and where they were taken**, once photos have
  their SigLIP 2 vector: within a day, photos are chosen one by one by how much SigLIP 2 finds them
  worth showing and how good they are as pictures, each less for every photo of its place (a
  beach, a street, a church) already chosen and for its likeness to those chosen. A day by the sea
  gives one or two photos of the beach, the rest from other places; a party keeps its order of
  time. Without the vector, photos are chosen as before.
- **One slideshow, one piece of music**: a year gets a slideshow for each 150 photos left after
  near copies and junk, each a stretch of its time, and each slideshow is one piece with as many
  photos as it holds: the changes on the bars are laid over the whole piece first (a photo keeps
  the whole number of bars nearest four seconds), and the slideshow gets a photo for each, so that
  the credits end with the piece however long its bars are. A new scene no longer waits for a new
  part of the music: the changes still count their bars from where a part begins. A slideshow
  never runs past its piece. A stretch with fewer photos takes a shorter piece of
  its mood, or ends the piece early at a phrase. There is no more crossing over from one piece to
  the next, and no more twenty minutes a season: a long year has more slideshows, a photo not
  chosen for the music is not shown. Every slideshow is made again.
- **Photos change where the music asks for it**: a piece of the set may come with a cut map, the
  places a person marked for its changes, often in the pause between two phrases rather than on the
  first beat of a bar (ten pieces of the set; the others change on the bars); a slideshow on such a
  piece holds a photo for each place and ends with the piece. Each beat of a piece is now also
  measured for how much a phrase ends there (the melody falling quiet and coming in again), for the
  changes between phrases: the pieces are looked at again once, after the update (about ten minutes
  for the set).
- **Calmer joins between photos**: within a scene a photo may move a place or two so that
  standing and lying photos change shape less often, and a picture far apart in its light is not
  followed by one like the picture before it. Dissolves stay longer between photos alike, and are
  short between photos of another shape or far apart in their light. A panorama is travelled
  along a part of it, around what draws the eye, slowly and from left to right, instead of from
  one end to the other. Every slideshow is made again.
- **A calm pace for landscapes**: an album whose photos mostly show no one (nature, views)
  is shown at about six seconds a photo instead of four, on whole bars of its music.
- **A slideshow is drawn once its photos are ready**: a year waits until every photo of it is
  looked at, with all the models there, so that it is not drawn again as the rest come in; the
  years nearest that are looked at first, and the one drawn before stays meanwhile. Slideshows
  not there yet are drawn first, then those of albums changed in Immich or on the page, then
  those drawn again only for new rules. Music is looked at within the time of each sync, as
  photos are, and no slideshow is drawn until all of it is. The slideshows drawn before stay
  until their album is drawn anew, even those the new rules no longer have (a year once in four
  parts, now in one).
- **Each slideshow shows as soon as it is drawn**: it is written to the output folders (or linked
  from the folder of slideshows), with its NFO, and Jellyfin or Kodi is told about its show right
  away. Before, the slideshows drawn in a pass all waited for the last of them, and the media
  server heard of them only when the pass ended.

### Fixed

- **Work left by a sync goes on every few minutes**: photos still to look at, pictures still to draw
  and slideshows still to draw are taken up again by the quick syncs, every five minutes by default,
  and no longer only by the full sync once an hour. An album that had not changed in Immich since
  its files were written waited for it, so the first syncs after an update crawled.

### Security

- No new dependency. Known vulnerabilities, checked for 0.7.0: none in the Python packages and none
  in what the web page ships. Two moderate ones in minimatch under eslint, in the tools that check
  the code of the page, remain as in 0.6.0, and do not reach the image.

## [0.6.0] - 2026-12-06

### Changed

- **Slideshows change photos on the bars of the music**: on the first beat of a bar, every photo of
  a scene for the same number of bars (2.5 to 6 seconds), counted from where a part of the music
  begins; a new scene comes where the music begins a new part when that is a bar away. A dissolve
  begins on that first beat, where the eye sees the change, and lasts whole beats; a fade between
  scenes is black on it. Before, each change went to the nearest beat on its own, so the steps
  wandered, and a dissolve was centred on the beat, so the change was seen early.
- **Music without a steady beat** (a slow, free piece, or a free opening) is followed by the beats
  the model is surest of, place by place, rather than by bars the music does not keep; where they
  are far apart, the photos between them share the time evenly, with long soft dissolves.
- **Beats and bars are found by Beat This!**, a music model (MIT, 191 MB, downloaded on first use
  like the image model), decoded into steady bars of 3 or 4 beats by a dynamic Bayesian network
  after madmom, from 30 to 215 beats a minute. Slow pieces are no longer read at twice their tempo,
  and pieces played freely (Chopin) keep their bars. Without the model the beats are found the
  simpler way, as before, and the piece is looked at again when the model is there.
- OpenCV 5.1: the image model runs two to three times faster; what it found before is kept.
- Every piece of music is looked at again once (about ten seconds a piece), and every slideshow
  is drawn again once; the ones drawn before stay in the library meanwhile.

### Fixed

- What was kept about a piece of music no longer in the set or among your own is forgotten.

### Security

- No new Python dependency (OpenCV 5.1 replaces 4.x). Known vulnerabilities, checked for 0.6.0:
  none in the Python packages and none in what the web page ships. In the tools that check the
  code of the page, cross-spawn under eslint is updated past three advisories (Windows only); two
  moderate ones in minimatch under eslint remain, as in 0.5.0, and do not reach the image.

## [0.5.0] - 2026-11-29

### Added

- **Hours for drawing slideshows**, on the Slideshows page: a week by 24 hours, painted by dragging
  across it, by the clock of the server (`TZ` in `.env`). Outside the painted hours no slideshow is
  begun, and one being drawn is finished; syncs go on at any hour. Without a schedule, at any hour,
  as before.
- **Pictures for an album of photos only**: its poster, wide picture, backdrop and logo are drawn
  from its photos in the style of the album (screenshots and documents left out, as in
  slideshows), and "Other style" and "Other frames" work for it. The photos are the ones looked at
  for slideshows, so slideshows must be on.

### Changed

- **Kodi that does not answer is not an error**: a TV box is often off. The Status page says so
  quietly next to the shows waiting for Kodi, the log says it once when Kodi goes away and once
  when it is back, and the changes reach Kodi when it is on. A wrong user name or password stays
  an error.

### Fixed

- **A poster from a cover photo edited in Immich** (turned or cropped) is taken again, as edited;
  before, it stayed as it was, and pictures from Immich came unedited.

### Security

- No new dependency. Known vulnerabilities, checked for 0.5.0: none in the Python packages and none
  in what the web page ships; one moderate in the tools that check the code of the page (minimatch
  under eslint), which does not reach the image.

## [0.4.1] - 2026-11-23

### Added

- **Places on the title of a slideshow**: under the date, smaller still, where its photos were
  taken — up to three cities with the most photos, or the countries of a long journey, as Immich
  names them from the coordinates. On by default; switched off on the Slideshows page, or for an
  album on its page.
- **`showrunner preview-titles`**: the titles of all slideshows as pictures, in minutes, to look
  over the names, dates and places in the style of each album; writes nothing else.
- **The language of the text in slideshows** (English, Deutsch, Français, Italiano, Русский), on the
  Slideshows page: the months on the title of a part and the word before the music in the credits.

### Changed

- **Slideshows are on by default**: a new installation, or one where they were never switched on or
  off on the page, makes them; a choice saved on the page stays. The first time, a large library
  takes hours: they appear one by one, the newest years first.
- **A title breaks better**: a dash between words stays at the end of a line with its spaces
  ("Rome - Tivoli", not "Rome -Tivoli"), and a word such as a date ("2017-03-27_30") is broken
  only when it does not fit the line whole; in the titles of slideshows, and in posters from the
  next time they are drawn.
- **The date on a line of its own** under the name of the album on the title of a slideshow, smaller,
  so that it is not mistaken for a date in the name; a part names its months ("March–July 2024")
  instead of numbers ("2024 · 03-07"), which read like a date. A long name gets smaller rather than
  reach the photos beside it. Every slideshow is drawn again once.

## [0.4.0] - 2026-11-21

### Added

- **Slideshows of the photos** (off until switched on on the new Slideshows page): the photos of an
  album become videos with music, one for each year ("Photos 2024"; for an album of one season,
  all its years together, "Photos 2019–2024"), among the specials (Season 0) of its show, placed
  after the episodes of their year in Jellyfin and Kodi. A year is watched at one sitting: at most
  twenty minutes, in parts of 3 to 5 minutes cut between days where they can be, else at the
  longest pauses and moves of a busy day. An album of photos only becomes a show of slideshows only.
- **A cut list made with care**: the photos in the order they were taken, cut into scenes by pauses
  and moves; near copies become their best photo; all the photos left are shown while twenty
  minutes hold them, else each day gives a share by the square root of its photos (a day of a few
  gives them all), spread over its whole time; screenshots, documents and receipts are left out
  by a CLIP image model (OpenCLIP ViT-B/32, MIT, downloaded on first use, run by OpenCV on the CPU).
  The camera moves slowly towards the faces (or what draws the eye), a standing photo is shown
  whole over a blurred copy of itself, a panorama is travelled along; dissolves within a scene,
  fades through black between scenes; the title and the credits in the style of the album.
- **Music**: a set of 35 free pieces (Kevin MacLeod, CC BY 4.0; Chopin recorded for Musopen, CC0;
  Jason Shaw, CC BY 3.0 US), downloaded on first use from a release of this project, and your own
  pieces, added on the page with an optional title, author, licence, link and mood. Every piece is
  looked at once (loudness by EBU R128, tempo, beats, bars, parts, key); the photos change on the
  beats, a scene on the first beat of a bar, and a slideshow ends at the end of a phrase. The mood of
  the music follows what the photos show (calm, bright, upbeat, and cinematic for landscapes and
  views from above; wistful and solemn by choice); one piece plays at a time on the page. The music
  is named in the description of every slideshow and in its end credits
  (`SHOWRUNNER_SLIDESHOW_CREDITS`, or on the page).
- **On the page of an album**: slideshows off for this album, the mood of its music, "Other music",
  and its slideshows with their state, to watch on the page or download under the name of the show.
  Why photos were left out (near copies, beyond the twenty minutes of the season, screenshots and
  documents, poor quality), in all and day by day. The cards of the albums count their slideshows.
- **How a slideshow was chosen**, on a page of its own: every photo of its time, day by day and
  scene by scene: those shown, each group of near copies on a line of its own beside the photo it
  gave way to, those that did not fit in the twenty minutes of the season, and apart the
  screenshots and documents; for a photo, its quality out of 100, its faces, how alike it is and
  how much it looks like a document.
- **Edits in Immich count**: a photo turned or cropped in Immich is looked at again and its
  slideshow drawn again, from the edited picture; the pictures on the pages are the edited ones.
- **The slideshow being drawn** is shown on the page: which one, how far, and how many wait.
- **A trash for slideshows**: a slideshow drawn again or removed is kept for
  `SHOWRUNNER_SLIDESHOW_TRASH_DAYS` (90) days in `.trash` in the folder of slideshows (in the data
  volume without one), listed on the page of its album to download, then deleted.
- **A folder for the slideshows** (`SHOWRUNNER_SLIDESHOW_LOCATION`, optional): the output folders then
  get links to them, one file for Jellyfin and Kodi alike; without it each output folder gets a copy.
- **Drawn in the background**: photos are looked at within `SHOWRUNNER_SLIDESHOW_BUDGET_SECONDS`
  (240) per sync and slideshows drawn within `SHOWRUNNER_SLIDESHOW_RENDER_BUDGET_SECONDS` (600), the
  newest years first, on `SHOWRUNNER_SLIDESHOW_THREADS` (2) threads, in a process of their own. A
  slideshow keeps its file name and is drawn again only when its photos, music or style change; the
  one drawn before stays in the library meanwhile, with its watched mark.
- **The albums page** shows the picture the app drew for each show, or its cover in Immich.

### Changed

- **A volume for the app's own data** (`/data`, `app-data` in `compose.yaml`): the downloaded model and
  music, your music, and the work of drawing.
- **The database changes** (migrations 0013–0015): what was learned about the photos, the choices for
  the slideshows and the music switched off.

### Fixed

- **On a phone** the header wraps and the pages stay reachable; no page is wider than the screen.
- **Cards of the albums line up**: a tall cover no longer stretches its card.

### Security

- No new dependency: slideshows are drawn with OpenCV, NumPy, Pillow and PyAV, already in the image.
- Known vulnerabilities, checked for 0.4.0: none in the Python packages and none in what the web
  page ships; one moderate in the tools that check the code of the page (minimatch under eslint),
  which does not reach the image.
- The dependencies that ship were checked for known vulnerabilities before the release: none found
  (a moderate one in `minimatch` is only in the tools that build the page, not in the image).

## [0.3.0] - 2026-11-18

### Added

- **Drawn pictures for every show** (on by default; `SHOWRUNNER_ARTWORK=false` turns them off): the
  poster, landscape picture, backdrop and logo of a show and a poster for every season, drawn from
  frames of the album's videos. No AI image generation: everything runs on the CPU.
- **Frames chosen with care**: a few frames are read from every video over HTTP, without fetching
  the whole file, scored for sharpness, exposure, contrast and color, and searched for faces
  (YuNet). The best frames, unlike each other and from different videos, come first; they are
  cropped to keep the faces whole and clear of the title and of slanted, round or diamond edges.
- **Nine styles**: Mosaic, Polaroid, Film, Playbill, Watercolor, Pinboard, Diamonds, Diagonals and
  Editorial. A style is chosen for each album at random and kept. A style is a folder with a
  declarative `style.yaml`, its fonts and pictures.
- **Drawn once**: new videos are looked at in the background of the syncs, at most
  `SHOWRUNNER_ARTWORK_BUDGET_SECONDS` (240) per sync, so a large library gets its pictures over a
  few syncs; until a show has frames it keeps the cover of its album. A picture is drawn again only
  when what it is made of changes. Looking at videos and drawing run in a process of their own, so
  the page stays free meanwhile.
- **Pictures on the page of an album**: the pictures the media servers have now; "Another style",
  a style chosen by name, "Other frames" for all the pictures or for one, and "Album cover as the
  poster", each shown side by side with the pictures of now before it is applied. A picture can be
  pinned (or all of them), and then stays as it is whatever happens to the album. The page shows
  when pictures are being drawn and how many videos are still to look at.
- **A Styles page**: switch styles on or off; albums in a style switched off get another one.
- **Kodi** gets the posters of the seasons through the NFO of the show, and forgets the pictures it
  cached for a changed show, so a new picture shows at once.
- **`asset.download`** for the Immich API key is recommended: the frames are then read from the
  original videos. Without it they come from the videos Immich converted for playing; `check` tells
  which.

### Changed

- **In the Jellyfin folder the drawn poster is `folder.jpg`**; the cover of the album, when it is
  used, stays `poster.jpg`. Jellyfin keeps the size of a picture by its path, and would show a 2:3
  poster written over a 16:9 cover cut to 16:9.
- **The image is larger** (about 600 MB instead of 230 MB): it holds the libraries that read videos
  and find faces.
- **The database changes** (migrations 0009–0012): it keeps what was learned about the frames, the
  style and the choices of each album. Going back to 0.2 needs a copy made before the update.

### Fixed

- **An album with a date in its name** (`2026-06_07 - Trip`) became one episode with every video as
  a version of it: Jellyfin reads a date with separators anywhere in the path of an episode, the
  folder of the show too. Folders of shows now write dates without separators, as file names
  already did; an existing folder with such a date is renamed once (the database migration does
  it, the next sync moves the files), and Jellyfin and Kodi are made to find the show in its new
  folder. Watched marks of such a show start anew in Kodi, and in Jellyfin if it keeps them by path.
- **Moving folders is not a mass removal**: links that move to a new folder for the same videos are
  no longer counted as removed. A real loss of most links still holds the sync.

### Security

- The dependencies that ship were checked for known vulnerabilities before the release: none found.

## [0.2.1] - 2026-11-15

### Fixed

- **Episodes on the Albums page** were counted twice when both Jellyfin and Kodi have a folder: the
  page counted the links of both. The videos are counted now. The sync itself was not affected.

### Added

- Screenshots of Jellyfin, Kodi and the web page in the READMEs.

### Security

- Dependencies that ship checked again: no known vulnerabilities.

## [0.2.0] - 2026-11-15

### Added

- **Kodi.** A folder of its own for Kodi 21 with "Local information only", next to the Jellyfin
  one or instead of it (`SHOWRUNNER_KODI_OUTPUT_LOCATION`), shared over SMB. Files are named by the
  time of filming (`2024-07-15 143211 [1898906754].mp4`), the season and the number are in the NFO,
  so watched marks stay when a video is filmed between two others. The faces of people come from
  Immich. With `SHOWRUNNER_KODI_URL` the app tells Kodi about every change over JSON-RPC, and keeps
  the changes while Kodi is off (`kodi_pending`). `check` reaches Kodi and its folder.

### Changed

- **Jellyfin is optional**: the app needs a folder for Jellyfin, for Kodi, or both. Immich is read
  once per pass for all of them.
- **The Jellyfin folder** is set with `SHOWRUNNER_JELLYFIN_OUTPUT_LOCATION` (and
  `SHOWRUNNER_JELLYFIN_OUTPUT_DIR` outside compose.yaml). The old names `SHOWRUNNER_OUTPUT_LOCATION`
  and `SHOWRUNNER_OUTPUT_DIR` still work when the new ones are not set.
- `/api/health` and the Status page show the targets and the queue of each media server.
- **The web page speaks of the media server**, not of Jellyfin: the same words fit Jellyfin, Kodi or
  both. The description of a person says that only Jellyfin shows it.
- **A quieter log**: requests that only read and succeed (the files of the page, the status it asks
  for every few seconds) are no longer logged; changes and errors are.
- The app waits at most 5 seconds for Kodi to answer, so that a TV box that is off does not hold up
  the sync.

### Fixed

- **A disk that is not mounted.** An output folder that has lost its hidden `.showrunner` file
  while the app has files there is left alone, with "is the disk mounted?" on the Status page:
  before, the app wrote into the empty mount point, on another disk.

### Security

- Dependencies that ship checked again: no known vulnerabilities. The build tools of the web page
  still have the two findings of 0.1.0, which do not reach the image.

## [0.1.1] - 2026-11-14

### Changed

- **Pictures when Immich makes WebP previews.** Such previews are now turned into JPEG, so
  posters and pictures of episodes are there without changing the preview format of Immich.
  JPEG previews are written as before, byte for byte.
- **Default marks** are now `§ ` before the title of a show and `• ` before the name of a person
  (were `◈ ` for both): the default skin of Kodi has no `◈` and showed a box. A mark you set in
  `.env` stays as it is.

### Security

- Dependencies that ship checked again, with Pillow added: no known vulnerabilities. The build
  tools of the web page still have the two findings of 0.1.0, which do not reach the image.

## [0.1.0] - 2026-11-14

The first release.

### Added

- **Albums as shows.** Every album shared with the Immich user of the app becomes a show in the
  output folder: a link per video and NFO files with the titles, for a Jellyfin library of the type
  "Shows". Seasons are the years of filming, episodes are numbered in the order of filming.
- **Titles.** The first line of a video's description is its title, the rest is the plot; without
  a description the title is the time of filming. With an own title given on the page, the whole
  description is the plot.
- **Sync on a schedule**, a quick pass that leaves unchanged albums alone and a full pass every
  hour. Jellyfin is told about every change through its API; when Jellyfin is down, the app
  keeps trying on every pass until it answers (`jellyfin_pending` in `/api/health`).
- **Pictures from Immich.** The cover of the album becomes the poster of the show, and the preview
  of every video the picture of its episode: the same pictures as in Immich. A picture is
  downloaded only when it is new or changed in Immich, and one you replaced by hand stays.
- **People.** The people on a video are the cast of its episode, under the names the Immich
  user of the app gave them, marked with the prefix. Jellyfin looks every new person up on
  TMDB; the app removes what it found there for a namesake, sets the face from Immich and
  locks the person. People of your other libraries are never touched.
- **Web page**, signed in to as the Immich user of the app: albums as they will be shows, with
  their own titles, seasons, and episodes renamed, described, moved or hidden; people with names
  and descriptions for Jellyfin, and the invitations into a group in Immich; the status of the
  sync with a button to sync now. In English, German, French, Italian and Russian, light and dark.
- **Commands**: `sync`, `sync --dry-run`, `check`, `migrate`, and `serve` with `GET /api/health`.
- **Safety.** The app writes only to its output folder and removes only what it created; a file
  changed by hand is left alone. Nothing is removed when Immich does not answer, and a sync that
  would remove most of the links is held until it is forced.
- Docker image for `amd64` and `arm64` on ghcr.io, `compose.yaml` and an example `.env`;
  [installation](docs/install.md). README in English, German, French, Italian and Russian.

### Security

- Before every release the dependencies that ship are checked for known vulnerabilities; the
  release workflow stops on a finding. For 0.1.0: none in the Python packages and none in what
  the web page ships. The build tools of the page have two (moderate, low), which do not reach
  the image.
