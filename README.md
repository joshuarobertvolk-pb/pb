# TripAdvisor Reviews Scraper

Scrapes reviews from TripAdvisor location pages (restaurants, hotels, attractions) and exports them to CSV or JSON.

## Installation

```bash
pip install -r requirements.txt
```

Or install as a package:

```bash
pip install .
```

## Usage

### Command Line

```bash
# Scrape all reviews and save to CSV
python -m tripadvisor_scraper.cli "https://www.tripadvisor.com/Restaurant_Review-g60763-d802686-Reviews-Joe_s_Pizza-New_York_City_New_York.html"

# Save as JSON
python -m tripadvisor_scraper.cli "https://www.tripadvisor.com/Restaurant_Review-..." -o reviews.json

# Limit to first 5 pages
python -m tripadvisor_scraper.cli "https://www.tripadvisor.com/Restaurant_Review-..." --max-pages 5

# Custom delay and verbose output
python -m tripadvisor_scraper.cli "https://www.tripadvisor.com/Restaurant_Review-..." -d 3.0 -v
```

If installed as a package:

```bash
tripadvisor-scraper "https://www.tripadvisor.com/Restaurant_Review-..." -o output.csv
```

### Options

| Flag | Description | Default |
|------|-------------|---------|
| `url` | TripAdvisor location URL | (required) |
| `-o, --output` | Output file path (.csv or .json) | `reviews.csv` |
| `-p, --max-pages` | Max pages to scrape (0 = all) | `0` |
| `-d, --delay` | Delay between requests (seconds) | `2.0` |
| `--max-retries` | Retries per failed request | `3` |
| `-v, --verbose` | Enable verbose logging | off |

### As a Library

```python
from tripadvisor_scraper import TripAdvisorScraper

scraper = TripAdvisorScraper(delay=2.0)

result = scraper.scrape(
    "https://www.tripadvisor.com/Restaurant_Review-g60763-d802686-Reviews-Joe_s_Pizza-New_York_City_New_York.html",
    max_pages=3,
)

for review in result.reviews:
    print(f"{review.rating}/5 - {review.title}")
    print(f"  {review.text[:100]}...")
    print()

# Export
scraper.save_csv(result, "reviews.csv")
scraper.save_json(result, "reviews.json")
```

## Output Fields

Each review contains:

- **title** — Review title/headline
- **text** — Full review text
- **rating** — Star rating (1–5)
- **date** — Date of the review
- **reviewer_name** — Username of the reviewer
- **reviewer_location** — Reviewer's stated location
- **trip_type** — Type of trip (if available)
- **helpful_votes** — Number of helpful votes
- **url** — Direct link to the review

## Notes

- The scraper adds a configurable delay between requests to be respectful of TripAdvisor's servers.
- TripAdvisor may change its page structure at any time, which could break the scraper. The scraper uses multiple fallback strategies for extracting data to be resilient against minor layout changes.
- This tool is intended for personal use and research. Be sure to comply with TripAdvisor's Terms of Service.
