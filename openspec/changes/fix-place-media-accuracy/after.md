# After: media read with the evidence ladder

Recorded 2026-11-28 through the real endpoint `GET /api/v1/trips/{id}/media`, on an API process started with `MEDIA_ENRICH_ENABLED=true` only in that process's environment (`.env` not changed). The places cache was reset once first (`UPDATE places SET media = NULL`, 27 rows cleared, 3 of them `[]`).

Two reads ran in order for each trip. Dhaka's first read hit the 15 s budget: 9 of 18 stops finished, and the other 9 stayed NULL. Its second read finished them. Darjeeling's first read finished all 9 stops. The table uses the state after both reads. Verdicts use the same rules as `before.md`: the returned title is read against the stop name. Photos were not checked by eye.

Verdicts: **right**, **wrong**, **document**, **missing**.

## Summary

| Trip | Stops | With an item | Right | Wrong | Document | Missing | Read time (server) |
|------|-------|--------------|-------|-------|----------|---------|--------------------|
| Dhaka (`36be01ac…`) | 18 | 5 | 5 | 0 | 0 | 13 | cold 15.1 s (budget hit, 9 unfinished); rerun 12.4 s |
| Darjeeling (`7f0a7cd5…`) | 9 | 3 | 3 | 0 | 0 | 6 | cold 7.8 s |

Right stops: **8 of 27** (before: 8 of 27). Items shown: **8** (before: 24). Wrong and document items: **0** (before: 16).

Hit rate did not go up. The same number of stops got a correct photo. What changed is precision: every item shown now is plausibly the right place, and no PDFs appear. The cost is that three photos that were right before are gone (see below), and three new ones were found.

## Compared with before

- **Gained right:** 3.1 SAARC Fountain (Dhaka, via the Bengali title `সার্ক ফোয়ারা`, a title match the category tag used to miss); 1.2 Tiger Hill (Darjeeling, a real photo instead of a 1935 survey map); 1.6 Mall Road (Darjeeling, a photo of Mall Road instead of Shimla).
- **Lost right:** 1.1 Baitul Aman Jame Masjid (Dhaka); 1.6 Asad Gate (Dhaka); 1.3 Nightingale Park (Darjeeling). These photos came from name search, and the new rules dropped them. I did not trace the cause for each one. The likely cause is that the Commons file has no coordinates, or sits outside the 200 m geosearch radius, so the nearby step cannot find it. That is unverified.
- **Removed wrong or document items:** Idaho Falls temple, Bangabandhu Chattar (Pabna), Singapore kebab, Yazd Jame Mosque, a Latin-to-Bengaluru statue, Shimla, Kuala Lumpur (Jalan Alor), London, Virginia hotel, survey reports, and every PDF (7 in total).

## Dhaka

| Stop | Returned file | Verdict | Note |
|------|---------------|---------|------|
| 1.1 Baitul Aman Jame Masjid | — | missing | was right before (name search); lost |
| 1.2 Ananda Cinema Hall | — | missing | PDF removed |
| 1.3 Freedom fighter Iftekhar Khaled burial ground | — | missing | |
| 1.4 Church of Jesus Christ of Latter-day Saints (LDS) | — | missing | Idaho removed |
| 1.5 Bangabandhu chattar | — | missing | Pabna removed |
| 1.6 Asad Gate | — | missing | was right before; lost |
| 2.1 Khejur Bagan Jame Masjid | — | missing | PDF removed |
| 2.2 Khejur Bagan Jame Mosque | — | missing | PDF removed |
| 2.3 Krishi Labratory Jame Masjid | — | missing | |
| 2.4 Kebab on 7 | — | missing | Singapore removed |
| 2.5 Jame Mosque | — | missing | Yazd removed |
| 2.6 Liberation War Museum | Artifacts_in_front_of_Liberation_War_Museum_44.jpg | right | wikimedia |
| 3.1 SAARC Fountain | 1.সার্ক_ফোয়ারা.jpg | right | wikimedia; Bengali title matched; was missing |
| 3.2 Paschim Raja Bazar Jame Masjid | — | missing | PDF removed |
| 3.3 National Parliament Area | National_Assembly_of_Bangladesh_(10).jpg | right | wikimedia |
| 3.4 Parliament of Bangladesh | National_Parliament_Building_02.jpg | right | wikimedia |
| 3.5 Mausoleum of Ziaur Rahman | 400px-Mausoleum_of_Ziaur_Rahman_(09).jpg | right | opentripmap thumbnail on upload.wikimedia.org |
| 3.6 Oriental pied hornbill cage | — | missing | 1908 journal PDF removed |

## Darjeeling

| Stop | Returned file | Verdict | Note |
|------|---------------|---------|------|
| 1.1 Tenzing Rock | Gombu_Rock_-_Darjeeling_(1).jpg | right | wikimedia |
| 1.2 Tiger Hill | Tiger_Hill_Darjeeling_West_Bengal_India_(3).JPG | right | wikimedia; was a 1935 map before |
| 1.3 Nightingale Park | — | missing | was right before; lost |
| 1.4 Natural history museum | — | missing | London removed |
| 1.5 Street Food Stalls | — | missing | Kuala Lumpur removed |
| 1.6 Mall Road | Oxford_Bookstore_-_Darjeeling_Mall_(2).jpg | right | wikimedia; was Shimla before |
| 2.1 old hotel overlooking city and tea | — | missing | PDF and Virginia removed |
| 2.2 We love Sikkim sign | — | missing | survey PDF removed |
| 2.3 Gandhi statue | — | missing | Bengaluru removed |

## Checks

- Wrong matches from `before.md` that still show: none.
- PDFs or documents: none.
- Credits: plain text. Examples: `Saiful Aopu & Nahid Sultan`, `Helal321`, `ইব্রাহিম হাসান`. No markup in any returned attribution.
- Dhaka cold read: returned in 15.1 s server time with the budget honoured, but only 9 of 18 stops finished. The other 9 stayed NULL and the second read finished them. The 15 s budget is not enough for an 18-stop cold read. A rerun is needed, and the frontend should expect that.
- Darjeeling cold read: 7.8 s, all 9 stops finished.
