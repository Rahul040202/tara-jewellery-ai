# Dataset Cleaning Report

## Summary

- Source categories processed: **6**
- Input products: **3,567**
- Duplicate products removed: **70**
- Records removed because the local image file is missing: **1**
- Total records removed: **71 (1.99% of input)**
- Cleaned products retained: **3,496**
- Duplicate rules: normalized name, normalized description, and matching standardized image (SHA-256 when file exists), applied within each category.
- Up to 10 duplicate examples per category are displayed in the notebook before rows are removed.
- Tie handling: keep the first occurrence in source-file order; removal counts are assigned to the first matching rule.

- Placeholder names repaired from product URLs: **767**
- Repeated names suffixed: **176**

## Gemstone cleanup

- Products updated: **3,496**
- `Exchange Value` entries removed from `gemstones`: **3,496**
- Remaining unique gemstone values: **Diamond, Stone**

## Results by category

| Category | Input | Duplicate name | Duplicate description | Duplicate image | Missing image | Total removed | Retained | Removal rate |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Bangles | 234 | 0 | 4 | 2 | 1 | 7 | 227 | 2.99% |
| Bracelets | 124 | 0 | 0 | 0 | 0 | 0 | 124 | 0.00% |
| Earrings | 1,300 | 0 | 27 | 5 | 0 | 32 | 1,268 | 2.46% |
| Necklaces | 129 | 0 | 0 | 0 | 0 | 0 | 129 | 0.00% |
| Pendants | 720 | 0 | 9 | 5 | 0 | 14 | 706 | 1.94% |
| Rings | 1,060 | 0 | 17 | 1 | 0 | 18 | 1,042 | 1.70% |
| **Total** | **3,567** | **0** | **57** | **13** | **1** | **71** | **3,496** | **1.99%** |

## Output files

- `all_jewellery_products_clean.json`: merged cleaned product catalog.
- `report.md`: this statistical report.
