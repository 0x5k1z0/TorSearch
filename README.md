# Wrote README.md
<div align="center">
  <img src="https://www.torproject.org/static/images/home/svg/surveillance.svg" width="120" alt="TorSearch">
  # TorSearch
  **Dark Web Intelligence Search Engine**
  Search Tor hidden services across 16 search engines simultaneously with a professional PyQt6 dashboard.
  [![Python](https://img.shields.io/badge/Python-3.8%2B-3776AB?logo=python)](https://python.org)
  [![PyQt6](https://img.shields.io/badge/PyQt6-6.x-41CD52?logo=qt)](https://pypi.org/project/PyQt6/)
  [![License](https://img.shields.io/badge/License-MIT-yellow)](LICENSE)
  [![Platform](https://img.shields.io/badge/Platform-Kali%20Linux-blueviolet)](https://www.kali.org)
</div>
---
## Overview
TorSearch is a powerful dark web intelligence tool that connects to the Tor network and searches for .onion hidden services. It aggregates results from **16 search engines** concurrently, deduplicates results, and presents them in a modern cyber-themed GUI dashboard.
---
## Features
- **Multi-Engine Search** — Searches 16 Tor search engines concurrently (Ahmia, OnionLand, DarkSearchIO, Notevil, DarkSearchEngineer, Phobos, OnionSearchServer, Torgle, OnionSearchEngine, Tordex, Tor66, Tormax, Haystack, Multivac, EvoSearch, Deeplink)
- **Concurrent Execution** — All engines run in parallel via `ThreadPoolExecutor`; total time bounded by the slowest engine
- **Smart Deduplication** — Normalized URL comparison (protocol/case/trailing-slash agnostic); "Show Duplicates" toggle
- **Live Progress Tracking** — Filter results by title or URL in real-time
- **Result Persistence** — Auto-save results to organized text files in `results/`
- **Discord Webhook** — Send results to Discord with embed formatting and retry logic
- **One-Click Actions** — Copy URL, open in browser, copy all results
- **Dark Cyber UI** — Professional dark theme with glassmorphism cards, gradient accents, and smooth animations
- **Kali Linux Optimized** — Full SOCKS5 proxy support via Tor
---
## 16 Search Engines
| # | Engine | Type |
|---|--------|------|
| 1 | Ahmia | CSRF-protected HTML |
| 2 | OnionLand | HTML scrape |
| 3 | DarkSearchIO | JSON API |
| 4 | Notevil | HTML scrape |
| 5 | DarkSearchEngineer | POST form |
| 6 | Phobos | HTML scrape |
| 7 | OnionSearchServer | HTML scrape |
| 8 | Torgle | HTML scrape |
| 9 | OnionSearchEngine | HTML scrape |
| 10 | Tordex | HTML scrape |
| 11 | Tor66 | HTML scrape |
| 12 | Tormax | HTML scrape |
| 13 | Haystack | HTML scrape |
| 14 | Multivac | HTML scrape |
| 15 | EvoSearch | HTML scrape |
| 16 | Deeplink | HTML scrape |
---
## Quick Start
### Prerequisites
```bash
# Install Tor proxy
sudo apt-get update
sudo apt-get install -y tor
# Start Tor
sudo systemctl start tor
# or: sudo tor
```
### Installation
```bash
# Clone the repository
git clone https://github.com/HathemAhmed/TorSearch.git
cd TorSearch
# Run the setup script (creates venv, installs deps, launches GUI)
chmod +x run.sh
./run.sh
```
### Manual Installation
```bash
# Create virtual environment
python3 -m venv venv
source venv/bin/activate
# Install dependencies
pip install -r requirements.txt
# Run the GUI
python3 TorSearchGUI.py
```
### CLI Mode
```bash
python3 TorSearch.py <search_query>
```
---
## Usage
1. **Ensure Tor is running** on `127.0.0.1:9050`
2. **Launch the GUI** — `./run.sh` or `python3 TorSearchGUI.py`
3. **Enter a search query** (dork) in the search bar
4. **Click "Search Dark Web"** — all 16 engines are queried concurrently
5. **Browse results** — click a URL to open in browser, click 📋 to copy
6. **Filter results** — type in the filter box to search by title or URL
7. **Toggle duplicates** — use the "Dups" button to show/hide duplicate URLs
8. **Save results** — auto-saved to `results/` directory
9. **Discord integration** — configure webhook in Settings for automated reporting
### Example Queries
```
free
carding
market
forum
drugs
hacking
bitcoin
email
```
---
## Project Structure
```
TorSearch/
├── TorSearch.py         # CLI backend (Ahmia search engine)
├── TorSearchGUI.py      # PyQt6 GUI dashboard
├── requirements.txt     # Python dependencies
├── run.sh              # One-click launcher
├── README.md
├── results/             # Saved search results
└── venv/                # Virtual environment
```
---
## Settings
- **Auto-save** — automatically save results to file
- **Discord Webhook** — configure URL and avatar for Discord integration
- **Send Mode** — send all results or valid-only
- **Auto Send** — automatically send results to Discord after each search
---
## Dependencies
- `PyQt6` — GUI framework
- `requests` + `PySocks` — HTTP requests over Tor SOCKS5 proxy
- `beautifulsoup4` + `lxml` — HTML parsing
- `interruptingcow` — timeout decorator
---
## Author
**0x5k1z0**
> **Disclaimer:** This tool is intended for educational and authorized security research purposes only. Users are responsible for complying with applicable laws and regulations. The author is not responsible for any misuse.
---
## License
MITa
