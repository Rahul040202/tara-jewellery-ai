# Jewellery Scraping Report

## Summary

Category datasets are saved as CSV and JSON files in `data/dataset`. Each format contains the same products.

| Category | Products |
| --- | ---: |
| Rings | 1,060 |
| Earrings | 1,300 |
| Bangles | 234 |
| Necklaces | 129 |
| Pendants | 720 |
| Bracelets | 124 |
| **Total** | **3,567** |

## Recorded runs

| Category | Started | Finished | Duration | Products |
| --- | --- | --- | ---: | ---: |
| Rings | 2026-09-04 20:05 | 2026-09-04 22:27 | 2h 22m 7s | 1,060 |
| Earrings | 2026-09-05 10:22 | 2026-09-05 12:03 | 1h 40m 33s | 1,300 |

Times are local log timestamps. Other run start and completion times were not recorded in the available log excerpt.

## Scraper delay

The scraper waits a random **1–2.5 seconds** between requests by default. Set `SCRAPER_MIN_DELAY_SECONDS` and `SCRAPER_MAX_DELAY_SECONDS` to change this range.

## Environment example

Create a `.env` file in the project root to override settings:

```env
SCRAPER_MAX_PRODUCTS_PER_CATEGORY=100
SCRAPER_MIN_DELAY_SECONDS=2
SCRAPER_MAX_DELAY_SECONDS=5
SCRAPER_DOWNLOAD_IMAGES=false
SCRAPER_OUTPUT_DIR=data/dataset
```

Settings not listed in `.env` keep their defaults. The scraper reads variables with the `SCRAPER_` prefix.
