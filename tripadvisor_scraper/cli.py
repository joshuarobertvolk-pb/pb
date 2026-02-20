"""Command-line interface for the TripAdvisor reviews scraper."""

import argparse
import logging
import sys

from tripadvisor_scraper.scraper import TripAdvisorScraper


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Scrape reviews from TripAdvisor locations.",
        epilog=(
            "Example:\n"
            "  tripadvisor-scraper "
            '"https://www.tripadvisor.com/Restaurant_Review-g60763-d802686-Reviews-Joe_s_Pizza-New_York_City_New_York.html" '
            "-o reviews.csv"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "url",
        help="TripAdvisor location URL (restaurant, hotel, or attraction)",
    )
    parser.add_argument(
        "-o",
        "--output",
        default="reviews.csv",
        help="Output file path (default: reviews.csv). Use .json extension for JSON output.",
    )
    parser.add_argument(
        "-p",
        "--max-pages",
        type=int,
        default=0,
        help="Maximum number of review pages to scrape. 0 = all pages (default: 0).",
    )
    parser.add_argument(
        "-d",
        "--delay",
        type=float,
        default=2.0,
        help="Delay in seconds between page requests (default: 2.0).",
    )
    parser.add_argument(
        "--max-retries",
        type=int,
        default=3,
        help="Max retries per failed request (default: 3).",
    )
    parser.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        help="Enable verbose logging.",
    )

    args = parser.parse_args(argv)

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
    )

    scraper = TripAdvisorScraper(
        delay=args.delay,
        max_retries=args.max_retries,
    )

    result = scraper.scrape(args.url, max_pages=args.max_pages)

    if not result.reviews:
        logging.warning("No reviews were scraped.")
        return 1

    output = args.output
    if output.endswith(".json"):
        scraper.save_json(result, output)
    else:
        scraper.save_csv(result, output)

    print(
        f"Scraped {result.total_reviews_scraped} reviews "
        f"from '{result.location_name}' -> {output}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
