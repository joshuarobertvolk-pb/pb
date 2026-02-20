"""TripAdvisor reviews scraper.

Scrapes review data from TripAdvisor location pages including review text,
ratings, dates, reviewer info, and review titles.
"""

import csv
import json
import logging
import re
import time
from dataclasses import asdict, dataclass, field
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup

logger = logging.getLogger(__name__)

BASE_URL = "https://www.tripadvisor.com"

DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
    "Accept-Encoding": "gzip, deflate, br",
    "Connection": "keep-alive",
}


@dataclass
class Review:
    """A single TripAdvisor review."""

    title: str = ""
    text: str = ""
    rating: int | None = None
    date: str = ""
    reviewer_name: str = ""
    reviewer_location: str = ""
    trip_type: str = ""
    helpful_votes: int = 0
    url: str = ""


@dataclass
class ScrapeResult:
    """Result of a scraping session."""

    location_name: str = ""
    location_url: str = ""
    total_reviews_scraped: int = 0
    reviews: list[Review] = field(default_factory=list)


class TripAdvisorScraper:
    """Scrapes reviews from TripAdvisor location pages.

    Usage:
        scraper = TripAdvisorScraper()
        result = scraper.scrape("https://www.tripadvisor.com/Restaurant_Review-...")
        scraper.save_csv(result, "reviews.csv")
    """

    def __init__(
        self,
        delay: float = 2.0,
        max_retries: int = 3,
        headers: dict | None = None,
    ):
        self.delay = delay
        self.max_retries = max_retries
        self.session = requests.Session()
        self.session.headers.update(headers or DEFAULT_HEADERS)

    def scrape(self, url: str, max_pages: int = 0) -> ScrapeResult:
        """Scrape reviews from a TripAdvisor location URL.

        Args:
            url: TripAdvisor location URL (restaurant, hotel, or attraction).
            max_pages: Maximum number of review pages to scrape. 0 = all pages.

        Returns:
            ScrapeResult with all scraped reviews.
        """
        url = self._normalize_url(url)
        result = ScrapeResult(location_url=url)

        page_num = 0
        current_url = url

        while True:
            if max_pages and page_num >= max_pages:
                logger.info("Reached max pages limit (%d)", max_pages)
                break

            logger.info("Scraping page %d: %s", page_num + 1, current_url)
            html = self._fetch(current_url)
            if html is None:
                logger.error("Failed to fetch page %d", page_num + 1)
                break

            soup = BeautifulSoup(html, "lxml")

            if page_num == 0:
                result.location_name = self._extract_location_name(soup)
                logger.info("Location: %s", result.location_name)

            reviews = self._extract_reviews(soup, current_url)
            if not reviews:
                logger.info("No reviews found on page %d, stopping", page_num + 1)
                break

            result.reviews.extend(reviews)
            logger.info(
                "Extracted %d reviews from page %d (total: %d)",
                len(reviews),
                page_num + 1,
                len(result.reviews),
            )

            next_url = self._find_next_page(soup, current_url)
            if not next_url:
                logger.info("No next page found, scraping complete")
                break

            current_url = next_url
            page_num += 1
            time.sleep(self.delay)

        result.total_reviews_scraped = len(result.reviews)
        logger.info("Scraping complete. Total reviews: %d", result.total_reviews_scraped)
        return result

    def _normalize_url(self, url: str) -> str:
        """Ensure the URL is absolute and points to TripAdvisor."""
        parsed = urlparse(url)
        if not parsed.scheme:
            url = "https://" + url
        return url

    def _fetch(self, url: str) -> str | None:
        """Fetch a page with retries."""
        for attempt in range(1, self.max_retries + 1):
            try:
                response = self.session.get(url, timeout=30)
                response.raise_for_status()
                return response.text
            except requests.RequestException as e:
                logger.warning(
                    "Request failed (attempt %d/%d): %s",
                    attempt,
                    self.max_retries,
                    e,
                )
                if attempt < self.max_retries:
                    backoff = 2**attempt
                    time.sleep(backoff)
        return None

    def _extract_location_name(self, soup: BeautifulSoup) -> str:
        """Extract the location/business name from the page."""
        # Try the main heading
        h1 = soup.find("h1")
        if h1:
            return h1.get_text(strip=True)

        # Fallback to title tag
        title = soup.find("title")
        if title:
            text = title.get_text(strip=True)
            # Strip common suffixes like "- TripAdvisor"
            return re.sub(r"\s*[-|].*$", "", text)

        return "Unknown Location"

    def _extract_reviews(self, soup: BeautifulSoup, page_url: str) -> list[Review]:
        """Extract all reviews from a page."""
        reviews = []

        # TripAdvisor uses data-automation="reviewCard" or similar containers
        review_cards = soup.find_all("div", {"data-automation": "reviewCard"})

        if not review_cards:
            # Fallback: look for review containers by common class patterns
            review_cards = soup.find_all(
                "div", class_=re.compile(r"review-container|reviewSelector", re.I)
            )

        if not review_cards:
            # Another fallback: look for review cards in the reviews section
            review_cards = self._find_review_containers(soup)

        for card in review_cards:
            review = self._parse_review_card(card, page_url)
            if review and (review.text or review.title):
                reviews.append(review)

        return reviews

    def _find_review_containers(self, soup: BeautifulSoup) -> list:
        """Fallback method to find review containers using structural patterns."""
        containers = []

        # Look for elements that contain both a rating bubble and review text
        for div in soup.find_all("div"):
            has_rating = div.find(
                "svg", class_=re.compile(r"bubble", re.I)
            ) or div.find("span", class_=re.compile(r"ui_bubble_rating", re.I))

            has_text = div.find(
                "span", class_=re.compile(r"oCpZu|reviewText", re.I)
            ) or div.find("q")

            if has_rating and has_text:
                # Avoid nested matches — only keep outermost
                is_nested = any(div in c.descendants for c in containers)
                if not is_nested:
                    containers.append(div)

        return containers

    def _parse_review_card(self, card, page_url: str) -> Review | None:
        """Parse a single review card element into a Review."""
        review = Review()

        # --- Title ---
        title_el = card.find(
            "a", class_=re.compile(r"title", re.I)
        ) or card.find("span", class_=re.compile(r"noQuotes|title", re.I))
        if title_el:
            review.title = title_el.get_text(strip=True)
            link = title_el.get("href")
            if link:
                review.url = urljoin(BASE_URL, link)

        # Also check for data-automation="reviewTitle"
        if not review.title:
            title_el = card.find(attrs={"data-automation": "reviewTitle"})
            if title_el:
                review.title = title_el.get_text(strip=True)

        # --- Rating ---
        # Look for bubble rating (class like "ui_bubble_rating bubble_50")
        bubble = card.find("span", class_=re.compile(r"ui_bubble_rating"))
        if bubble:
            classes = bubble.get("class", [])
            for cls in classes:
                match = re.search(r"bubble_(\d+)", cls)
                if match:
                    review.rating = int(match.group(1)) // 10
                    break

        # SVG-based rating (newer layout)
        if review.rating is None:
            svg_title = card.find("title", string=re.compile(r"\d+\.?\d*\s*of\s*5", re.I))
            if svg_title:
                match = re.search(r"(\d+\.?\d*)\s*of\s*5", svg_title.string)
                if match:
                    review.rating = round(float(match.group(1)))

        # aria-label based rating
        if review.rating is None:
            rated_el = card.find(attrs={"aria-label": re.compile(r"\d+\s*of\s*5\s*bubbles?", re.I)})
            if rated_el:
                match = re.search(r"(\d+)\s*of\s*5", rated_el["aria-label"])
                if match:
                    review.rating = int(match.group(1))

        # --- Review text ---
        # Newer TripAdvisor layouts
        text_el = card.find("span", class_=re.compile(r"oCpZu|reviewText", re.I))
        if text_el:
            review.text = text_el.get_text(strip=True)

        # Older layout with <q> tag
        if not review.text:
            q_tag = card.find("q")
            if q_tag:
                review.text = q_tag.get_text(strip=True)

        # Fallback: data-automation="reviewBody"
        if not review.text:
            body_el = card.find(attrs={"data-automation": "reviewBody"})
            if body_el:
                review.text = body_el.get_text(strip=True)

        # --- Date ---
        date_el = card.find("span", class_=re.compile(r"teHYY|reviewDate", re.I))
        if date_el:
            review.date = date_el.get_text(strip=True)

        if not review.date:
            date_el = card.find(string=re.compile(r"(Date of visit|Written|Reviewed)", re.I))
            if date_el:
                review.date = date_el.strip()

        # title attribute on date element
        if not review.date:
            date_el = card.find(attrs={"title": re.compile(r"\w+ \d{4}")})
            if date_el:
                review.date = date_el.get("title", "")

        # --- Reviewer name ---
        reviewer_el = card.find("a", class_=re.compile(r"username|member", re.I))
        if reviewer_el:
            review.reviewer_name = reviewer_el.get_text(strip=True)

        if not review.reviewer_name:
            reviewer_el = card.find(
                attrs={"data-automation": re.compile(r"reviewerName|username", re.I)}
            )
            if reviewer_el:
                review.reviewer_name = reviewer_el.get_text(strip=True)

        # --- Reviewer location ---
        loc_el = card.find("span", class_=re.compile(r"hometown|userLocation", re.I))
        if loc_el:
            review.reviewer_location = loc_el.get_text(strip=True)

        # --- Trip type ---
        trip_el = card.find(string=re.compile(r"(trip type|type of trip)", re.I))
        if trip_el:
            parent = trip_el.find_parent()
            if parent:
                review.trip_type = parent.get_text(strip=True)
                review.trip_type = re.sub(
                    r"(trip type|type of trip)[:\s]*", "", review.trip_type, flags=re.I
                ).strip()

        # --- Helpful votes ---
        helpful_el = card.find(string=re.compile(r"helpful vote", re.I))
        if helpful_el:
            match = re.search(r"(\d+)", helpful_el.string or "")
            if match:
                review.helpful_votes = int(match.group(1))

        return review

    def _find_next_page(self, soup: BeautifulSoup, current_url: str) -> str | None:
        """Find the URL for the next page of reviews."""
        # Look for "Next" pagination link
        next_link = soup.find("a", {"aria-label": re.compile(r"next", re.I)})
        if next_link and next_link.get("href"):
            return urljoin(BASE_URL, next_link["href"])

        # Look for pagination by class
        next_link = soup.find("a", class_=re.compile(r"next|pagination.*next", re.I))
        if next_link and next_link.get("href"):
            return urljoin(BASE_URL, next_link["href"])

        # TripAdvisor uses offset-based pagination in URLs
        # e.g., -Reviews-or10- means offset 10 (page 2)
        next_url = self._construct_next_page_url(current_url)
        if next_url and next_url != current_url:
            return next_url

        return None

    def _construct_next_page_url(self, current_url: str) -> str | None:
        """Build the next page URL using TripAdvisor's offset pattern.

        TripAdvisor URLs use patterns like:
          .../Restaurant_Review-g123-d456-Reviews-Name.html       (page 1)
          .../Restaurant_Review-g123-d456-Reviews-or10-Name.html  (page 2)
          .../Restaurant_Review-g123-d456-Reviews-or20-Name.html  (page 3)
        """
        # Match existing offset
        match = re.search(r"-Reviews-or(\d+)-", current_url)
        if match:
            current_offset = int(match.group(1))
            next_offset = current_offset + 10
            return re.sub(
                r"-Reviews-or\d+-",
                f"-Reviews-or{next_offset}-",
                current_url,
            )

        # No offset yet — this is page 1, construct page 2
        match = re.search(r"(-Reviews-)", current_url)
        if match:
            return current_url.replace("-Reviews-", "-Reviews-or10-", 1)

        return None

    @staticmethod
    def save_csv(result: ScrapeResult, filepath: str) -> None:
        """Save scraped reviews to a CSV file."""
        if not result.reviews:
            logger.warning("No reviews to save")
            return

        fieldnames = [
            "title",
            "text",
            "rating",
            "date",
            "reviewer_name",
            "reviewer_location",
            "trip_type",
            "helpful_votes",
            "url",
        ]

        with open(filepath, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            for review in result.reviews:
                writer.writerow(asdict(review))

        logger.info("Saved %d reviews to %s", len(result.reviews), filepath)

    @staticmethod
    def save_json(result: ScrapeResult, filepath: str) -> None:
        """Save scraped reviews to a JSON file."""
        data = {
            "location_name": result.location_name,
            "location_url": result.location_url,
            "total_reviews_scraped": result.total_reviews_scraped,
            "reviews": [asdict(r) for r in result.reviews],
        }

        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)

        logger.info("Saved %d reviews to %s", len(result.reviews), filepath)
