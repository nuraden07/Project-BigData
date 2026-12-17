import logging
import json
from datetime import datetime, timedelta, timezone
from bs4 import BeautifulSoup

import time
import requests
from pathlib import Path
import sys
from urllib.parse import urljoin, urldefrag
import re
from urllib.robotparser import RobotFileParser

# Menambahkan folder script ke sys.path untuk impor modular
SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.append(str(SCRIPT_DIR))

try:
    from db_connection import get_existing_urls_from_db
except ImportError:
    def get_existing_urls_from_db():
        return set()

logger = logging.getLogger(__name__)
WIB_TZ = timezone(timedelta(hours=7))
FAILED_OUTPUT_PATH = SCRIPT_DIR / "gagal.json"

# Pengaturan komentar CTH. Output VOI tetap di result.json.
COMMENT_SITE = "https://theconservativetreehouse.com"
COMMENT_AGENT = "StudentCommentResearch/1.0"
COMMENT_OUTPUT_PATH = SCRIPT_DIR / "result_comments.json"
FAILED_COMMENT_PATH = SCRIPT_DIR / "gagal_comments.json"
COMMENT_URLS = [
    "https://theconservativetreehouse.com/blog/2024/07/26/israeli-prime-minister-benjamin-netanyahu-holds-meeting-with-president-trump-in-mar-a-lago/",
    "https://theconservativetreehouse.com/blog/2025/06/15/sunday-talks-bret-baier-interviews-israeli-prime-minister-benjamin-netanyahu/",
    "https://theconservativetreehouse.com/blog/2025/09/27/benjamin-netanyahu-says-buying-tiktok-for-israeli-influence-is-the-most-important-purchase-going-on-right-now/",
    "https://theconservativetreehouse.com/blog/2026/06/03/president-trump-gives-extensive-interview-on-iran-issues-confirms-testy-conversation-with-benjamin-netanyahu/",
]



def _format_error_log(error: Exception) -> str:
    """Membentuk pesan log error yang ringkas dan informatif."""
    if isinstance(error, requests.HTTPError) and error.response is not None:
        return f"HTTPError {error.response.status_code}: {error}"
    return f"{type(error).__name__}: {error}"


def save_failed_articles(
    failed_records: list[dict],
    output_path: Path | None = None,
) -> None:
    """Menambahkan daftar kegagalan scraping ke gagal.json tanpa menimpa data sebelumnya."""
    if not failed_records:
        return

    if output_path is None:
        output_path = FAILED_OUTPUT_PATH

    existing_failures = []
    if output_path.exists():
        try:
            with open(output_path, "r", encoding="utf-8") as f:
                loaded = json.load(f)
                if isinstance(loaded, list):
                    existing_failures = loaded
                elif loaded is not None:
                    existing_failures = [loaded]
        except (json.JSONDecodeError, OSError) as error:
            logger.warning(
                "Gagal membaca %s (%s), membuat daftar gagal baru.",
                output_path,
                error,
            )

    existing_failures.extend(failed_records)

    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(existing_failures, f, indent=4, ensure_ascii=False)


def main():
    scrape_time = datetime.now(WIB_TZ).isoformat(timespec="seconds")
    failed_records = []

    try:
        index_urls = get_index(
            failed_records=failed_records,
            scrape_time=scrape_time,
        )
    except Exception as error:
        error_log = _format_error_log(error)
        logger.error("Gagal mengambil index berita: %s", error_log)
        failed_records.append(
            {
                "url": "https://voi.id/artikel/indeks",
                "waktu_scraping": scrape_time,
                "log": error_log,
            }
        )
        save_failed_articles(failed_records)
        return

    existing_urls = get_existing_urls_from_db()

    new_urls = list(
        dict.fromkeys(
            url for url in index_urls if url and url not in existing_urls
        )
    )

    print(f"Total link ditemukan: {len(index_urls)}, Link baru: {len(new_urls)}")

    if not new_urls:
        save_failed_articles(failed_records)
        print("Tidak ada berita baru.")
        return

    articles = []
    for url in new_urls:
        try:
            page = get_page(url)
            if not page.get("title") or not page.get("content"):
                raise ValueError(
                    "Judul atau konten artikel kosong setelah parsing."
                )
            articles.append(page)

        except Exception as error:
            error_log = _format_error_log(error)
            logger.warning("Gagal mengambil artikel %s: %s", url, error_log)
            failed_records.append(
                {
                    "url": url,
                    "waktu_scraping": scrape_time,
                    "log": error_log,
                }
            )
            continue

    save_failed_articles(failed_records)

    if not articles:
        print("Tidak ada artikel baru yang berhasil diambil.")
        return

    output_path = SCRIPT_DIR / "result.json"
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(articles, f, indent=4, ensure_ascii=False)


def get_index(failed_records=None, scrape_time=None):
    base_url = "https://voi.id"
    max_page = 20

    links = []
    for i in range(1, max_page + 1):
        url = f"{base_url}/artikel/indeks?channel=ALL&tanggal=&page={i}"
        try:
            soup = request(url)
        except Exception as error:
            error_log = _format_error_log(error)
            logger.warning(
                "Gagal mengambil halaman indeks %s: %s", url, error_log
            )
            if failed_records is not None:
                failed_records.append(
                    {
                        "url": url,
                        "waktu_scraping": scrape_time
                        or datetime.now(WIB_TZ).isoformat(timespec="seconds"),
                        "log": error_log,
                    }
                )
                continue
            raise

        for link in soup.select("h3.section-item-title a"):
            links.append(link.get("href"))

    return links 

def get_page(url):
    soup = request(url)
    title_element = soup.select_one("h1.mx-0.my-1.px-0")

    breadcrumb = [
        item.get_text(strip=True)
        for item in soup.select("ol.breadcrumb li")
        if item.get_text(strip=True) != "Home"
    ]

    paragraph = [
        p.get_text(strip=True)
        for p in soup.select("div.full-post-body")
    ]

    tags = [
        {
            "href": tag.get("href"),   
            "text": tag.get_text(strip=True)
        }
        for tag in soup.select("div.post-tags-section a")
    ]

    redaksi = [
        {
            "href": redaksi.select_one("a").get("href"),
            "text": redaksi.select_one("a").get_text(strip=True),
            "bagian": redaksi.select_one("small").get_text(strip=True)
        }
        for redaksi in soup.select("ul.editor-team-list li")
    ]

    published_element = soup.select_one("div.col span")

    published_time = (
        published_element.get_text(strip=True)
        if published_element else None
    )
    temp = {
        "url": url,
        "title": title_element.get_text(strip=True) if title_element else None,
        "kategori": breadcrumb[-1] if breadcrumb else None,
        "published_time": published_time,
        "content": ". ".join(paragraph),
        "tim_redaksi": redaksi,
        "tags": tags
    }
    return temp
    
def request(url):
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/131.0.0.0 Safari/537.36"
        ),
        "Accept": (
            "text/html,application/xhtml+xml,"
            "application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8"
        ),
        "Accept-Language": "id-ID,id;q=0.9,en-US;q=0.8,en;q=0.7",
        "Referer": "https://voi.id/",
        "Connection": "keep-alive",
    }

    try:
        time.sleep(3)

        response = requests.get(
            url,
            headers=headers,
            timeout=10,
        )

        response.raise_for_status()

    except requests.RequestException as error:
        logger.warning("Gagal mengambil %s: %s", url, error)
        raise

    soup = BeautifulSoup(response.text, "html.parser")

    return soup   

# ==========================================
# CRAWLING KOMENTAR CTH
# ==========================================

def _request_cth(session, url):
    response = session.get(
        url,
        timeout=40,
        allow_redirects=False
    )

    if response.status_code != 200:
        raise requests.HTTPError(
            f"HTTP {response.status_code} untuk {url}",
            response=response
        )

    return response.content.decode("utf-8-sig")


def get_comments(html, article_url, page_url):
    soup = BeautifulSoup(html, "html.parser")

    nodes = soup.select(".wpd-comment-text")

    if not nodes:
        raise ValueError(
            f"Komentar tidak ditemukan di {page_url}"
        )

    comments = []

    for node in nodes:
        text = node.get_text(" ", strip=True)

        if not text or text.lower() in {
            "[deleted]", "[removed]"
        }:
            continue

        card = node.find_parent(class_="wpd-comment")

        card_id = card.get("id", "") if card else ""

        match = re.match(r"wpd-comm-(\d+)", card_id)

        if not match:
            raise ValueError(
                f"ID komentar tidak ditemukan di {page_url}"
            )

        comments.append({
            "article_url": article_url,
            "comment_id": match.group(1),
            "comment_text": text
        })

    # Mengambil halaman komentar berikutnya
    links = set()

    pattern = re.escape(article_url) + r"comment-page-[1-9]\d*/?"

    for element in soup.select('a[href*="comment-page-"]'):
        link, _ = urldefrag(
            urljoin(page_url, element["href"])
        )

        if re.fullmatch(pattern, link):
            links.add(link.rstrip("/") + "/")

    return comments, sorted(links)


def run_comment_scraper():
    unique = {}

    scrape_time = datetime.now(WIB_TZ).isoformat(
        timespec="seconds"
    )

    url = COMMENT_SITE + "/robots.txt"

    try:
        with requests.Session() as session:

            session.headers.update({
                "User-Agent": COMMENT_AGENT
            })

            # Memeriksa aturan robots.txt
            rules = RobotFileParser()

            rules.parse(
                _request_cth(session, url).splitlines()
            )

            delay = max(
                4,
                rules.crawl_delay(COMMENT_AGENT) or 0
            )

            # Looping seluruh artikel
            for article in dict.fromkeys(COMMENT_URLS):

                article = article.strip().rstrip("/") + "/"

                pending = [article]
                visited = set()

                before = len(unique)

                print(f"Memproses artikel: {article}")

                while pending:
                    url = pending.pop(0)

                    if url in visited:
                        continue

                    if len(visited) >= 50:
                        raise RuntimeError(
                            "Batas maksimal halaman tercapai."
                        )

                    if not rules.can_fetch(COMMENT_AGENT, url):
                        raise PermissionError(
                            f"robots.txt melarang akses: {url}"
                        )

                    visited.add(url)

                    time.sleep(delay)

                    html = _request_cth(session, url)

                    comments, links = get_comments(
                        html,
                        article,
                        url
                    )

                    # Menghindari duplikasi komentar
                    for row in comments:
                        key = (
                            article,
                            row["comment_id"]
                        )

                        unique[key] = row

                    pending.extend(links)

                    print(
                        f"{len(comments)} komentar terbaca",
                        flush=True
                    )

                total = len(unique) - before

                if not total:
                    raise ValueError(
                        f"Tidak ada komentar valid: {article}"
                    )

                print(
                    f"Komentar unik artikel ini: {total}"
                )

        if not unique:
            raise ValueError(
                "Tidak ada komentar yang berhasil diambil."
            )

    except Exception as error:

        error_log = _format_error_log(error)

        logger.error(
            "Gagal mengambil komentar %s: %s",
            url,
            error_log
        )

        save_failed_articles(
            [{
                "url": url,
                "waktu_scraping": scrape_time,
                "log": error_log
            }],
            output_path=FAILED_COMMENT_PATH
        )

        raise

    # Menyimpan hasil crawling ke JSON
    temp_path = COMMENT_OUTPUT_PATH.with_suffix(".json.tmp")

    with temp_path.open("w", encoding="utf-8") as file:
        json.dump(
            list(unique.values()),
            file,
            indent=4,
            ensure_ascii=False
        )

    temp_path.replace(COMMENT_OUTPUT_PATH)

    print("=== HASIL CRAWLING KOMENTAR ===")
    print(f"Total komentar unik: {len(unique)}")
    print(f"Target 1000 tercapai: {len(unique) >= 1000}")
    print(f"Disimpan di: {COMMENT_OUTPUT_PATH}")

run_scraper = main

if __name__ == '__main__':
    main()