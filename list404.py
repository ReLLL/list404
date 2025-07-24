#!/usr/bin/env python3
"""
List404 - A CLI tool to find broken links (404, 500, etc.) on websites and create sitemap.XML, llms.txt
"""

import argparse
import csv
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import List, Set, Optional
from urllib.parse import urljoin, urlparse
from datetime import datetime

import requests
from bs4 import BeautifulSoup
from colorama import Fore, init

# Initialize colorama for cross-platform colored output
init(autoreset=True)


class Link404Finder:
    def __init__(self, base_url: str, error_codes: List[int],
                 check_text: bool = False, delay: float = 0.0,
                 max_workers: int = 1):
        self.base_url = base_url
        self.error_codes = error_codes
        self.check_text = check_text
        self.delay = delay
        self.max_workers = max_workers
        self.visited_urls: Set[str] = set()
        self.broken_links: List[dict] = []
        self.all_pages: List[dict] = []
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'Mozilla/5.0 (compatible; List404Bot/1.0)'
        })

    def is_same_domain(self, url: str) -> bool:
        """Check if URL belongs to the same domain as base_url"""
        base_domain = urlparse(self.base_url).netloc
        url_domain = urlparse(url).netloc
        return url_domain == base_domain

    def extract_links(self, html: str, base_url: str) -> List[dict]:
        """Extract all links from HTML content"""
        soup = BeautifulSoup(html, 'html.parser')
        links = []

        for link in soup.find_all('a', href=True):
            href = link['href']
            absolute_url = urljoin(base_url, href)
            anchor_text = link.get_text(strip=True)

            links.append({
                'url': absolute_url,
                'anchor_text': anchor_text,
                'source_page': base_url
            })

        return links

    def check_link(self, link_info: dict) -> Optional[dict]:
        """Check if a link returns an error code"""
        try:
            if self.delay > 0:
                time.sleep(self.delay)

            response = self.session.head(
                link_info['url'], timeout=10, allow_redirects=True)

            # Check HTTP status code
            if response.status_code in self.error_codes:
                return {
                    'source_page': link_info['source_page'],
                    'link_url': link_info['url'],
                    'anchor_text': link_info['anchor_text'],
                    'error_code': response.status_code,
                    'error_type': 'HTTP'
                }

            # If checking text content for error codes
            if self.check_text:
                try:
                    response = self.session.get(link_info['url'], timeout=10)
                    for error_code in self.error_codes:
                        if str(error_code) in response.text:
                            return {
                                'source_page': link_info['source_page'],
                                'link_url': link_info['url'],
                                'anchor_text': link_info['anchor_text'],
                                'error_code': error_code,
                                'error_type': 'TEXT'
                            }
                except Exception:
                    pass

        except Exception as e:
            print(f"{Fore.YELLOW}Warning: Could not check "
                  f"{link_info['url']}: {str(e)}")

        return None

    def crawl_page(self, url: str) -> List[dict]:
        """Crawl a single page and extract all links"""
        if url in self.visited_urls:
            return []

        self.visited_urls.add(url)

        try:
            if self.delay > 0:
                time.sleep(self.delay)

            response = self.session.get(url, timeout=10)
            response.raise_for_status()

            print(f"{Fore.BLUE}Crawling: {url}")

            # Extract page title
            soup = BeautifulSoup(response.text, 'html.parser')
            title_tag = soup.find('title')
            page_title = title_tag.get_text(strip=True) if title_tag else ''

            # Store page information
            self.all_pages.append({
                'url': url,
                'title': page_title,
                'status_code': response.status_code
            })

            return self.extract_links(response.text, url)

        except Exception as e:
            print(f"{Fore.RED}Error crawling {url}: {str(e)}")
            return []

    def crawl_website(self) -> None:
        """Recursively crawl the website starting from base_url"""
        pages_to_crawl = [self.base_url]
        all_links = []

        # First, discover all pages and links
        while pages_to_crawl:
            current_page = pages_to_crawl.pop(0)
            links = self.crawl_page(current_page)
            all_links.extend(links)

            # Add same-domain pages to crawl list
            for link in links:
                if (self.is_same_domain(link['url']) and
                    link['url'] not in self.visited_urls and
                        link['url'] not in pages_to_crawl):
                    pages_to_crawl.append(link['url'])

        print(f"\n{Fore.CYAN}Found {len(all_links)} links to check")

        # Now check all links for errors
        if self.max_workers > 1:
            self._check_links_threaded(all_links)
        else:
            self._check_links_sequential(all_links)

    def _check_links_sequential(self, links: List[dict]) -> None:
        """Check links sequentially"""
        for i, link in enumerate(links, 1):
            print(
                f"\r{Fore.CYAN}Checking links: {i}/{len(links)}",
                end="",
                flush=True)
            broken_link = self.check_link(link)
            if broken_link:
                self.broken_links.append(broken_link)
        print()  # New line after progress

    def _check_links_threaded(self, links: List[dict]) -> None:
        """Check links using multiple threads"""
        with ThreadPoolExecutor(max_workers=self.max_workers) as executor:
            future_to_link = {
                executor.submit(
                    self.check_link,
                    link): link for link in links}

            completed = 0
            for future in as_completed(future_to_link):
                completed += 1
                print(
                    f"\r{Fore.CYAN}Checking links: {completed}/{len(links)}",
                    end="",
                    flush=True)

                broken_link = future.result()
                if broken_link:
                    self.broken_links.append(broken_link)
        print()  # New line after progress

    def display_results(self) -> None:
        """Display results in colorful console output"""
        if not self.broken_links:
            print(f"\n{Fore.GREEN}✓ No broken links found!")
            return

        print(f"\n{Fore.RED}Found {len(self.broken_links)} broken links:")
        print(f"{Fore.YELLOW}{'='*80}")

        for i, link in enumerate(self.broken_links, 1):
            error_type = link['error_type']
            error_code = link['error_code']
            print(f"\n{Fore.RED}{i}. Error {error_code} ({error_type})")
            print(f"   {Fore.CYAN}Source: {link['source_page']}")
            print(f"   {Fore.MAGENTA}Link: {link['link_url']}")
            print(f"   {Fore.WHITE}Text: '{link['anchor_text']}'")

    def save_to_csv(self, filename: str) -> None:
        """Save results to CSV file"""
        if not self.broken_links:
            print(f"{Fore.YELLOW}No broken links to save.")
            return

        with open(filename, 'w', newline='', encoding='utf-8') as csvfile:
            fieldnames = ['source_page', 'link_url', 'anchor_text',
                          'error_code', 'error_type']
            writer = csv.DictWriter(csvfile, fieldnames=fieldnames)

            writer.writeheader()
            for link in self.broken_links:
                writer.writerow(link)

        print(f"{Fore.GREEN}Results saved to {filename}")

    def save_pages_to_csv(self, filename: str) -> None:
        """Save all discovered pages to CSV file"""
        if not self.all_pages:
            print(f"{Fore.YELLOW}No pages to save.")
            return

        with open(filename, 'w', newline='', encoding='utf-8') as csvfile:
            fieldnames = ['url', 'title', 'status_code']
            writer = csv.DictWriter(csvfile, fieldnames=fieldnames)

            writer.writeheader()
            for page in self.all_pages:
                writer.writerow(page)

        print(f"{Fore.GREEN}Pages saved to {filename}")

    def generate_sitemap(self, filename: str) -> None:
        """Generate sitemap.xml file"""
        if not self.all_pages:
            print(f"{Fore.YELLOW}No pages to include in sitemap.")
            return

        sitemap_content = []
        sitemap_content.append('<?xml version="1.0" encoding="UTF-8"?>')
        sitemap_content.append(
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">')
        for page in self.all_pages:
            if page['status_code'] == 200:  # Only include successful pages
                sitemap_content.append('  <url>')
                sitemap_content.append(f'    <loc>{page["url"]}</loc>')
                lastmod = datetime.now().strftime("%Y-%m-%d")
                sitemap_content.append(f'    <lastmod>{lastmod}</lastmod>')
                sitemap_content.append('    <changefreq>weekly</changefreq>')
                sitemap_content.append('    <priority>0.5</priority>')
                sitemap_content.append('  </url>')
        sitemap_content.append('</urlset>')

        with open(filename, 'w', encoding='utf-8') as f:
            f.write('\n'.join(sitemap_content))

        print(f"{Fore.GREEN}Sitemap saved to {filename}")

    def generate_llms_txt(self, filename: str) -> None:
        """Generate llms.txt file"""
        if not self.all_pages:
            print(f"{Fore.YELLOW}No pages to include in llms.txt.")
            return

        llms_content = []
        llms_content.append("# LLMs.txt")
        timestamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        llms_content.append(f"# Generated on {timestamp}")
        llms_content.append(f"# Base URL: {self.base_url}")
        llms_content.append("")
        for page in self.all_pages:
            if page['status_code'] == 200:  # Only include successful pages
                title = page['title'] if page['title'] else 'Untitled'
                llms_content.append(f"## {title}")
                llms_content.append(f"URL: {page['url']}")
                llms_content.append("")

        with open(filename, 'w', encoding='utf-8') as f:
            f.write('\n'.join(llms_content))

        print(f"{Fore.GREEN}LLMs.txt saved to {filename}")


def parse_error_codes(error_codes_str: str) -> List[int]:
    """Parse comma-separated error codes string into list of integers"""
    try:
        return [int(code.strip()) for code in error_codes_str.split(',')]
    except ValueError:
        print(f"{Fore.RED}Error: Invalid error codes format. "
              f"Use comma-separated integers like '404,500'")
        sys.exit(1)


def main():
    parser = argparse.ArgumentParser(
        description="Find broken links (404, 500, etc.) on websites",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python list404.py https://example.com
  python list404.py https://example.com --error-codes 404,500,403
  python list404.py https://example.com --csv broken_links.csv --threads 5
  python list404.py https://example.com --pages-csv all_pages.csv
  python list404.py https://example.com --sitemap sitemap.xml
  python list404.py https://example.com --llms-txt llms.txt
  python list404.py https://example.com --check-text --delay 1.0
        """
    )

    parser.add_argument('url', help='Base URL to start crawling from')
    parser.add_argument(
        '--error-codes', '-e', default='404,500',
        help='Comma-separated HTTP error codes (default: 404,500)')
    parser.add_argument('--csv', '-c', help='Output broken links to CSV file')
    parser.add_argument(
        '--pages-csv',
        help='Output all discovered pages with titles to CSV file')
    parser.add_argument(
        '--sitemap',
        help='Generate sitemap.xml file with all valid pages')
    parser.add_argument(
        '--llms-txt',
        help='Generate llms.txt file with page information')
    parser.add_argument(
        '--threads',
        '-t',
        type=int,
        default=1,
        help='Number of threads for checking links (default: 1)')
    parser.add_argument(
        '--delay',
        '-d',
        type=float,
        default=0.0,
        help='Delay between requests in seconds (default: 0.0)')
    parser.add_argument(
        '--check-text',
        action='store_true',
        help='Also check for error codes in response text content')

    args = parser.parse_args()

    # Validate URL
    parsed_url = urlparse(args.url)
    if not parsed_url.scheme or not parsed_url.netloc:
        print(f"{Fore.RED}Error: Invalid URL format. "
              f"Please include http:// or https://")
        sys.exit(1)

    error_codes = parse_error_codes(args.error_codes)

    print(f"{Fore.CYAN}List404 - Broken Link Finder")
    print(f"{Fore.CYAN}{'='*40}")
    print(f"Base URL: {args.url}")
    print(f"Error codes: {error_codes}")
    print(f"Threads: {args.threads}")
    print(f"Delay: {args.delay}s")
    print(f"Check text: {args.check_text}")
    print()

    finder = Link404Finder(
        base_url=args.url,
        error_codes=error_codes,
        check_text=args.check_text,
        delay=args.delay,
        max_workers=args.threads
    )

    try:
        finder.crawl_website()
        finder.display_results()

        if args.csv:
            finder.save_to_csv(args.csv)

        if args.pages_csv:
            finder.save_pages_to_csv(args.pages_csv)

        if args.sitemap:
            finder.generate_sitemap(args.sitemap)

        if args.llms_txt:
            finder.generate_llms_txt(args.llms_txt)

    except KeyboardInterrupt:
        print(f"\n{Fore.YELLOW}Crawling interrupted by user.")
    except Exception as e:
        print(f"\n{Fore.RED}Error: {str(e)}")
        sys.exit(1)


if __name__ == "__main__":
    main()
