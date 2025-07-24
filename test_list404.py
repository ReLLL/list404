#!/usr/bin/env python3
"""
Tests for List404 - Broken Link Finder
"""

import pytest
import threading
import time
from http.server import HTTPServer, BaseHTTPRequestHandler
import tempfile
import csv
import os
import xml.etree.ElementTree as ET
from unittest.mock import patch, Mock

from list404 import Link404Finder, parse_error_codes, main


class MockHTTPHandler(BaseHTTPRequestHandler):
    """Test HTTP server handler for testing various response codes"""

    def log_message(self, format, *args):
        """Suppress server logging during tests"""
        pass

    def do_GET(self):
        self.do_HEAD()

        # Return content based on path
        if self.path == '/':
            content = """
            <!DOCTYPE html>
            <html>
            <head><title>Test Site</title></head>
            <body>
                <h1>Test Site</h1>
                <a href="/page1">Page 1</a>
                <a href="/page2">Page 2</a>
                <a href="/404-link">Broken Link</a>
                <a href="/500-link">Server Error Link</a>
                <a href="/text-error">Text Error Page</a>
                <a href="https://external.com/link">External Link</a>
            </body>
            </html>
            """
        elif self.path == '/page1':
            content = """
            <!DOCTYPE html>
            <html>
            <head><title>Page 1</title></head>
            <body>
                <h1>Page 1</h1>
                <a href="/">Home</a>
                <a href="/nested-404">Nested Broken Link</a>
            </body>
            </html>
            """
        elif self.path == '/page2':
            content = """
            <!DOCTYPE html>
            <html>
            <head><title>Page 2</title></head>
            <body>
                <h1>Page 2</h1>
                <a href="/">Home</a>
            </body>
            </html>
            """
        elif self.path == '/text-error':
            content = """
            <!DOCTYPE html>
            <html>
            <head><title>Error Page</title></head>
            <body>
                <h1>Something went wrong</h1>
                <p>Error code: 404 - Page not found</p>
            </body>
            </html>
            """
        else:
            content = "<html><body><h1>Not Found</h1></body></html>"

        self.wfile.write(content.encode())

    def do_HEAD(self):
        # Return different status codes based on path
        if self.path == '/404-link' or self.path == '/nested-404':
            self.send_response(404)
        elif self.path == '/500-link':
            self.send_response(500)
        else:
            self.send_response(200)

        self.send_header('Content-type', 'text/html')
        self.end_headers()


class MockTestServer:
    """Test HTTP server context manager"""

    def __init__(self, port=0):
        self.port = port
        self.server = None
        self.thread = None

    def __enter__(self):
        self.server = HTTPServer(('localhost', self.port), MockHTTPHandler)
        self.port = self.server.server_port
        self.thread = threading.Thread(target=self.server.serve_forever)
        self.thread.daemon = True
        self.thread.start()
        time.sleep(0.1)  # Give server time to start
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        if self.server:
            self.server.shutdown()
            self.server.server_close()
        if self.thread:
            self.thread.join(timeout=1)

    @property
    def url(self):
        return f"http://localhost:{self.port}"


class TestLink404Finder:
    """Test cases for Link404Finder class"""

    def test_is_same_domain(self):
        """Test domain checking logic"""
        finder = Link404Finder("http://example.com", [404])

        assert finder.is_same_domain("http://example.com/page")
        assert finder.is_same_domain("https://example.com/page")
        assert not finder.is_same_domain("http://other.com/page")
        assert not finder.is_same_domain("http://subdomain.example.com/page")

    def test_extract_links(self):
        """Test link extraction from HTML"""
        finder = Link404Finder("http://example.com", [404])
        html = """
        <html>
        <body>
            <a href="/page1">Page 1</a>
            <a href="http://example.com/page2">Page 2</a>
            <a href="https://external.com/page">External</a>
            <a href="#fragment">Fragment</a>
        </body>
        </html>
        """

        links = finder.extract_links(html, "http://example.com/")

        assert len(links) == 4
        assert links[0]['url'] == "http://example.com/page1"
        assert links[0]['anchor_text'] == "Page 1"
        assert links[1]['url'] == "http://example.com/page2"
        assert links[2]['url'] == "https://external.com/page"
        assert links[3]['url'] == "http://example.com/#fragment"

    def test_crawl_with_test_server(self):
        """Test crawling with actual HTTP server"""
        with MockTestServer() as server:
            finder = Link404Finder(server.url, [404, 500])
            finder.crawl_website()

            # Should find broken links
            assert len(finder.broken_links) >= 2

            # Check for specific broken links
            link_urls = [link['link_url'] for link in finder.broken_links]
            assert f"{server.url}/404-link" in link_urls
            assert f"{server.url}/500-link" in link_urls
            assert f"{server.url}/nested-404" in link_urls

    def test_text_error_detection(self):
        """Test detection of error codes in response text"""
        with MockTestServer() as server:
            finder = Link404Finder(server.url, [404], check_text=True)
            finder.crawl_website()

            # Should find text-based error
            text_errors = [link for link in finder.broken_links
                           if link['error_type'] == 'TEXT']
            assert len(text_errors) > 0

            # Check that text error was found
            text_error_urls = [link['link_url'] for link in text_errors]
            assert f"{server.url}/text-error" in text_error_urls

    def test_multithreaded_crawling(self):
        """Test multithreaded link checking"""
        with MockTestServer() as server:
            finder = Link404Finder(server.url, [404, 500], max_workers=3)
            finder.crawl_website()

            # Should find same broken links as single-threaded
            assert len(finder.broken_links) >= 2
            link_urls = [link['link_url'] for link in finder.broken_links]
            assert f"{server.url}/404-link" in link_urls
            assert f"{server.url}/500-link" in link_urls

    def test_csv_output(self):
        """Test CSV file output"""
        with MockTestServer() as server:
            finder = Link404Finder(server.url, [404])
            finder.crawl_website()

            # Save to temporary CSV file
            with tempfile.NamedTemporaryFile(mode='w', suffix='.csv',
                                             delete=False) as f:
                csv_path = f.name

            try:
                finder.save_to_csv(csv_path)

                # Read and verify CSV content
                with open(csv_path, 'r', encoding='utf-8') as f:
                    reader = csv.DictReader(f)
                    rows = list(reader)

                assert len(rows) >= 1
                assert 'source_page' in rows[0]
                assert 'link_url' in rows[0]
                assert 'anchor_text' in rows[0]
                assert 'error_code' in rows[0]
                assert 'error_type' in rows[0]

            finally:
                os.unlink(csv_path)

    def test_pages_csv_output(self):
        """Test pages CSV file output"""
        with MockTestServer() as server:
            finder = Link404Finder(server.url, [404])
            finder.crawl_website()

            # Save to temporary CSV file
            with tempfile.NamedTemporaryFile(mode='w', suffix='.csv',
                                             delete=False) as f:
                csv_path = f.name

            try:
                finder.save_pages_to_csv(csv_path)

                # Read and verify CSV content
                with open(csv_path, 'r', encoding='utf-8') as f:
                    reader = csv.DictReader(f)
                    rows = list(reader)

                # Should have at least home, page1, page2
                assert len(rows) >= 3
                assert 'url' in rows[0]
                assert 'title' in rows[0]
                assert 'status_code' in rows[0]

                # Check specific content
                home_row = next((row for row in rows
                                 if row['url'] == server.url), None)
                assert home_row is not None
                assert home_row['title'] == 'Test Site'
                assert home_row['status_code'] == '200'

            finally:
                os.unlink(csv_path)

    def test_sitemap_generation(self):
        """Test sitemap.xml generation"""
        with MockTestServer() as server:
            finder = Link404Finder(server.url, [404])
            finder.crawl_website()

            # Save to temporary sitemap file
            with tempfile.NamedTemporaryFile(mode='w', suffix='.xml',
                                             delete=False) as f:
                sitemap_path = f.name

            try:
                finder.generate_sitemap(sitemap_path)

                # Parse and verify XML content
                tree = ET.parse(sitemap_path)
                root = tree.getroot()

                assert root.tag.endswith('urlset')

                ns = '{http://www.sitemaps.org/schemas/sitemap/0.9}'
                urls = root.findall(f'.//{ns}url')
                assert len(urls) >= 3  # Should have at least 3 valid pages

                # Check that URLs contain expected pages
                loc_elements = root.findall(f'.//{ns}loc')
                locations = [loc.text for loc in loc_elements]
                assert server.url in locations
                assert f"{server.url}/page1" in locations
                assert f"{server.url}/page2" in locations

            finally:
                os.unlink(sitemap_path)

    def test_llms_txt_generation(self):
        """Test llms.txt generation"""
        with MockTestServer() as server:
            finder = Link404Finder(server.url, [404])
            finder.crawl_website()

            # Save to temporary llms.txt file
            with tempfile.NamedTemporaryFile(mode='w', suffix='.txt',
                                             delete=False) as f:
                llms_path = f.name

            try:
                finder.generate_llms_txt(llms_path)

                # Read and verify content
                with open(llms_path, 'r', encoding='utf-8') as f:
                    content = f.read()

                assert '# LLMs.txt' in content
                assert f'# Base URL: {server.url}' in content
                assert '## Test Site' in content
                assert f'URL: {server.url}' in content
                assert '## Page 1' in content
                assert f'URL: {server.url}/page1' in content

            finally:
                os.unlink(llms_path)

    def test_delay_functionality(self):
        """Test request delay functionality"""
        with MockTestServer() as server:
            start_time = time.time()
            finder = Link404Finder(server.url, [404], delay=0.1)

            # Crawl a few pages with delay
            finder.crawl_page(server.url)
            finder.crawl_page(f"{server.url}/page1")

            elapsed = time.time() - start_time
            # Should take at least some time due to delays
            assert elapsed > 0.1


class TestUtilityFunctions:
    """Test utility functions"""

    def test_parse_error_codes_valid(self):
        """Test parsing valid error codes"""
        assert parse_error_codes("404") == [404]
        assert parse_error_codes("404,500") == [404, 500]
        assert parse_error_codes("404, 500, 403") == [404, 500, 403]

    def test_parse_error_codes_invalid(self):
        """Test parsing invalid error codes"""
        with pytest.raises(SystemExit):
            parse_error_codes("not_a_number")

        with pytest.raises(SystemExit):
            parse_error_codes("404,abc,500")


class TestCLIInterface:
    """Test CLI interface"""

    @patch('sys.argv', ['list404.py', 'http://example.com'])
    @patch('list404.Link404Finder')
    def test_basic_cli_args(self, mock_finder_class):
        """Test basic CLI argument parsing"""
        mock_finder = Mock()
        mock_finder_class.return_value = mock_finder

        main()

        # Verify finder was created with correct arguments
        mock_finder_class.assert_called_once_with(
            base_url='http://example.com',
            error_codes=[404, 500],
            check_text=False,
            delay=0.0,
            max_workers=1
        )

        # Verify methods were called
        mock_finder.crawl_website.assert_called_once()
        mock_finder.display_results.assert_called_once()

    @patch('sys.argv',
           ['list404.py',
            'http://example.com',
            '--error-codes',
            '404,403',
            '--threads',
            '5',
            '--delay',
            '1.0',
            '--check-text',
            '--csv',
            'output.csv'])
    @patch('list404.Link404Finder')
    def test_advanced_cli_args(self, mock_finder_class):
        """Test advanced CLI argument parsing"""
        mock_finder = Mock()
        mock_finder_class.return_value = mock_finder

        main()

        # Verify finder was created with correct arguments
        mock_finder_class.assert_called_once_with(
            base_url='http://example.com',
            error_codes=[404, 403],
            check_text=True,
            delay=1.0,
            max_workers=5
        )

        # Verify methods were called
        mock_finder.crawl_website.assert_called_once()
        mock_finder.display_results.assert_called_once()
        mock_finder.save_to_csv.assert_called_once_with('output.csv')

    @patch('sys.argv',
           ['list404.py',
            'http://example.com',
            '--pages-csv',
            'pages.csv',
            '--sitemap',
            'sitemap.xml',
            '--llms-txt',
            'llms.txt'])
    @patch('list404.Link404Finder')
    def test_new_export_options(self, mock_finder_class):
        """Test new export CLI argument parsing"""
        mock_finder = Mock()
        mock_finder_class.return_value = mock_finder

        main()

        # Verify finder was created with correct arguments
        mock_finder_class.assert_called_once_with(
            base_url='http://example.com',
            error_codes=[404, 500],
            check_text=False,
            delay=0.0,
            max_workers=1
        )

        # Verify methods were called
        mock_finder.crawl_website.assert_called_once()
        mock_finder.display_results.assert_called_once()
        mock_finder.save_pages_to_csv.assert_called_once_with(
            'pages.csv')
        mock_finder.generate_sitemap.assert_called_once_with(
            'sitemap.xml')
        mock_finder.generate_llms_txt.assert_called_once_with(
            'llms.txt')

    @patch('sys.argv', ['list404.py', 'invalid-url'])
    def test_invalid_url(self, capsys):
        """Test handling of invalid URL"""
        with pytest.raises(SystemExit):
            main()


class TestIntegration:
    """Integration tests"""

    def test_full_workflow(self):
        """Test complete workflow from start to finish"""
        with MockTestServer() as server:
            # Create temporary CSV file
            with tempfile.NamedTemporaryFile(mode='w', suffix='.csv',
                                             delete=False) as f:
                csv_path = f.name

            try:
                # Run complete workflow
                finder = Link404Finder(
                    base_url=server.url,
                    error_codes=[404, 500],
                    check_text=True,
                    delay=0.0,
                    max_workers=2
                )

                finder.crawl_website()
                finder.save_to_csv(csv_path)

                # Verify results
                assert len(finder.broken_links) >= 2
                assert len(finder.visited_urls) >= 3

                # Verify CSV was created and contains data
                with open(csv_path, 'r', encoding='utf-8') as f:
                    reader = csv.DictReader(f)
                    csv_rows = list(reader)

                assert len(csv_rows) >= 2

            finally:
                os.unlink(csv_path)

    def test_full_workflow_with_new_exports(self):
        """Test complete workflow including new export features"""
        with MockTestServer() as server:
            # Create temporary files
            with tempfile.NamedTemporaryFile(mode='w', suffix='.csv',
                                             delete=False) as f:
                csv_path = f.name
            with tempfile.NamedTemporaryFile(mode='w', suffix='.csv',
                                             delete=False) as f:
                pages_csv_path = f.name
            with tempfile.NamedTemporaryFile(mode='w', suffix='.xml',
                                             delete=False) as f:
                sitemap_path = f.name
            with tempfile.NamedTemporaryFile(mode='w', suffix='.txt',
                                             delete=False) as f:
                llms_path = f.name

            try:
                # Run complete workflow with all new features
                finder = Link404Finder(
                    base_url=server.url,
                    error_codes=[404, 500],
                    check_text=False,
                    delay=0.0,
                    max_workers=1
                )

                finder.crawl_website()
                finder.save_to_csv(csv_path)
                finder.save_pages_to_csv(pages_csv_path)
                finder.generate_sitemap(sitemap_path)
                finder.generate_llms_txt(llms_path)

                # Verify all results
                assert len(finder.broken_links) >= 2
                assert len(finder.all_pages) >= 3
                assert len(finder.visited_urls) >= 3

                # Verify broken links CSV was created
                with open(csv_path, 'r', encoding='utf-8') as f:
                    csv_rows = list(csv.DictReader(f))
                assert len(csv_rows) >= 2

                # Verify pages CSV was created
                with open(pages_csv_path, 'r', encoding='utf-8') as f:
                    pages_rows = list(csv.DictReader(f))
                assert len(pages_rows) >= 3

                # Verify sitemap was created
                tree = ET.parse(sitemap_path)
                root = tree.getroot()
                ns = '{http://www.sitemaps.org/schemas/sitemap/0.9}'
                urls = root.findall(f'.//{ns}url')
                assert len(urls) >= 3

                # Verify llms.txt was created
                with open(llms_path, 'r', encoding='utf-8') as f:
                    llms_content = f.read()
                assert '# LLMs.txt' in llms_content
                assert 'Test Site' in llms_content

            finally:
                paths = [csv_path, pages_csv_path, sitemap_path, llms_path]
                for path in paths:
                    if os.path.exists(path):
                        os.unlink(path)


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
