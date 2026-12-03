# Before: media read with the current matcher

Recorded 2026-11-28 by calling `PlaceMediaService.list_for_trip` directly with `MEDIA_ENRICH_ENABLED=true`, on a cache that had been cleared for these trips. Verdicts come from reading each returned file title against the stop name and its Commons and Wikidata data. The photos themselves were not checked by eye, so "right" means the title plausibly names this place.

Verdicts: **right** (title names this place), **wrong** (title names another place or a different kind of thing), **document** (a PDF or scanned page), **missing** (no item returned).

## Summary

| Trip | Stops | With an item | Right | Wrong | Document | Missing | Read time |
|------|-------|--------------|-------|-------|----------|---------|-----------|
| Dhaka (`36be01ac…`) | 18 | 15 | 6 | 4 | 5 | 3 | 11.4 s |
| Darjeeling (`7f0a7cd5…`) | 9 | 9 | 2 | 5 | 2 | 0 | 11.8 s |

Note: the 25 s from the earlier browser run was a cold read; this run took about 11 s on a warm backend.

Right in total: **8 of 27**. Items shown in total: **24**, so 16 of them (about two thirds) are wrong or documents.

## Dhaka

| Stop | Returned file | Verdict | Note |
|------|---------------|---------|------|
| 1.1 Baitul Aman Jame Masjid | New_Market_Baitul_Aman_Jame_Mosque_4.jpg | right | name search |
| 1.2 Ananda Cinema Hall | Bangladesh gazette 2017-10-29 (.pdf) | document | |
| 1.3 Freedom fighter Iftekhar Khaled burial ground | — | missing | |
| 1.4 Church of Jesus Christ of Latter-day Saints (LDS) | The_Church_of_Jesus_Christ…_Idaho_Falls.jpg | wrong | Idaho, USA |
| 1.5 Bangabandhu chattar | …Bangabandhu_Chattar_Foundation_Stone_Pabna_2023….jpg | wrong | Pabna, a different site |
| 1.6 Asad Gate | Asad_gate.jpg | right | |
| 2.1 Khejur Bagan Jame Masjid | Bangladesh gazette 2023-01-05 (.pdf) | document | |
| 2.2 Khejur Bagan Jame Mosque | Bangladesh gazette 2023-01-05 (.pdf) | document | same PDF as 2.1 |
| 2.3 Krishi Labratory Jame Masjid | — | missing | |
| 2.4 Kebab on 7 | Sultan_Kebab,_Sultan_Turkish_Restaurant,_Bussorah_Street.jpg | wrong | Singapore |
| 2.5 Jame Mosque | Jame_mosque_of_Yazd.jpg | wrong | Iran |
| 2.6 Liberation War Museum | Liberation_War_Museum,new_building.jpg | right | |
| 3.1 SAARC Fountain | — | missing | has `Category:SAARC Fountain`; the category bug drops it |
| 3.2 Paschim Raja Bazar Jame Masjid | Bangladesh gazette 2017-11-01 (.pdf) | document | |
| 3.3 National Parliament Area | National_Parliament_Area.jpg | right | |
| 3.4 Parliament of Bangladesh | Bangladesh_Parliament_Building_321654.jpg | right | |
| 3.5 Mausoleum of Ziaur Rahman | Mausoleum_of_Ziaur_Rahman_(09).jpg | right | |
| 3.6 Oriental pied hornbill cage | The_Avicultural_magazine…(1908).pdf | document | also wrong: a 1908 journal scan |

## Darjeeling

| Stop | Returned file | Verdict | Note |
|------|---------------|---------|------|
| 1.1 Tenzing Rock | Tenzing_Rock_Darjeeling_DSC02017.jpg | right | |
| 1.2 Tiger Hill | Map_of_Tiger_Hill_Survey_District_(1935).jpg | wrong | a 1935 survey map, not a photo |
| 1.3 Nightingale Park | Shrubbery_Nightingale_Park_in_Darjeeling….jpg | right | |
| 1.4 Natural history museum | Museo_de_Historia_Natural,_Londres….jpg | wrong | London |
| 1.5 Street Food Stalls | Alor_Street_(230127)_03.jpg | wrong | Jalan Alor, Kuala Lumpur (likely) |
| 1.6 Mall Road | Bird_eye_View_of_Mall_Road,_Shimla.jpg | wrong | Shimla |
| 2.1 old hotel overlooking city and tea | Hotel_Chamberlin,_Old_Point_Comfort,_Va.(…).pdf | document | also wrong: Virginia, USA |
| 2.2 We love Sikkim sign | Magnetic_Survey_connected_with_Sikkim…(…).pdf | document | also wrong: a survey report |
| 2.3 Gandhi statue | Mahatma_Gandhi_Statue,_Vidhana_Soudha.jpg | wrong | Bengaluru |

## Failure pattern

- Every wrong and document item came from the name-only search. None came from a tag, because no tag in these trips produced an item.
- Five PDFs appeared in Dhaka and two in Darjeeling. The earlier note said two, so the count was low.
- Three Dhaka stops with a usable tag or name got nothing (one `Category:` tag, two plain names).
- Dhaka's 3.1 is the clearest case for the category fix: the tag is present and the stop got nothing.
