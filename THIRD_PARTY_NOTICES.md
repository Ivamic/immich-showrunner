# Third-party notices

Showrunner for Immich includes the following works of others. Dependencies installed by the
package managers (Python and npm packages) are not listed here; their licenses travel with them.

## IBM Plex Sans and IBM Plex Mono

The fonts of the web page, in `frontend/src/lib/assets/fonts/`.

Copyright © 2017 IBM Corp. with Reserved Font Name "Plex".
Licensed under the SIL Open Font License, Version 1.1: see
[`frontend/src/lib/assets/fonts/OFL.txt`](frontend/src/lib/assets/fonts/OFL.txt).

## Montserrat

The title font of the Mosaic artwork style, in `src/showrunner/artwork/styles/mosaic/fonts/`.

Copyright 2024 The Montserrat.Git Project Authors (https://github.com/JulietaUla/Montserrat.git).
Licensed under the SIL Open Font License, Version 1.1: see
[`src/showrunner/artwork/styles/mosaic/fonts/OFL.txt`](src/showrunner/artwork/styles/mosaic/fonts/OFL.txt).

## Caveat

The title font of the Polaroid style, in `src/showrunner/artwork/styles/polaroid/fonts/`.

Copyright 2014 The Caveat Project Authors (https://github.com/googlefonts/caveat)
Licensed under the SIL Open Font License, Version 1.1: see
[`src/showrunner/artwork/styles/polaroid/fonts/OFL.txt`](src/showrunner/artwork/styles/polaroid/fonts/OFL.txt).

## Oswald

The title font of the Film style, in `src/showrunner/artwork/styles/film/fonts/`.

Copyright 2016 The Oswald Project Authors (https://github.com/googlefonts/OswaldFont)
Licensed under the SIL Open Font License, Version 1.1: see
[`src/showrunner/artwork/styles/film/fonts/OFL-Oswald.txt`](src/showrunner/artwork/styles/film/fonts/OFL-Oswald.txt).

## VT323

The year stamp of the Film style, in `src/showrunner/artwork/styles/film/fonts/`.

Copyright 2011, The VT323 Project Authors (peter.hull@oikoi.com)
Licensed under the SIL Open Font License, Version 1.1: see
[`src/showrunner/artwork/styles/film/fonts/OFL-VT323.txt`](src/showrunner/artwork/styles/film/fonts/OFL-VT323.txt).

## Playfair Display

The title font of the Playbill style, in `src/showrunner/artwork/styles/afisha/fonts/`.

Copyright 2017 The Playfair Display Project Authors (https://github.com/clauseggers/Playfair-Display), with Reserved Font Name "Playfair Display"
Licensed under the SIL Open Font License, Version 1.1: see
[`src/showrunner/artwork/styles/afisha/fonts/OFL.txt`](src/showrunner/artwork/styles/afisha/fonts/OFL.txt).

## Marck Script

The title font of the Watercolor style, in `src/showrunner/artwork/styles/watercolor/fonts/`.

Copyright (c) 2011, Denis Masharov <denis.masharov@gmail.com> & Marck Fogel, with Reserved Font Name "Marck Script".
Licensed under the SIL Open Font License, Version 1.1: see
[`src/showrunner/artwork/styles/watercolor/fonts/OFL.txt`](src/showrunner/artwork/styles/watercolor/fonts/OFL.txt).

## PT Mono

The title font of the Pinboard style, in `src/showrunner/artwork/styles/board/fonts/`.

Copyright (c) 2011, ParaType Ltd. (http://www.paratype.com/public), with Reserved Font Names "PT Sans", "PT Serif", "PT Mono" and "ParaType".
Licensed under the SIL Open Font License, Version 1.1: see
[`src/showrunner/artwork/styles/board/fonts/OFL.txt`](src/showrunner/artwork/styles/board/fonts/OFL.txt).

## Rubik

The title font of the Diagonals style, in `src/showrunner/artwork/styles/diagonal/fonts/`.

Copyright 2015 The Rubik Project Authors (https://github.com/googlefonts/rubik).
Licensed under the SIL Open Font License, Version 1.1: see
[`src/showrunner/artwork/styles/diagonal/fonts/OFL.txt`](src/showrunner/artwork/styles/diagonal/fonts/OFL.txt).

## Cormorant Garamond

The fonts of the Editorial style, in `src/showrunner/artwork/styles/editorial/fonts/`.

Copyright 2015 the Cormorant Project Authors (github.com/CatharsisFonts/Cormorant).
Licensed under the SIL Open Font License, Version 1.1: see
[`src/showrunner/artwork/styles/editorial/fonts/OFL.txt`](src/showrunner/artwork/styles/editorial/fonts/OFL.txt).

The Diamonds style uses Marck Script (title) and Montserrat Bold (year), with their licenses in
`src/showrunner/artwork/styles/diamonds/fonts/`.

## YuNet face detection model

The model that finds faces in video frames for artwork, in `src/showrunner/artwork/models/`
(`face_detection_yunet_2023mar.onnx` from [OpenCV Zoo](https://github.com/opencv/opencv_zoo)).

Copyright (c) 2020 Shiqi Yu. Licensed under the MIT License: see
[`src/showrunner/artwork/models/LICENSE`](src/showrunner/artwork/models/LICENSE).

## CLIP image model for slideshows

Not part of the image: downloaded on first use from a fixed revision of
[`immich-app/ViT-B-32__laion2b-s34b-b79k`](https://huggingface.co/immich-app/ViT-B-32__laion2b-s34b-b79k)
(an ONNX export by Immich) into the data volume of the app, and checked by SHA-256. The model is
OpenCLIP ViT-B/32 trained on LAION-2B
([`laion/CLIP-ViT-B-32-laion2B-s34B-b79K`](https://huggingface.co/laion/CLIP-ViT-B-32-laion2B-s34B-b79K)),
licensed under the MIT License. `src/showrunner/slideshow/prompts.json` holds embeddings of a few
English phrases made once with the text half of the same model (see `tools/clip_prompts.py`).

## SigLIP 2 image model for slideshows

Not part of the image: downloaded on first use from a fixed revision of
[`onnx-community/siglip2-base-patch16-224-ONNX`](https://huggingface.co/onnx-community/siglip2-base-patch16-224-ONNX)
(an ONNX export, licensed under the Apache License 2.0) into the data volume of the app, and
checked by SHA-256. The model is SigLIP 2 base by Google
([`google/siglip2-base-patch16-224`](https://huggingface.co/google/siglip2-base-patch16-224)),
licensed under the Apache License 2.0; only its image half is used.
`src/showrunner/slideshow/quality_prompts.json` holds vectors of a few English phrases made once
with the text half of the same export (see `tools/siglip_prompts.py`).

## Beat This! model for slideshows

Not part of the image: downloaded on first use from a fixed revision of
[`musetric/beat-this-onnx`](https://huggingface.co/musetric/beat-this-onnx) (an ONNX export of the
checkpoint `final0`, with the mel filterbank of its spectrogram) into the data volume of the app,
and checked by SHA-256. [Beat This!](https://github.com/CPJKU/beat_this) — beat and downbeat
tracking by Francesco Foscarin, Jan Schlüter and Gerhard Widmer (ISMIR 2024). Code and weights:
Copyright (c) 2024 Institute of Computational Perception, JKU Linz, Austria. Licensed under the
MIT License.

The beats and bars are decoded from the output of the model by a dynamic Bayesian network written
after `DBNDownBeatTrackingProcessor` of [madmom](https://github.com/CPJKU/madmom) (Copyright (c)
2012-2014 Department of Computational Perception, Johannes Kepler University, Linz, Austria and
Austrian Research Institute for Artificial Intelligence (OFAI), Vienna, Austria; BSD 2-Clause
License), in `src/showrunner/slideshow/dbn.py`.

## GeoCalib model for levelling the horizon

Not part of the image: downloaded on first use from a fixed revision of
[`ivamic/geocalib-pinhole-onnx`](https://huggingface.co/ivamic/geocalib-pinhole-onnx) into the data
volume of the app, and checked by SHA-256. [GeoCalib](https://github.com/cvg/GeoCalib) — "GeoCalib:
Learning Single-image Calibration with Geometric Optimization" by Alexander Veicht, Paul-Edouard
Sarlin, Philipp Lindenberger and Marc Pollefeys (ECCV 2024). The weights (`geocalib-pinhole.tar`
of release v1.0) are licensed under the Creative Commons Attribution 4.0 International License
(CC BY 4.0); the file is their network exported to ONNX by `tools/export_geocalib.py`, with the
random bases of its NMF layer drawn once from a fixed seed — otherwise unchanged. The code of
GeoCalib is licensed under the Apache License 2.0; its optimizer (`geocalib/lm_optimizer.py`) is
written again in numpy in `src/showrunner/slideshow/horizon.py`.

## Portrait in the tests

`tests/data/portrait.jpg` is a reduced copy of
[Mark Twain by AF Bradley.jpg](https://commons.wikimedia.org/wiki/File:Mark_Twain_by_AF_Bradley.jpg)
from Wikimedia Commons — public domain.

## Pictures in the screenshots

The screenshots in `docs/images/screenshots/` show videos made from these pictures of Wikimedia
Commons, which are in the public domain or under CC0 1.0. They are named here for reference; no
attribution is required.

- [Pfeiffer Beach at Dusk (Unsplash).jpg](https://commons.wikimedia.org/wiki/File:Pfeiffer_Beach_at_Dusk_%28Unsplash%29.jpg) — CC0
- [Peope on Cannon Beach shore (Unsplash).jpg](https://commons.wikimedia.org/wiki/File:Peope_on_Cannon_Beach_shore_%28Unsplash%29.jpg) — CC0
- [South Beach, Miami (Unsplash).jpg](https://commons.wikimedia.org/wiki/File:South_Beach,_Miami_%28Unsplash%29.jpg) — CC0
- [Happy dog at Anjuna Beach (Unsplash).jpg](https://commons.wikimedia.org/wiki/File:Happy_dog_at_Anjuna_Beach_%28Unsplash%29.jpg) — CC0
- [Ocean washing on the beach (Unsplash).jpg](https://commons.wikimedia.org/wiki/File:Ocean_washing_on_the_beach_%28Unsplash%29.jpg) — CC0
- [Misty Atlantic Beach (Unsplash).jpg](https://commons.wikimedia.org/wiki/File:Misty_Atlantic_Beach_%28Unsplash%29.jpg) — CC0
- [Nagtabon Beach, Puerto Princesa (Unsplash).jpg](https://commons.wikimedia.org/wiki/File:Nagtabon_Beach,_Puerto_Princesa_%28Unsplash%29.jpg) — CC0
- [Steep city street (Unsplash).jpg](https://commons.wikimedia.org/wiki/File:Steep_city_street_%28Unsplash%29.jpg) — CC0
- [Bleak city street (Unsplash).jpg](https://commons.wikimedia.org/wiki/File:Bleak_city_street_%28Unsplash%29.jpg) — CC0
- [Taxi rank on city center street (Unsplash).jpg](https://commons.wikimedia.org/wiki/File:Taxi_rank_on_city_center_street_%28Unsplash%29.jpg) — CC0
- [Light painting on city street (Unsplash).jpg](https://commons.wikimedia.org/wiki/File:Light_painting_on_city_street_%28Unsplash%29.jpg) — CC0
- [Quaint City Streets (Unsplash).jpg](https://commons.wikimedia.org/wiki/File:Quaint_City_Streets_%28Unsplash%29.jpg) — CC0
- [City street light trails in Toronto (Unsplash).jpg](https://commons.wikimedia.org/wiki/File:City_street_light_trails_in_Toronto_%28Unsplash%29.jpg) — CC0
- [Bogotá city and street lights (Unsplash).jpg](https://commons.wikimedia.org/wiki/File:Bogot%C3%A1_city_and_street_lights_%28Unsplash%29.jpg) — CC0
- [Asian Street Food (Unsplash).jpg](https://commons.wikimedia.org/wiki/File:Asian_Street_Food_%28Unsplash%29.jpg) — CC0
- [Alone in the unspoilt wilderness (Unsplash).jpg](https://commons.wikimedia.org/wiki/File:Alone_in_the_unspoilt_wilderness_%28Unsplash%29.jpg) — CC0
- [Matterhorn sunset 2016 (Unsplash).jpg](https://commons.wikimedia.org/wiki/File:Matterhorn_sunset_2016_%28Unsplash%29.jpg) — CC0
- [Serene green mountains (Unsplash).jpg](https://commons.wikimedia.org/wiki/File:Serene_green_mountains_%28Unsplash%29.jpg) — CC0
- [Fog-shrouded mountain peak (Unsplash).jpg](https://commons.wikimedia.org/wiki/File:Fog-shrouded_mountain_peak_%28Unsplash%29.jpg) — CC0
- [Rainforest mountains (Unsplash).jpg](https://commons.wikimedia.org/wiki/File:Rainforest_mountains_%28Unsplash%29.jpg) — CC0
- [Sea of mountains (Unsplash).jpg](https://commons.wikimedia.org/wiki/File:Sea_of_mountains_%28Unsplash%29.jpg) — CC0
- [Sunday mountains (Unsplash).jpg](https://commons.wikimedia.org/wiki/File:Sunday_mountains_%28Unsplash%29.jpg) — CC0
- [Mark Twain by AF Bradley.jpg](https://commons.wikimedia.org/wiki/File:Mark_Twain_by_AF_Bradley.jpg) — Public domain
- [Mark Twain Sarony.jpg](https://commons.wikimedia.org/wiki/File:Mark_Twain_Sarony.jpg) — Public domain
- [Mark Twain LCCN2004672770.jpg](https://commons.wikimedia.org/wiki/File:Mark_Twain_LCCN2004672770.jpg) — Public domain
- [Mark Twain by Abdullah Frères, 1867.jpg](https://commons.wikimedia.org/wiki/File:Mark_Twain_by_Abdullah_Fr%C3%A8res,_1867.jpg) — Public domain
- [Leo Tolstoy 1897, black and white, 37767u.jpg](https://commons.wikimedia.org/wiki/File:Leo_Tolstoy_1897,_black_and_white,_37767u.jpg) — Public domain
- [L.N.Tolstoy Prokudin-Gorsky.jpg](https://commons.wikimedia.org/wiki/File:L.N.Tolstoy_Prokudin-Gorsky.jpg) — Public domain
- [Leo Tolstoy - portrait.jpg](https://commons.wikimedia.org/wiki/File:Leo_Tolstoy_-_portrait.jpg) — Public domain
- [Leo Tolstoy 1908 Portrait (3x4 cropped).jpg](https://commons.wikimedia.org/wiki/File:Leo_Tolstoy_1908_Portrait_%283x4_cropped%29.jpg) — Public domain
- [Pyotr Ilyich Tchaikovsky by Kieff.jpg](https://commons.wikimedia.org/wiki/File:Pyotr_Ilyich_Tchaikovsky_by_Kieff.jpg) — Public domain
- [Portret van Pyotr Ilyich Tchaikovsky, RP-F-F00667-AE.jpg](https://commons.wikimedia.org/wiki/File:Portret_van_Pyotr_Ilyich_Tchaikovsky,_RP-F-F00667-AE.jpg) — CC0
- [Tchaikovsky, head-and-shoulders portrait.jpg](https://commons.wikimedia.org/wiki/File:Tchaikovsky,_head-and-shoulders_portrait.jpg) — Public domain
- [Peter Ilich Tchaikovsky, head-and-shoulders portrait, facing slightly left LCCN99615569.jpg](https://commons.wikimedia.org/wiki/File:Peter_Ilich_Tchaikovsky,_head-and-shoulders_portrait,_facing_slightly_left_LCCN99615569.jpg) — Public domain

## Music set for slideshows

Downloaded on first use from the project's own mirror (a release of this repository), not part of
the image. Pieces under CC BY are trimmed and faded in slideshows; the credit is given in the
description of each slideshow episode and, unless turned off, in its end credits.

- “Water Lily” — Kevin MacLeod (incompetech.com), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), <https://incompetech.com/music/royalty-free/index.html?isrc=USUAN1400035>
- “Reawakening” — Kevin MacLeod (incompetech.com), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), <https://incompetech.com/music/royalty-free/index.html?isrc=USUAN1400017>
- “Windswept” — Kevin MacLeod (incompetech.com), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), <https://incompetech.com/music/royalty-free/index.html?isrc=USUAN1100757>
- “Clear Air” — Kevin MacLeod (incompetech.com), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), <https://incompetech.com/music/royalty-free/index.html?isrc=USUAN1100626>
- “Chopin: Nocturne Op. 15 No. 1” — Frédéric Chopin, recorded for Musopen, [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/), <https://archive.org/details/musopen-chopin>
- “Touching Moments Two - Higher” — Kevin MacLeod (incompetech.com), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), <https://incompetech.com/music/royalty-free/index.html?isrc=USUAN1100037>
- “Prelude in C (BWV 846)” — Kevin MacLeod (incompetech.com), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), <https://incompetech.com/music/royalty-free/index.html?isrc=USUAN1100689>
- “Stoic Morning” — Kevin MacLeod (incompetech.com), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), <https://incompetech.com/music/royalty-free/index.html?isrc=USUAN1100061>
- “Chopin: Nocturne Op. 9 No. 2” — Frédéric Chopin, recorded for Musopen, [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/), <https://archive.org/details/musopen-chopin>
- “Chopin: Prelude Op. 28 No. 15 (Raindrop)” — Frédéric Chopin, recorded for Musopen, [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/), <https://archive.org/details/musopen-chopin>
- “Eternal Hope” — Kevin MacLeod (incompetech.com), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), <https://incompetech.com/music/royalty-free/index.html?isrc=USUAN1100238>
- “Aretes” — Kevin MacLeod (incompetech.com), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), <https://incompetech.com/music/royalty-free/index.html?isrc=USUAN1100325>
- “Simple Duet” — Kevin MacLeod (incompetech.com), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), <https://incompetech.com/music/royalty-free/index.html?isrc=USUAN1100074>
- “Winter Chimes” — Kevin MacLeod (incompetech.com), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), <https://incompetech.com/music/royalty-free/index.html?isrc=USUAN1100009>
- “Life of Riley” — Kevin MacLeod (incompetech.com), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), <https://incompetech.com/music/royalty-free/index.html?isrc=USUAN1400054>
- “Easy Lemon” — Kevin MacLeod (incompetech.com), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), <https://incompetech.com/music/royalty-free/index.html?isrc=USUAN1200076>
- “Valse Gymnopedie” — Kevin MacLeod (incompetech.com), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), <https://incompetech.com/music/royalty-free/index.html?isrc=USUAN2100012>
- “Rumination” — Kevin MacLeod (incompetech.com), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), <https://incompetech.com/music/royalty-free/index.html?isrc=USUAN1100354>
- “Chopin: Waltz Op. 69 No. 1” — Frédéric Chopin, recorded for Musopen, [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/), <https://archive.org/details/musopen-chopin>
- “Carefree” — Kevin MacLeod (incompetech.com), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), <https://incompetech.com/music/royalty-free/index.html?isrc=USUAN1400037>
- “Heartwarming” — Kevin MacLeod (incompetech.com), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), <https://incompetech.com/music/royalty-free/index.html?isrc=USUAN1100207>
- “Acoustic Blues” — Jason Shaw (audionautix.com), [CC BY 3.0 US](https://creativecommons.org/licenses/by/3.0/us/), <https://freemusicarchive.org/music/Jason_Shaw/Audionautix_Acoustic/ACOUSTIC_BLUES____2-32/>
- “Sunshine” — Kevin MacLeod (incompetech.com), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), <https://incompetech.com/music/royalty-free/index.html?isrc=USUAN1100517>
- “Rainbows” — Kevin MacLeod (incompetech.com), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), <https://incompetech.com/music/royalty-free/index.html?isrc=USUAN1600063>
- “On My Way” — Kevin MacLeod (incompetech.com), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), <https://incompetech.com/music/royalty-free/index.html?isrc=USUAN1600062>
- “Chopin: Waltz Op. 64 No. 1” — Frédéric Chopin, recorded for Musopen, [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/), <https://archive.org/details/musopen-chopin>
- “Chopin: Waltz Op. 70 No. 1” — Frédéric Chopin, recorded for Musopen, [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/), <https://archive.org/details/musopen-chopin>
- “Jesu, Joy of Man's Desiring” — Kevin MacLeod (incompetech.com), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), <https://incompetech.com/music/royalty-free/index.html?isrc=USUAN1100189>
- “Court of the Queen” — Kevin MacLeod (incompetech.com), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), <https://incompetech.com/music/royalty-free/index.html?isrc=USUAN1100728>
- “Chopin: Waltz Op. 64 No. 2” — Frédéric Chopin, recorded for Musopen, [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/), <https://archive.org/details/musopen-chopin>
- “Americana” — Kevin MacLeod (incompetech.com), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), <https://incompetech.com/music/royalty-free/index.html?isrc=USUAN1200092>
- “Skye Cuillin” — Kevin MacLeod (incompetech.com), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), <https://incompetech.com/music/royalty-free/index.html?isrc=USUAN1100346>
- “The Parting” — Kevin MacLeod (incompetech.com), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), <https://incompetech.com/music/royalty-free/index.html?isrc=USUAN1100638>
- “For Originz” — Kevin MacLeod (incompetech.com), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), <https://incompetech.com/music/royalty-free/index.html?isrc=USUAN1100700>
- “Ascending the Vale” — Kevin MacLeod (incompetech.com), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), <https://incompetech.com/music/royalty-free/index.html?isrc=USUAN1600064>
