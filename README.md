# List404 - Broken Link Finder

A powerful CLI tool to recursively crawl websites and find broken links (404, 500, and other HTTP error codes). Features colorful console output, multithreading support, and CSV export capabilities.

## Features

- **Recursive website crawling** - Discovers and checks all links within the same domain
- **Multiple error code detection** - Check for 404, 500, or any custom HTTP error codes
- **Text-based error detection** - Optionally scan response content for error codes
- **Multithreaded processing** - Speed up link checking with configurable thread count
- **Rate limiting** - Add delays between requests to respect server limits
- **Colorful console output** - Easy-to-read results with color-coded status
- **CSV export** - Save results to CSV for further analysis
- **Comprehensive testing** - Full test suite with mock HTTP server

## Installation

1. Clone this repository:
```bash
git clone <repository-url>
cd list404
```

2. Install dependencies:
```bash
pip install -r requirements.txt
```

## Usage

### Basic Usage

Check a website for 404 and 500 errors:
```bash
python list404.py https://example.com
```

### Advanced Usage

#### Custom Error Codes
```bash
python list404.py https://example.com --error-codes 404,500,403,503
```

#### Multithreaded Scanning
```bash
python list404.py https://example.com --threads 5
```

#### Rate Limiting
```bash
python list404.py https://example.com --delay 1.0
```

#### Text Content Scanning
Check for error codes mentioned in page content (not just HTTP status):
```bash
python list404.py https://example.com --check-text
```

#### CSV Export - Broken Links
```bash
python list404.py https://example.com --csv broken_links.csv
```

#### CSV Export - All Pages with Titles
```bash
python list404.py https://example.com --pages-csv all_pages.csv
```

#### Generate Sitemap
```bash
python list404.py https://example.com --sitemap sitemap.xml
```

#### Generate LLMs.txt
```bash
python list404.py https://example.com --llms-txt llms.txt
```

#### Combined Options
```bash
python list404.py https://example.com \
  --error-codes 404,500,403 \
  --threads 3 \
  --delay 0.5 \
  --check-text \
  --csv broken_links.csv \
  --pages-csv all_pages.csv \
  --sitemap sitemap.xml \
  --llms-txt llms.txt
```

## Command Line Options

| Option | Short | Description | Default |
|--------|-------|-------------|---------|
| `url` | | Base URL to start crawling from | Required |
| `--error-codes` | `-e` | Comma-separated HTTP error codes to check | `404,500` |
| `--csv` | `-c` | Output broken links to CSV file | None |
| `--pages-csv` | | Output all discovered pages with titles to CSV file | None |
| `--sitemap` | | Generate sitemap.xml file with all valid pages | None |
| `--llms-txt` | | Generate llms.txt file with page information | None |
| `--threads` | `-t` | Number of threads for checking links | `1` |
| `--delay` | `-d` | Delay between requests in seconds | `0.0` |
| `--check-text` | | Also check for error codes in response text | `False` |

## Output Format

### Console Output
The tool provides colorful console output showing:
- **Blue**: Currently crawling page
- **Cyan**: Progress information
- **Red**: Found broken links with error codes
- **Green**: Success messages
- **Yellow**: Warnings

### CSV Output

#### Broken Links CSV (`--csv`)
When using `--csv`, broken link results are saved with the following columns:
- `source_page`: The page where the broken link was found
- `link_url`: The broken link URL
- `anchor_text`: The text of the link
- `error_code`: The HTTP error code or text-found error code
- `error_type`: Either "HTTP" or "TEXT"

#### Pages CSV (`--pages-csv`)
When using `--pages-csv`, all discovered pages are saved with the following columns:
- `url`: The page URL
- `title`: The page title (from `<title>` tag)
- `status_code`: The HTTP status code returned when accessing the page

### Sitemap Output (`--sitemap`)
Generates a standard XML sitemap format with:
- All successfully crawled pages (200 status code)
- Current date as last modification date
- Weekly change frequency
- 0.5 priority for all pages

### LLMs.txt Output (`--llms-txt`)
Generates a text file with:
- Header with generation timestamp and base URL
- List of all successfully crawled pages with titles and URLs
- Structured format for easy parsing by LLMs

## How It Works

1. **Discovery Phase**: Starting from the base URL, the tool recursively discovers all pages within the same domain
2. **Link Extraction**: On each page, all `<a href="...">` links are extracted
3. **Link Checking**: Each link is checked for HTTP status codes (and optionally text content)
4. **Results**: Broken links are collected and displayed with source context

## Development

### Running Tests

The project includes comprehensive tests with a mock HTTP server:

```bash
pytest test_list404.py -v
```

### Code Quality Checks

Before committing changes, run:

```bash
# Type checking
mypy .

# Linting
flake8 .

# Run all tests
pytest
```

## Technical Details

- **Language**: Python 3.7+
- **Dependencies**: requests, beautifulsoup4, colorama, pytest
- **Threading**: Uses `ThreadPoolExecutor` for concurrent link checking
- **HTTP**: Uses `requests.Session` with proper headers and timeouts
- **Parsing**: Uses BeautifulSoup4 for robust HTML parsing

## Performance Tips

1. **Use multithreading** for faster scanning of large sites:
   ```bash
   python list404.py https://example.com --threads 10
   ```

2. **Add delays** if the target server has rate limiting:
   ```bash
   python list404.py https://example.com --delay 1.0
   ```

3. **Focus on specific errors** to reduce processing time:
   ```bash
   python list404.py https://example.com --error-codes 404
   ```

## Limitations

- Only crawls within the same domain as the starting URL
- Does not handle JavaScript-rendered content
- Uses HEAD requests for efficiency, which some servers may not support
- Large sites may take considerable time to crawl completely

## Contributing

1. Write tests for new features
2. Follow the existing code style
3. Run the full test suite before submitting changes
4. Update this README for new command-line options

## License

This project is released under the MIT License.