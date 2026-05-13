#!/usr/bin/env python3
import os
import sys
import re
import io
import json
import time
import threading
from datetime import datetime
from pathlib import Path

from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QPushButton, QLabel, QLineEdit, QTextEdit, QListWidget, QListWidgetItem,
    QStackedWidget, QFrame, QScrollArea, QGridLayout, QSplitter,
    QMessageBox, QFileDialog, QSizePolicy, QSpacerItem, QToolTip,
    QProgressBar, QDialog, QAbstractItemView, QMenu
)
from PyQt6.QtCore import (
    Qt, QThread, pyqtSignal, QObject, QTimer, QPropertyAnimation,
    QEasingCurve, QRect, QPoint, pyqtProperty, QSize
)
from PyQt6.QtGui import (
    QFont, QColor, QPalette, QIcon, QPixmap, QPainter, QLinearGradient,
    QBrush, QFontDatabase, QAction, QCursor, QTextCursor, QShortcut,
    QKeySequence
)

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import TorSearch as backend

RESULTS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "results")
SETTINGS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "settings.json")


def normalize_url(url: str) -> str:
    if not url:
        return ''
    url = url.strip().rstrip('/')
    url = url.lower()
    for prefix in ('http://', 'https://'):
        if url.startswith(prefix):
            url = url[len(prefix):]
            break
    return url


class StreamRedirect(QObject):
    text_written = pyqtSignal(str)

    def __init__(self, original=None):
        super().__init__()
        self.original = original

    def write(self, text):
        if text.strip():
            self.text_written.emit(text)
        if self.original:
            self.original.write(text)

    def flush(self):
        if self.original:
            self.original.flush()


ONIONLAND_ONION = "onionlandsearcxxh5o4p7b6q5z3a5zvq5z3a5zvq5z3a5zvq5z3a5yd.onion"
DARKSEARCHIO_ONION = "darkzqtmbdeauwq5mzcmgeeuhet42fhfjj4p5wbak3ofx2yqgecoeqyd.onion"
NOTEVIL_ONION = "notevilugs2d6juvkm4nkfd635tynfmh2vshxzbpr5y4emczdufcubqd.onion"
DARKSEARCHENGINER_ONION = "l4rsciqnpzdndt2llgjx3luvnxip7vbyj6k6nmdy4xs77tx6gkd24ead.onion"
PHOBOS_ONION = "phobosxilamwcg75xt22id7aywkzol6q6rfl2flipcqoc4e4ahima5id.onion"
ONIONSEARCHSERVER_ONION = "3fzh7yuupdfyjhwt3ugzqqof6ulbcl27ecev33knxe3u7goi3vfn2qqd.onion"
TORGLE_ONION = "no6m4wzdexe3auiupv2zwif7rm6qwxcyhslkcnzisxgeiw6pvjsgafad.onion"
ONIONSEARCHENGINE_ONION = "37djtvjcpiprohcrlyvlhfil45kdlfizsyvilqskgvdrafn5mocz4cid.onion"
TORDEX_ONION = "tordexu73joywapk2txdr54jed4imqledpcvcuf75qsas2gwdgksvnyd.onion"
TOR66_ONION = "tor66sewebgixwhcqfnp5inzp5x5uohhdy3kvtnyfxc2e5mxiuh34iid.onion"
TORMAX_ONION = "tormaxunodsbvtgo.onion"
HAYSTACK_ONION = "haystak5njsmn2hqkewecpaxetahtwhsbsa64jom2k22z5afxhnpxfid.onion"
MULTIVAC_ONION = "multivacigqzqqon.onion"
EVOSEARCH_ONION = "evo7no6twwwrm63c.onion"
DEEPLINK_ONION = "deeplinkdeatbml7.onion"


class SearchWorker(QObject):
    finished = pyqtSignal(list)
    result_ready = pyqtSignal(dict)
    log = pyqtSignal(str)
    progress = pyqtSignal(int, int)
    error = pyqtSignal(str)

    def __init__(self, query, verify=False):
        super().__init__()
        self.query = query
        self.verify = verify
        self._seen_urls = set()
        self._verify_cache = {}
        self._rate_limiter = {}

    def _check_proxy(self):
        import requests as req
        try:
            req.Session().get(url="http://127.0.0.1:9050", timeout=5)
            return True
        except req.exceptions.ConnectionError:
            return False

    def _make_session(self):
        import requests
        s = requests.Session()
        s.proxies = backend.PROXIES
        s.headers.update(backend.HEADERS)
        return s

    def _add_result(self, results, title, url, date, source):
        if not url:
            return
        url_norm = normalize_url(url)
        if not url_norm or url_norm in self._seen_urls:
            return
        self._seen_urls.add(url_norm)
        url_clean = url.strip().rstrip('/')
        result = {
            'title': title,
            'url': url_clean,
            'date': date,
            'index': len(results),
            'source': source,
            'status': 'UNCHECKED',
            'response_time': None,
            'last_checked': None,
            'timestamp': datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        }
        results.append(result)

    def _parse_html_results(self, soup, result_selectors, title_fn, url_fn, date_fn):
        items = []
        for sel in result_selectors:
            tag, cls = sel
            items = soup.find_all(tag, class_=cls)
            if items:
                break
        return items

    def _search_engine(self, results, session, name, onion, search_path, result_selectors, title_fn, url_fn, date_fn, post_data=None, csrf_url=None):
        self.log.emit(f"[*] Searching {name}...")
        try:
            if csrf_url:
                resp = session.get(csrf_url, timeout=10)
                match = re.search(r'name="([a-f0-9]+)"\s+value="([a-f0-9]+)"', resp.text)
                if match:
                    token = f"{match.group(1)}={match.group(2)}"
                    search_path = search_path.replace("{token}", token)

            url = search_path.replace("{query}", self.query)
            full_url = f"http://{onion}{url}"

            if post_data:
                resp = session.post(full_url, data=post_data, timeout=10)
            else:
                resp = session.get(full_url, timeout=10)

        except Exception as e:
            self.log.emit(f"[!] {name} connection failed: {str(e)[:60]}")
            return

        from bs4 import BeautifulSoup
        try:
            soup = BeautifulSoup(resp.content.decode(), "lxml")
        except Exception:
            self.log.emit(f"[!] {name} parse failed")
            return

        items = []
        for sel in result_selectors:
            if isinstance(sel, tuple):
                tag, cls = sel
                items = soup.find_all(tag, class_=cls) if cls else soup.find_all(tag)
            else:
                items = soup.select(sel)
            if items:
                break

        self.log.emit(f"[+] {name}: {len(items)} raw results")

        for item in items:
            try:
                title = title_fn(item)
                url = url_fn(item)
                date = date_fn(item)
                if url:
                    self._add_result(results, title, url, date, name)
            except Exception:
                continue

    def _search_ahmia(self, results, session):
        def title_fn(item):
            h4 = item.find('h4')
            return h4.text.strip() if h4 and h4.text.strip() else 'No Title'
        def url_fn(item):
            cite = item.find('cite')
            return cite.text.strip() if cite else ''
        def date_fn(item):
            ls = item.find('span', class_='lastSeen')
            return ls.text.strip() if ls else ''
        self._search_engine(results, session, "Ahmia", backend.AHMIA_ONION,
            "/search/?q={query}&{token}",
            [('li', 'result')], title_fn, url_fn, date_fn,
            csrf_url=f"http://{backend.AHMIA_ONION}/")

    def _search_onionland(self, results, session):
        def title_fn(item):
            a = item.find('a')
            return a.get_text(strip=True) if a else 'No Title'
        def url_fn(item):
            a = item.find('a')
            href = a.get('href', '') if a else ''
            cite = item.find('cite')
            return cite.get_text(strip=True) if cite else href
        def date_fn(item):
            el = item.find('span', class_='lastSeen') or item.find('time') or item.find('small')
            return el.get_text(strip=True) if el is not None else ''
        self._search_engine(results, session, "OnionLand", ONIONLAND_ONION,
            "/search?query={query}",
            [('div', 'result'), ('li', 'result')], title_fn, url_fn, date_fn)

    def _search_darksearchio(self, results, session):
        self.log.emit("[*] Searching DarkSearchIO...")
        try:
            url = f"http://{DARKSEARCHIO_ONION}/api/search?query={self.query}"
            resp = session.get(url, timeout=10)
        except Exception:
            self.log.emit("[!] DarkSearchIO connection failed")
            return
        try:
            data = resp.json()
            items = data.get('data', data.get('results', data.get('items', [])))
            self.log.emit(f"[+] DarkSearchIO: {len(items)} raw results")
            for item in items:
                title = item.get('title', item.get('name', 'No Title'))
                url = item.get('url', item.get('link', item.get('href', '')))
                date = item.get('published', item.get('date', item.get('lastSeen', '')))
                if url:
                    self._add_result(results, title, url, date, "darksearchio")
        except Exception:
            self.log.emit("[!] DarkSearchIO parse failed")

    def _search_notevil(self, results, session):
        def title_fn(item):
            a = item.find('a')
            return a.get_text(strip=True) if a else 'No Title'
        def url_fn(item):
            a = item.find('a')
            return a.get('href', '') if a else ''
        def date_fn(item):
            return ''
        self._search_engine(results, session, "Notevil", NOTEVIL_ONION,
            "/index.php?q={query}",
            [('div', 'result'), ('li', 'result')], title_fn, url_fn, date_fn)

    def _search_darksearchenginer(self, results, session):
        self.log.emit("[*] Searching DarkSearchEngineer...")
        try:
            url = f"http://{DARKSEARCHENGINER_ONION}/"
            resp = session.post(url, data={'search[keyword]': self.query, 'page': '1'}, timeout=10)
        except Exception:
            self.log.emit("[!] DarkSearchEngineer connection failed")
            return
        from bs4 import BeautifulSoup
        try:
            soup = BeautifulSoup(resp.content.decode(), "lxml")
        except Exception:
            self.log.emit("[!] DarkSearchEngineer parse failed")
            return
        items = soup.find_all('div', class_='result') or soup.find_all('li', class_='result') or soup.select('.search-result')
        self.log.emit(f"[+] DarkSearchEngineer: {len(items)} raw results")
        for item in items:
            a = item.find('a')
            if not a: continue
            title = a.get_text(strip=True) or 'No Title'
            href = a.get('href', '')
            cite = item.find('cite')
            url = cite.get_text(strip=True) if cite else href
            date_el = item.find('span', class_='date') or item.find('time')
            date = date_el.get_text(strip=True) if date_el else ''
            self._add_result(results, title, url, date, "darksearchenginer")

    def _search_phobos(self, results, session):
        def title_fn(item):
            a = item.find('a')
            return a.get_text(strip=True) if a else 'No Title'
        def url_fn(item):
            a = item.find('a')
            href = a.get('href', '') if a else ''
            cite = item.find('cite')
            return cite.get_text(strip=True) if cite else href
        def date_fn(item):
            el = item.find('span', class_='date') or item.find('time')
            return el.get_text(strip=True) if el else ''
        self._search_engine(results, session, "Phobos", PHOBOS_ONION,
            "/search?query={query}",
            [('div', 'result'), ('li', 'result')], title_fn, url_fn, date_fn)

    def _search_onionsearchserver(self, results, session):
        def title_fn(item):
            a = item.find('a')
            return a.get_text(strip=True) if a else 'No Title'
        def url_fn(item):
            a = item.find('a')
            return a.get('href', '') if a else ''
        def date_fn(item):
            return ''
        self._search_engine(results, session, "OnionSearchServer", ONIONSEARCHSERVER_ONION,
            "/oss/?q={query}",
            [('div', 'result'), ('li', 'result'), '.result'], title_fn, url_fn, date_fn)

    def _search_torgle(self, results, session):
        def title_fn(item):
            a = item.find('a')
            return a.get_text(strip=True) if a else 'No Title'
        def url_fn(item):
            a = item.find('a')
            return a.get('href', '') if a else ''
        def date_fn(item):
            return ''
        self._search_engine(results, session, "Torgle", TORGLE_ONION,
            "/search.php?term={query}",
            [('div', 'result'), ('li', 'result')], title_fn, url_fn, date_fn)

    def _search_onionsearchengine(self, results, session):
        def title_fn(item):
            a = item.find('a')
            return a.get_text(strip=True) if a else 'No Title'
        def url_fn(item):
            a = item.find('a')
            return a.get('href', '') if a else ''
        def date_fn(item):
            return ''
        self._search_engine(results, session, "OnionSearchEngine", ONIONSEARCHENGINE_ONION,
            "/search.php?search={query}&submit=Search&page=1",
            [('div', 'result'), ('li', 'result')], title_fn, url_fn, date_fn)

    def _search_tordex(self, results, session):
        def title_fn(item):
            a = item.find('a')
            return a.get_text(strip=True) if a else 'No Title'
        def url_fn(item):
            a = item.find('a')
            href = a.get('href', '') if a else ''
            cite = item.find('cite')
            return cite.get_text(strip=True) if cite else href
        def date_fn(item):
            el = item.find('span', class_='date') or item.find('time') or item.find('small')
            return el.get_text(strip=True) if el else ''
        self._search_engine(results, session, "Tordex", TORDEX_ONION,
            "/search?query={query}",
            [('div', 'result'), ('li', 'result')], title_fn, url_fn, date_fn)

    def _search_tor66(self, results, session):
        def title_fn(item):
            a = item.find('a')
            return a.get_text(strip=True) if a else 'No Title'
        def url_fn(item):
            a = item.find('a')
            return a.get('href', '') if a else ''
        def date_fn(item):
            el = item.find('span', class_='date') or item.find('time')
            return el.get_text(strip=True) if el else ''
        self._search_engine(results, session, "Tor66", TOR66_ONION,
            "/search?q={query}&sorttype=rel&page=1",
            [('div', 'result'), ('li', 'result')], title_fn, url_fn, date_fn)

    def _search_tormax(self, results, session):
        def title_fn(item):
            a = item.find('a')
            return a.get_text(strip=True) if a else 'No Title'
        def url_fn(item):
            a = item.find('a')
            return a.get('href', '') if a else ''
        def date_fn(item):
            return ''
        self._search_engine(results, session, "Tormax", TORMAX_ONION,
            "/search?q={query}",
            [('div', 'result'), ('li', 'result')], title_fn, url_fn, date_fn)

    def _search_haystack(self, results, session):
        def title_fn(item):
            a = item.find('a')
            return a.get_text(strip=True) if a else 'No Title'
        def url_fn(item):
            a = item.find('a')
            return a.get('href', '') if a else ''
        def date_fn(item):
            el = item.find('span', class_='date') or item.find('time')
            return el.get_text(strip=True) if el else ''
        self._search_engine(results, session, "Haystack", HAYSTACK_ONION,
            "/?q={query}&offset=0",
            [('div', 'result'), ('li', 'result'), '.result'], title_fn, url_fn, date_fn)

    def _search_multivac(self, results, session):
        def title_fn(item):
            a = item.find('a')
            return a.get_text(strip=True) if a else 'No Title'
        def url_fn(item):
            a = item.find('a')
            return a.get('href', '') if a else ''
        def date_fn(item):
            return ''
        self._search_engine(results, session, "Multivac", MULTIVAC_ONION,
            "/?q={query}&page=1",
            [('div', 'result'), ('li', 'result')], title_fn, url_fn, date_fn)

    def _search_evosearch(self, results, session):
        def title_fn(item):
            a = item.find('a')
            return a.get_text(strip=True) if a else 'No Title'
        def url_fn(item):
            a = item.find('a')
            return a.get('href', '') if a else ''
        def date_fn(item):
            return ''
        self._search_engine(results, session, "EvoSearch", EVOSEARCH_ONION,
            "/evo/search.php?query={query}&start=0&search=1&type=and&mark=bold+text&results=50",
            [('div', 'result'), ('li', 'result')], title_fn, url_fn, date_fn)

    def _search_deeplink(self, results, session):
        def title_fn(item):
            a = item.find('a')
            return a.get_text(strip=True) if a else 'No Title'
        def url_fn(item):
            a = item.find('a')
            return a.get('href', '') if a else ''
        def date_fn(item):
            return ''
        self._search_engine(results, session, "Deeplink", DEEPLINK_ONION,
            "/?search={query}&type=verified",
            [('div', 'result'), ('li', 'result')], title_fn, url_fn, date_fn)

    ENGINE_MAP = [
        _search_ahmia,
        _search_onionland,
        _search_darksearchio,
        _search_notevil,
        _search_darksearchenginer,
        _search_phobos,
        _search_onionsearchserver,
        _search_torgle,
        _search_onionsearchengine,
        _search_tordex,
        _search_tor66,
        _search_tormax,
        _search_haystack,
        _search_multivac,
        _search_evosearch,
        _search_deeplink,
    ]

    def run(self):
        from concurrent.futures import ThreadPoolExecutor, as_completed
        try:
            self.log.emit(f"[*] Starting search across {len(self.ENGINE_MAP)} engines for: {self.query}")
            self.log.emit("[*] Checking Tor proxy...")

            if not self._check_proxy():
                self.log.emit("[!] Tor proxy is NOT running")
                self.error.emit("Tor proxy is not running. Please start Tor and try again.")
                self.finished.emit([])
                return

            self.log.emit("[+] Tor proxy is running")

            all_results = []
            seen = set()

            def run_engine(search_fn):
                local_results = []
                try:
                    session = self._make_session()
                    search_fn(self, local_results, session)
                    session.close()
                except Exception as e:
                    name = getattr(search_fn, '__name__', 'unknown').replace('_search_', '')
                    self.log.emit(f"[!] {name}: error - {str(e)[:60]}")
                return local_results

            with ThreadPoolExecutor(max_workers=8) as ex:
                futures = [ex.submit(run_engine, fn) for fn in self.ENGINE_MAP]
                for f in as_completed(futures):
                    engine_results = f.result()
                    for r in engine_results:
                        url_norm = normalize_url(r.get('url', ''))
                        if url_norm and url_norm not in seen:
                            seen.add(url_norm)
                            all_results.append(r)

            if not all_results:
                self.log.emit("[!] No results found from any engine")
                self.finished.emit([])
                return

            self.log.emit(f"[+] Total unique results across all engines: {len(all_results)}")

            if self.verify:
                self._verify_results(all_results)

            for r in all_results:
                self.result_ready.emit(r)

            self.log.emit(f"[+] Search complete: {len(all_results)} results from {len(self.ENGINE_MAP)} engines")
            self.finished.emit(all_results)

        except Exception as e:
            self.log.emit(f"[!] Error: {str(e)}")
            self.error.emit(str(e))
            self.finished.emit([])


class GlassCard(QFrame):
    def __init__(self, title="", parent=None):
        super().__init__(parent)
        self.setObjectName("glassCard")
        self.layout = QVBoxLayout(self)
        self.layout.setContentsMargins(18, 14, 18, 14)
        self.layout.setSpacing(8)

        if title:
            self.title_label = QLabel(title)
            self.title_label.setObjectName("cardTitle")
            self.layout.addWidget(self.title_label)


class StatCard(QFrame):
    def __init__(self, icon_text, value, label, color="#00d4ff", parent=None):
        super().__init__(parent)
        self.setObjectName("statCard")
        self.setMinimumHeight(110)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(4)

        icon_label = QLabel(icon_text)
        icon_label.setObjectName("statIcon")
        icon_label.setStyleSheet(f"color: {color}; font-size: 22px;")

        self.value_label = QLabel(str(value))
        self.value_label.setObjectName("statValue")
        self.value_label.setStyleSheet(f"color: {color};")

        label_w = QLabel(label)
        label_w.setObjectName("statLabel")

        layout.addWidget(icon_label)
        layout.addWidget(self.value_label)
        layout.addWidget(label_w)

    def update_value(self, value):
        self.value_label.setText(str(value))


class CyberButton(QPushButton):
    def __init__(self, text, icon="", color="#00d4ff", parent=None):
        super().__init__(text, parent)
        self.setObjectName("cyberButton")
        self.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        if icon:
            self.setText(f" {icon}  {text}")


class CyberLineEdit(QLineEdit):
    def __init__(self, placeholder="", parent=None):
        super().__init__(parent)
        self.setObjectName("cyberInput")
        self.setPlaceholderText(placeholder)


class CyberTextEdit(QTextEdit):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("cyberTextEdit")
        self.setReadOnly(True)


class AnimatedToggle(QPushButton):
    def __init__(self, label="", parent=None):
        super().__init__(parent)
        self._checked = False
        self.setObjectName("toggleBtn")
        self.setCheckable(True)
        self.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.setText(label)
        self.toggled.connect(self._on_toggle)

    def _on_toggle(self, checked):
        self._checked = checked


class ResultSummaryCard(QFrame):
    def __init__(self, icon, value, label, color="#00d4ff", accent_color="rgba(0, 212, 255, 0.08)", parent=None):
        super().__init__(parent)
        self.setObjectName("resultSummaryCard")
        self.setStyleSheet(f"""
            #resultSummaryCard {{
                background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
                    stop:0 rgba(15, 23, 42, 0.85), stop:1 rgba(10, 18, 36, 0.85));
                border: 1px solid {color}22;
                border-radius: 14px;
                border-left: 3px solid {color};
            }}
            #resultSummaryCard:hover {{
                border-color: {color}44;
                background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
                    stop:0 rgba(15, 23, 42, 0.95), stop:1 rgba(10, 18, 36, 0.95));
            }}
        """)
        self.setMinimumHeight(90)
        l = QVBoxLayout(self)
        l.setContentsMargins(16, 12, 16, 12)
        l.setSpacing(2)

        top = QHBoxLayout()
        top.setSpacing(10)
        ic = QLabel(icon)
        ic.setStyleSheet(f"font-size: 20px; color: {color};")
        top.addWidget(ic)
        self.val = QLabel(str(value))
        self.val.setStyleSheet(f"font-size: 26px; font-weight: 700; color: {color};")
        top.addWidget(self.val)
        top.addStretch()
        l.addLayout(top)

        lb = QLabel(label)
        lb.setStyleSheet("font-size: 11px; color: #64748b; text-transform: uppercase; letter-spacing: 1px; font-weight: 500;")
        l.addWidget(lb)

    def set_value(self, v):
        self.val.setText(str(v))


class ResultItemWidget(QFrame):
    def __init__(self, result_data, index, total, parent=None):
        super().__init__(parent)
        self.result_data = result_data
        self.index = index
        is_odd = (index % 2) == 1

        status = result_data.get('status', 'UNCHECKED')
        resp_time = result_data.get('response_time')
        last_checked = result_data.get('last_checked')
        source = result_data.get('source', '')
        url = result_data.get('url', '')
        title = result_data.get('title', 'No Title')

        if status == 'LIVE':
            dot_color = "#22c55e"
            badge_color = "#22c55e"
            badge_bg = "rgba(34, 197, 94, 0.12)"
            status_icon = "\u25CF"
        elif status == 'DEAD':
            dot_color = "#ef4444"
            badge_color = "#ef4444"
            badge_bg = "rgba(239, 68, 68, 0.12)"
            status_icon = "\u25CF"
        elif status == 'CHECKING':
            dot_color = "#f59e0b"
            badge_color = "#f59e0b"
            badge_bg = "rgba(245, 158, 11, 0.12)"
            status_icon = "\u25CF"
        else:
            dot_color = "#6b7280"
            badge_color = "#6b7280"
            badge_bg = "rgba(107, 114, 128, 0.08)"
            status_icon = "\u25CB"

        self.setObjectName("resultItem")

        border_color = f"rgba(34, 197, 94, 0.15)" if status == "LIVE" else "rgba(0, 212, 255, 0.06)"
        glow = ""
        if status == "LIVE":
            glow = "box-shadow: 0 0 8px rgba(34, 197, 94, 0.08);"

        bg_base = "rgba(12, 20, 38, 0.5)" if is_odd else "rgba(15, 23, 42, 0.5)"
        bg_hover = "rgba(12, 20, 42, 0.8)" if is_odd else "rgba(15, 25, 48, 0.8)"

        self.setStyleSheet(f"""
            #resultItem {{
                background: {bg_base};
                border: 1px solid {border_color};
                border-radius: 12px;
                {glow}
            }}
            #resultItem:hover {{
                background: {bg_hover};
                border: 1px solid rgba(0, 212, 255, 0.18);
            }}
        """)

        l = QVBoxLayout(self)
        l.setContentsMargins(14, 12, 14, 12)
        l.setSpacing(6)

        row1 = QHBoxLayout()
        row1.setSpacing(8)

        idx_frame = QFrame()
        idx_frame.setFixedSize(28, 28)
        idx_frame.setStyleSheet(f"""
            background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
                stop:0 rgba(0, 212, 255, 0.15), stop:1 rgba(0, 212, 255, 0.05));
            border: 1px solid rgba(0, 212, 255, 0.2);
            border-radius: 7px;
        """)
        idx_l = QHBoxLayout(idx_frame)
        idx_l.setContentsMargins(0, 0, 0, 0)
        idx_l.setAlignment(Qt.AlignmentFlag.AlignCenter)
        idx_n = QLabel(f"{index + 1}")
        idx_n.setStyleSheet("font-size: 11px; font-weight: 700; color: #00d4ff; background: transparent; border: none;")
        idx_l.addWidget(idx_n)
        row1.addWidget(idx_frame)

        badge = QFrame()
        badge.setFixedHeight(22)
        badge.setStyleSheet(f"""
            background: {badge_bg};
            border: 1px solid {badge_color}44;
            border-radius: 11px;
            padding: 0px 8px;
        """)
        b_l = QHBoxLayout(badge)
        b_l.setContentsMargins(6, 0, 8, 0)
        b_l.setSpacing(4)
        b_dot = QLabel(status_icon)
        b_dot.setStyleSheet(f"color: {badge_color}; font-size: 10px; background: transparent; border: none;")
        b_l.addWidget(b_dot)
        b_t = QLabel(status)
        b_t.setStyleSheet(f"font-size: 9px; font-weight: 700; color: {badge_color}; letter-spacing: 1px; background: transparent; border: none;")
        b_l.addWidget(b_t)
        row1.addWidget(badge)

        if resp_time is not None:
            rt = QLabel(f"{resp_time}s")
            rt.setStyleSheet("font-size: 10px; color: #64748b; font-family: 'Courier New', monospace; background: transparent; border: none;")
            row1.addWidget(rt)

        if source:
            src = QLabel(source.upper())
            src.setStyleSheet("font-size: 8px; font-weight: 600; color: #475569; letter-spacing: 1px; background: transparent; border: none; padding: 0 2px;")
            row1.addWidget(src)

        title_l = QLabel(title)
        title_l.setStyleSheet("""
            font-size: 13px; font-weight: 600; color: #f1f5f9;
            background: transparent; border: none; padding: 0;
        """)
        title_l.setWordWrap(True)
        row1.addWidget(title_l, 1)

        l.addLayout(row1)

        url_frame = QFrame()
        url_frame.setObjectName("urlFrame")
        url_frame.setStyleSheet(f"""
            #urlFrame {{
                background: rgba(0, 0, 0, 0.2);
                border: 1px solid rgba(34, 197, 94, 0.10);
                border-radius: 8px;
                padding: 0px;
            }}
        """)
        url_layout = QHBoxLayout(url_frame)
        url_layout.setContentsMargins(10, 6, 10, 6)
        url_layout.setSpacing(8)

        self.url_input = QLineEdit(url)
        self.url_input.setReadOnly(True)
        self.url_input.setObjectName("urlField")
        self.url_input.setStyleSheet("""
            #urlField {
                background: transparent;
                border: none;
                font-size: 12px;
                color: #22c55e;
                font-family: "Courier New", "Ubuntu Mono", monospace;
                padding: 2px 0;
                selection-background-color: rgba(0, 212, 255, 0.25);
            }
            #urlField:focus {
                outline: none;
            }
        """)
        self.url_input.setToolTip(url)
        self.url_input.setCursor(QCursor(Qt.CursorShape.IBeamCursor))
        self.url_input.setPlaceholderText("")
        self.url_input.home(False)
        url_layout.addWidget(self.url_input, 1)

        open_btn = QPushButton("\U0001F517")
        open_btn.setFixedSize(30, 30)
        open_btn.setToolTip("Open in browser")
        open_btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        open_btn.setStyleSheet("""
            QPushButton {
                background: rgba(34, 197, 94, 0.08);
                border: 1px solid rgba(34, 197, 94, 0.15);
                border-radius: 7px;
                font-size: 14px;
            }
            QPushButton:hover {
                background: rgba(34, 197, 94, 0.18);
                border-color: rgba(34, 197, 94, 0.3);
            }
        """)
        open_btn.clicked.connect(self._open_url)
        url_layout.addWidget(open_btn)

        copy_btn = QPushButton("\U0001F4CB")
        copy_btn.setFixedSize(30, 30)
        copy_btn.setToolTip("Copy URL")
        copy_btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        copy_btn.setStyleSheet("""
            QPushButton {
                background: rgba(0, 212, 255, 0.08);
                border: 1px solid rgba(0, 212, 255, 0.12);
                border-radius: 7px;
                font-size: 14px;
            }
            QPushButton:hover {
                background: rgba(0, 212, 255, 0.18);
                border-color: rgba(0, 212, 255, 0.3);
            }
        """)
        copy_btn.clicked.connect(self._copy_url)
        url_layout.addWidget(copy_btn)

        l.addWidget(url_frame)

        meta_row = QHBoxLayout()
        meta_row.setSpacing(12)
        meta_row.setContentsMargins(2, 0, 2, 0)

        if last_checked:
            lc = QLabel(f"\u23F1  {last_checked}")
            lc.setStyleSheet("font-size: 10px; color: #475569; background: transparent; border: none;")
            meta_row.addWidget(lc)

        if result_data.get('date'):
            dl = QLabel(f"\U0001F552  {result_data['date']}")
            dl.setStyleSheet("font-size: 10px; color: #475569; background: transparent; border: none;")
            meta_row.addWidget(dl)

        meta_row.addStretch()
        l.addLayout(meta_row)

    def _copy_url(self):
        cb = QApplication.clipboard()
        url = self.result_data.get('url', '')
        cb.setText(url)
        self._flash_copied()

    def _open_url(self):
        url = self.result_data.get('url', '')
        if url:
            import subprocess
            subprocess.Popen(['xdg-open', url])

    def _flash_copied(self):
        old = self.styleSheet()
        self.setStyleSheet(f"""
            #resultItem {{
                background: rgba(34, 197, 94, 0.08);
                border: 1px solid #22c55e;
                border-radius: 12px;
            }}
        """)
        QTimer.singleShot(1200, lambda: self.setStyleSheet(old))


class ResultsSaver:
    def __init__(self):
        Path(RESULTS_DIR).mkdir(parents=True, exist_ok=True)

    def save_results(self, dork, results):
        if not results:
            return None

        safe_dork = re.sub(r'[^\w\-_]', '_', dork)[:50]
        base_name = f"TorSearch_{safe_dork}"
        filepath = os.path.join(RESULTS_DIR, f"{base_name}.txt")

        if os.path.exists(filepath):
            counter = 1
            while os.path.exists(os.path.join(RESULTS_DIR, f"{base_name}_{counter}.txt")):
                counter += 1
            filepath = os.path.join(RESULTS_DIR, f"{base_name}_{counter}.txt")

        with open(filepath, 'w', encoding='utf-8') as f:
            f.write("=" * 60 + "\n")
            f.write(f"  TorSearch - Dark Web Search Results\n")
            f.write(f"  Dork        : {dork}\n")
            f.write(f"  Date        : {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
            f.write(f"  Total Items : {len(results)}\n")
            f.write("=" * 60 + "\n\n")

            seen = set()
            written = 0
            for r in results:
                url = r.get('url', '')
                url_norm = normalize_url(url)
                if not url_norm or url_norm in seen:
                    continue
                seen.add(url_norm)
                written += 1
                f.write(f"Title : {r.get('title', 'No Title')}\n")
                f.write(f"URL   : {url}\n")
                if r.get('date'):
                    f.write(f"Date  : {r['date']}\n")
                f.write("-" * 40 + "\n")

        return filepath


class DiscordWebhook:
    EMBED_TITLE_MAX = 256
    EMBED_DESC_MAX = 4096
    FIELD_NAME_MAX = 256
    FIELD_VALUE_MAX = 1024
    FOOTER_TEXT_MAX = 2048
    MAX_FIELDS = 25
    COLOR = 5763719

    def __init__(self, url="", avatar_url=""):
        self.url = url
        self.avatar_url = avatar_url
        self._debug_payloads = False

    def set_url(self, url):
        self.url = url

    def set_avatar_url(self, url):
        self.avatar_url = url

    def _sanitize_embed(self, embed):
        sanitized = {}

        if "title" in embed and isinstance(embed["title"], str):
            sanitized["title"] = embed["title"][:self.EMBED_TITLE_MAX]

        if "description" in embed and isinstance(embed["description"], str):
            sanitized["description"] = embed["description"][:self.EMBED_DESC_MAX]

        if "color" in embed:
            c = embed["color"]
            if isinstance(c, str):
                try:
                    c = int(c)
                except (ValueError, TypeError):
                    c = self.COLOR
            sanitized["color"] = int(c) if not isinstance(c, int) else c

        if "footer" in embed and isinstance(embed["footer"], dict):
            footer = {}
            if "text" in embed["footer"] and isinstance(embed["footer"]["text"], str):
                footer["text"] = embed["footer"]["text"][:self.FOOTER_TEXT_MAX]
            if "icon_url" in embed["footer"] and isinstance(embed["footer"]["icon_url"], str):
                footer["icon_url"] = embed["footer"]["icon_url"]
            if footer:
                sanitized["footer"] = footer

        if "timestamp" in embed and isinstance(embed["timestamp"], str):
            sanitized["timestamp"] = embed["timestamp"]

        if "fields" in embed and isinstance(embed["fields"], list):
            fields = []
            for f in embed["fields"][:self.MAX_FIELDS]:
                if not isinstance(f, dict):
                    continue
                name = str(f.get("name", ""))[:self.FIELD_NAME_MAX] if f.get("name") else ""
                value = str(f.get("value", ""))[:self.FIELD_VALUE_MAX] if f.get("value") else ""
                if not name or not value:
                    continue
                fields.append({
                    "name": name,
                    "value": value,
                    "inline": bool(f.get("inline", False))
                })
            if fields:
                sanitized["fields"] = fields
            else:
                sanitized["description"] = sanitized.get("description", "No details available.")

        if "thumbnail" in embed and isinstance(embed.get("thumbnail"), dict):
            url = embed["thumbnail"].get("url", "")
            if isinstance(url, str) and (url.startswith("http://") or url.startswith("https://")):
                sanitized["thumbnail"] = {"url": url}

        return sanitized

    def _build_fallback_payload(self, dork, results):
        lines = []
        for r in results[:10]:
            lines.append(f"**{r.get('title', 'No Title')[:100]}**\n`{r.get('url', 'N/A')}`")
        body = "\n\n".join(lines)
        if len(results) > 10:
            body += f"\n\n*+{len(results) - 10} more results*"
        return {
            "username": "TorSearch Scanner",
            "avatar_url": self.avatar_url or "https://www.torproject.org/static/images/favicon.png",
            "content": f"**\U0001F50D TorSearch Results: {dork[:100]}**\nFound {len(results)} results.\n\n{body}"[:2000]
        }

    def _build_results_embed(self, dork, results):
        now = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        ts = datetime.utcnow().isoformat() + "Z"

        embed = {
            "title": f"\U0001F50D TorSearch Results: {dork}",
            "description": f"Found **{len(results)}** valid results on the dark web.",
            "color": self.COLOR,
            "fields": [],
            "footer": {
                "text": f"TorSearch | {now}",
                "icon_url": "https://www.torproject.org/static/images/favicon.png"
            },
            "timestamp": ts
        }

        field_slots = self.MAX_FIELDS
        if len(results) > field_slots:
            field_slots = self.MAX_FIELDS - 1

        for i, r in enumerate(results[:field_slots]):
            name = f"#{i + 1} {r.get('title', 'No Title')}"
            url = r.get('url', 'N/A')
            date = r.get('date', '')
            value = f"`{url}`"
            if date:
                value += f"\n{date}"
            embed["fields"].append({"name": name, "value": value, "inline": False})

        if len(results) > field_slots:
            embed["fields"].append({
                "name": f"\U0001F4AC +{len(results) - field_slots} more results",
                "value": "Check the results folder for the full list.",
                "inline": False
            })

        return embed

    def _post(self, payload):
        import requests as req
        if self._debug_payloads:
            import json as j
            print(f"[DEBUG] Discord payload: {j.dumps(payload)[:1000]}")
        resp = req.post(self.url, json=payload, timeout=10)
        return resp

    def send_results(self, dork, results):
        if not self.url:
            return False, "No webhook URL configured"
        if not results:
            return False, "No results to send"

        try:
            raw = self._build_results_embed(dork, results)
            embed = self._sanitize_embed(raw)
            if not embed.get("title") and not embed.get("description"):
                payload = self._build_fallback_payload(dork, results)
            else:
                payload = {
                    "username": "TorSearch Scanner",
                    "avatar_url": self.avatar_url or "https://www.torproject.org/static/images/favicon.png",
                    "embeds": [embed]
                }

            resp = self._post(payload)
            if resp.status_code == 204:
                return True, ""
            return False, f"HTTP {resp.status_code}: {resp.text[:300]}"

        except Exception as e:
            try:
                payload = self._build_fallback_payload(dork, results)
                resp = self._post(payload)
                if resp.status_code == 204:
                    return True, ""
                return False, f"HTTP {resp.status_code} (fallback): {resp.text[:300]}"
            except Exception as e2:
                return False, f"Send failed: {e}, fallback: {e2}"

    def test(self):
        if not self.url:
            return False, "No webhook URL configured"
        try:
            ts = datetime.utcnow().isoformat() + "Z"
            embed = self._sanitize_embed({
                "title": "\u2705 TorSearch Webhook Test",
                "description": "Your Discord webhook is configured correctly!",
                "color": self.COLOR,
                "footer": {"text": "TorSearch | Connection Test"},
                "timestamp": ts
            })
            payload = {
                "username": "TorSearch Scanner",
                "avatar_url": self.avatar_url or "https://www.torproject.org/static/images/favicon.png",
                "embeds": [embed]
            }
            resp = self._post(payload)
            if resp.status_code == 204:
                return True, "Test sent successfully!"
            return False, f"HTTP {resp.status_code}: {resp.text[:300]}"
        except Exception as e:
            return False, str(e)


class TorSearchGUI(QMainWindow):
    log_message = pyqtSignal(str)
    webhook_done = pyqtSignal()

    def __init__(self):
        super().__init__()
        self.settings = self.load_settings()
        self.results_data = []
        self._full_results = []
        self.current_dork = ""
        self.discord = DiscordWebhook(self.settings.get('webhook_url', ''), self.settings.get('avatar_url', ''))
        self.saver = ResultsSaver()
        self.worker_thread = None
        self.worker = None
        self.saved_file = None
        self._search_start = time.time()
        self._result_batch_buffer = []
        self._batch_timer = QTimer()
        self._batch_timer.setInterval(50)
        self._batch_timer.timeout.connect(self._flush_batch)
        self._sent_urls = set()
        self._global_dedup = set()
        self._show_duplicates = False
        self._total_raw_count = 0
        self._duplicate_count = 0
        self._webhook_queue = []
        self._webhook_processing = False
        self._webhook_retries = 3

        self.setWindowTitle("TorSearch — Dark Web Intelligence Dashboard")
        self.setMinimumSize(1200, 780)
        self.resize(1400, 900)

        self.setup_ui()
        self.load_style()
        self.restore_settings()

        self.log_message.connect(self.on_search_log)
        self.webhook_done.connect(self._process_webhook_queue)

    def load_settings(self):
        if os.path.exists(SETTINGS_FILE):
            try:
                with open(SETTINGS_FILE, 'r') as f:
                    return json.load(f)
            except:
                pass
        return {}

    def save_settings_to_file(self):
        self.settings['webhook_url'] = self.webhook_input.text().strip()
        self.settings['avatar_url'] = self.avatar_input.text().strip()
        self.settings['auto_save'] = self.auto_save_btn.isChecked()
        self.settings['discord_enabled'] = self.discord_toggle.isChecked()
        self.settings['auto_discord'] = self.auto_discord_btn.isChecked()
        self.settings['discord_mode'] = "valid" if self.discord_mode_valid.isChecked() else "all"
        self.discord.set_url(self.settings['webhook_url'])
        self.discord.set_avatar_url(self.settings['avatar_url'])
        self._update_discord_status()
        try:
            with open(SETTINGS_FILE, 'w') as f:
                json.dump(self.settings, f, indent=2)
        except:
            pass

    def restore_settings(self):
        if self.settings.get('webhook_url'):
            self.webhook_input.setText(self.settings['webhook_url'])
            self.discord.set_url(self.settings['webhook_url'])
        if self.settings.get('avatar_url'):
            self.avatar_input.setText(self.settings['avatar_url'])
            self.discord.set_avatar_url(self.settings['avatar_url'])
        if self.settings.get('auto_save'):
            self.auto_save_btn.setChecked(True)
        if self.settings.get('discord_enabled'):
            self.discord_toggle.setChecked(True)
        if self.settings.get('auto_discord'):
            self.auto_discord_btn.setChecked(True)
        mode = self.settings.get('discord_mode', 'all')
        self.discord_mode_all.setChecked(mode == "all")
        self.discord_mode_valid.setChecked(mode == "valid")
        self._update_discord_status()

    def setup_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        main_layout = QHBoxLayout(central)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        self.sidebar = self.build_sidebar()
        main_layout.addWidget(self.sidebar)

        self.content_stack = QStackedWidget()
        self.content_stack.setObjectName("contentStack")
        main_layout.addWidget(self.content_stack, 1)

        self.dashboard_page = self.build_dashboard()
        self.results_page = self.build_results_page()
        self.logs_page = self.build_logs_page()
        self.settings_page = self.build_settings_page()

        self.content_stack.addWidget(self.dashboard_page)
        self.content_stack.addWidget(self.results_page)
        self.content_stack.addWidget(self.logs_page)
        self.content_stack.addWidget(self.settings_page)

        self.content_stack.setCurrentIndex(0)

    def build_sidebar(self):
        sidebar = QFrame()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(220)

        layout = QVBoxLayout(sidebar)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        header = QFrame()
        header.setObjectName("sidebarHeader")
        header.setFixedHeight(88)
        h_layout = QVBoxLayout(header)
        h_layout.setContentsMargins(20, 18, 20, 10)
        h_layout.setSpacing(2)

        logo_label = QLabel("\U0001F50D  TorSearch")
        logo_label.setObjectName("sidebarLogo")
        h_layout.addWidget(logo_label)

        subtitle = QLabel("Dark Web Intelligence")
        subtitle.setObjectName("sidebarSubtitle")
        h_layout.addWidget(subtitle)

        layout.addWidget(header)

        self.nav_buttons = []
        nav_items = [
            ("\U0001F4CA", "Dashboard", 0),
            ("\U0001F50D", "Results", 1),
            ("\U0001F4DD", "Console", 2),
            ("\u2699", "Settings", 3),
        ]

        nav_container = QFrame()
        nav_container.setObjectName("navContainer")
        nav_layout = QVBoxLayout(nav_container)
        nav_layout.setContentsMargins(10, 12, 10, 12)
        nav_layout.setSpacing(4)

        for icon, label, idx in nav_items:
            btn = QPushButton(f"  {icon}   {label}")
            btn.setObjectName("navBtn")
            btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
            btn.clicked.connect(lambda checked, i=idx: self.switch_page(i))
            nav_layout.addWidget(btn)
            self.nav_buttons.append(btn)

        nav_layout.addStretch()
        layout.addWidget(nav_container, 1)

        status_frame = QFrame()
        status_frame.setObjectName("sidebarStatus")
        status_layout = QVBoxLayout(status_frame)
        status_layout.setContentsMargins(16, 10, 16, 14)
        status_layout.setSpacing(4)

        self.status_indicator = QLabel("\u25CF  Ready")
        self.status_indicator.setObjectName("statusIndicator")
        status_layout.addWidget(self.status_indicator)

        self.status_detail = QLabel("Awaiting search...")
        self.status_detail.setObjectName("statusDetail")
        self.status_detail.setWordWrap(True)
        status_layout.addWidget(self.status_detail)

        layout.addWidget(status_frame)

        return sidebar

    def build_dashboard(self):
        page = QScrollArea()
        page.setObjectName("dashboardPage")
        page.setWidgetResizable(True)
        page.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        container = QWidget()
        container.setObjectName("dashContainer")
        layout = QVBoxLayout(container)
        layout.setContentsMargins(30, 28, 30, 28)
        layout.setSpacing(22)

        header = QFrame()
        header.setObjectName("dashHeader")
        h_layout = QHBoxLayout(header)
        h_layout.setContentsMargins(0, 0, 0, 0)

        title_block = QVBoxLayout()
        title_label = QLabel("Dark Web Intelligence Search")
        title_label.setObjectName("dashTitle")
        title_block.addWidget(title_label)
        title_sub = QLabel("Search Tor hidden services across 16 search engines")
        title_sub.setObjectName("dashSubtitle")
        title_block.addWidget(title_sub)
        h_layout.addLayout(title_block, 1)
        layout.addWidget(header)

        search_card = GlassCard()
        search_card.setObjectName("searchCard")
        search_card.layout.setSpacing(12)

        search_label = QLabel("Enter search query (dork):")
        search_label.setObjectName("fieldLabel")
        search_card.layout.addWidget(search_label)

        search_row = QHBoxLayout()
        search_row.setSpacing(10)

        self.search_input = CyberLineEdit("Search dark web for...")
        self.search_input.setMinimumHeight(44)
        self.search_input.returnPressed.connect(self.start_search)
        search_row.addWidget(self.search_input, 1)

        self.search_btn = CyberButton("\U0001F50D  Search Dark Web", color="#00d4ff")
        self.search_btn.setMinimumHeight(44)
        self.search_btn.setMinimumWidth(180)
        self.search_btn.clicked.connect(self.start_search)
        search_row.addWidget(self.search_btn)

        search_card.layout.addLayout(search_row)

        quick_row = QHBoxLayout()
        quick_row.setSpacing(8)
        quick_tags = ["free", "carding", "market", "forum", "drugs", "hacking", "bitcoin", "email"]
        for tag in quick_tags:
            tag_btn = QPushButton(tag)
            tag_btn.setObjectName("tagBtn")
            tag_btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
            tag_btn.clicked.connect(lambda checked, t=tag: self.set_quick_search(t))
            quick_row.addWidget(tag_btn)
        quick_row.addStretch()
        search_card.layout.addLayout(quick_row)



        layout.addWidget(search_card)

        stats_title = QLabel("Statistics")
        stats_title.setObjectName("sectionTitle")
        layout.addWidget(stats_title)

        stats_card = GlassCard()
        stats_card.setObjectName("statsCard")
        stats_card.layout.setSpacing(16)

        stats_grid = QGridLayout()
        stats_grid.setSpacing(12)

        self.stat_total = StatCard("\U0001F50D", "0", "Total Searches", "#00d4ff")
        self.stat_results = StatCard("\U0001F4CA", "0", "Results Found", "#a855f7")
        self.stat_valid = StatCard("\u2705", "0", "Valid Entries", "#22c55e")
        self.stat_time = StatCard("\u23F1", "0s", "Last Duration", "#f59e0b")

        stats_grid.addWidget(self.stat_total, 0, 0)
        stats_grid.addWidget(self.stat_results, 0, 1)
        stats_grid.addWidget(self.stat_valid, 0, 2)
        stats_grid.addWidget(self.stat_time, 0, 3)
        stats_card.layout.addLayout(stats_grid)
        layout.addWidget(stats_card)

        layout.addStretch()
        page.setWidget(container)
        return page

    def build_results_page(self):
        page = QWidget()
        page.setObjectName("resultsPage")
        layout = QVBoxLayout(page)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(14)

        title_bar = QFrame()
        title_bar.setObjectName("resultsTitleBar")
        tb = QHBoxLayout(title_bar)
        tb.setContentsMargins(0, 0, 0, 0)
        title_l = QLabel("\U0001F50E  Search Results")
        title_l.setObjectName("resultsPageTitle")
        tb.addWidget(title_l, 1)
        layout.addWidget(title_bar)

        summary_row = QFrame()
        summary_row.setObjectName("resultsSummaryRow")
        sr = QHBoxLayout(summary_row)
        sr.setContentsMargins(0, 0, 0, 0)
        sr.setSpacing(10)

        self.rs_total = ResultSummaryCard("\U0001F50D", "0", "Total Results", "#00d4ff")
        self.rs_valid = ResultSummaryCard("\u2705", "0", "Unique URLs", "#22c55e")
        self.rs_duplicates = ResultSummaryCard("\U0001F504", "0", "Duplicates", "#f59e0b")
        self.rs_time = ResultSummaryCard("\u23F1", "0s", "Search Time", "#f59e0b")

        sr.addWidget(self.rs_total)
        sr.addWidget(self.rs_valid)
        sr.addWidget(self.rs_duplicates)
        sr.addWidget(self.rs_time)
        layout.addWidget(summary_row)

        action_bar = QFrame()
        action_bar.setObjectName("resultsActionBar")
        ab = QHBoxLayout(action_bar)
        ab.setContentsMargins(0, 0, 0, 0)
        ab.setSpacing(8)

        self.res_filter_input = QLineEdit()
        self.res_filter_input.setObjectName("resultFilterInput")
        self.res_filter_input.setPlaceholderText("\U0001F50D  Filter by title or URL...")
        self.res_filter_input.setMinimumHeight(38)
        self.res_filter_input.textChanged.connect(self._apply_filter)
        ab.addWidget(self.res_filter_input, 1)

        self.show_dup_btn = QPushButton("\U0001F504  Dups: OFF")
        self.show_dup_btn.setObjectName("filterChip")
        self.show_dup_btn.setCheckable(True)
        self.show_dup_btn.setMinimumHeight(38)
        self.show_dup_btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.show_dup_btn.toggled.connect(self._toggle_duplicates)
        ab.addWidget(self.show_dup_btn)

        self.res_copy_btn = QPushButton("\U0001F4CB  Copy All")
        self.res_copy_btn.setObjectName("resultsActionBtn")
        self.res_copy_btn.setMinimumHeight(38)
        self.res_copy_btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.res_copy_btn.clicked.connect(self.copy_results)
        ab.addWidget(self.res_copy_btn)

        self.res_save_btn = QPushButton("\U0001F4BE  Save")
        self.res_save_btn.setObjectName("resultsActionBtn")
        self.res_save_btn.setMinimumHeight(38)
        self.res_save_btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.res_save_btn.clicked.connect(lambda: self.save_results_to_file(self.results_data))
        ab.addWidget(self.res_save_btn)

        self.res_discord_btn = QPushButton("\U0001F4EF  Discord")
        self.res_discord_btn.setObjectName("resultsActionBtn")
        self.res_discord_btn.setMinimumHeight(38)
        self.res_discord_btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.res_discord_btn.clicked.connect(lambda: self.send_to_discord(self.results_data))
        ab.addWidget(self.res_discord_btn)

        self.res_folder_btn = QPushButton("\U0001F4C2  Open Folder")
        self.res_folder_btn.setObjectName("resultsActionBtn")
        self.res_folder_btn.setMinimumHeight(38)
        self.res_folder_btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.res_folder_btn.clicked.connect(self.open_results_folder)
        ab.addWidget(self.res_folder_btn)

        clear_res_btn = QPushButton("\u2716  Clear")
        clear_res_btn.setObjectName("resultsActionBtnDanger")
        clear_res_btn.setMinimumHeight(38)
        clear_res_btn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        clear_res_btn.clicked.connect(self.clear_results)
        ab.addWidget(clear_res_btn)

        layout.addWidget(action_bar)

        self.results_stack = QStackedWidget()
        self.results_stack.setObjectName("resultsStack")

        self.results_list = QListWidget()
        self.results_list.setObjectName("resultsList")
        self.results_list.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.results_list.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.results_list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.results_list.setSpacing(5)
        self.results_list.itemDoubleClicked.connect(self._on_result_double_click)
        self.results_stack.addWidget(self.results_list)

        self.empty_state = QFrame()
        self.empty_state.setObjectName("emptyState")
        es_l = QVBoxLayout(self.empty_state)
        es_l.setAlignment(Qt.AlignmentFlag.AlignCenter)
        es_l.setSpacing(14)

        es_icon = QLabel("\U0001F50D")
        es_icon.setStyleSheet("font-size: 52px; background: transparent; border: none;")
        es_icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        es_l.addWidget(es_icon)

        es_t = QLabel("No Results Yet")
        es_t.setStyleSheet("font-size: 20px; font-weight: 600; color: #94a3b8; background: transparent; border: none;")
        es_t.setAlignment(Qt.AlignmentFlag.AlignCenter)
        es_l.addWidget(es_t)

        es_d = QLabel("Enter a search query and click Search Dark Web\nto discover onion services related to your topic.")
        es_d.setStyleSheet("font-size: 13px; color: #64748b; line-height: 1.4; background: transparent; border: none;")
        es_d.setAlignment(Qt.AlignmentFlag.AlignCenter)
        es_l.addWidget(es_d)

        es_suggest = QLabel("Try: free, market, forum, bitcoin, email, carding")
        es_suggest.setStyleSheet("font-size: 12px; color: #475569; background: rgba(0, 212, 255, 0.04); border: 1px solid rgba(0, 212, 255, 0.08); border-radius: 20px; padding: 8px 20px;")
        es_suggest.setAlignment(Qt.AlignmentFlag.AlignCenter)
        es_l.addWidget(es_suggest)

        self.results_stack.addWidget(self.empty_state)
        self.results_stack.setCurrentIndex(1)

        layout.addWidget(self.results_stack, 1)

        return page

    def build_logs_page(self):
        page = QWidget()
        page.setObjectName("logsPage")
        layout = QVBoxLayout(page)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(12)

        self.log_output = CyberTextEdit()
        self.log_output.setObjectName("logOutput")

        header = QFrame()
        header.setObjectName("logsHeader")
        h_layout = QHBoxLayout(header)
        h_layout.setContentsMargins(0, 0, 0, 0)

        title = QLabel("\U0001F4DD  Console Output")
        title.setObjectName("logsTitle")
        h_layout.addWidget(title, 1)

        clear_logs_btn = CyberButton("\u2716  Clear", color="#ef4444")
        clear_logs_btn.setMinimumHeight(34)
        clear_logs_btn.clicked.connect(lambda: self.log_output.clear())
        h_layout.addWidget(clear_logs_btn)

        layout.addWidget(header)
        layout.addWidget(self.log_output, 1)

        return page

    def build_settings_page(self):
        scroll = QScrollArea()
        scroll.setObjectName("settingsPage")
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        container = QWidget()
        container.setObjectName("settingsContainer")
        layout = QVBoxLayout(container)
        layout.setContentsMargins(30, 28, 30, 28)
        layout.setSpacing(20)

        title = QLabel("\u2699  Settings & Configuration")
        title.setObjectName("settingsTitle")
        layout.addWidget(title)

        general_card = GlassCard("General Settings")
        general_card.layout.setSpacing(12)

        auto_save_row = QHBoxLayout()
        auto_save_label = QLabel("Auto-save results to file")
        auto_save_label.setObjectName("settingsLabel")
        auto_save_row.addWidget(auto_save_label, 1)
        self.auto_save_btn = AnimatedToggle("Auto-Save")
        auto_save_row.addWidget(self.auto_save_btn)
        general_card.layout.addLayout(auto_save_row)

        proxy_label = QLabel(f"Proxy: socks5h://127.0.0.1:9050")
        proxy_label.setObjectName("proxyInfo")
        general_card.layout.addWidget(proxy_label)

        engine_label = QLabel("Engines: 16 search engines (all enabled)")
        engine_label.setObjectName("proxyInfo")
        general_card.layout.addWidget(engine_label)

        layout.addWidget(general_card)

        discord_card = GlassCard("Discord Webhook")
        discord_card.layout.setSpacing(12)

        status_row = QHBoxLayout()
        self.discord_status = QLabel("\u25CF  Not Configured")
        self.discord_status.setObjectName("discordStatus")
        status_row.addWidget(self.discord_status)
        status_row.addStretch()
        discord_card.layout.addLayout(status_row)

        webhook_row = QHBoxLayout()
        webhook_label = QLabel("Webhook URL")
        webhook_label.setObjectName("settingsLabel")
        webhook_row.addWidget(webhook_label, 1)

        self.webhook_input = CyberLineEdit("https://discord.com/api/webhooks/...")
        webhook_row.addWidget(self.webhook_input, 2)
        discord_card.layout.addLayout(webhook_row)

        avatar_row = QHBoxLayout()
        avatar_label = QLabel("Avatar URL (optional)")
        avatar_label.setObjectName("settingsLabel")
        avatar_row.addWidget(avatar_label, 1)

        self.avatar_input = CyberLineEdit("https://example.com/avatar.png")
        avatar_row.addWidget(self.avatar_input, 2)
        discord_card.layout.addLayout(avatar_row)

        discord_toggle_row = QHBoxLayout()
        discord_label = QLabel("Enable Discord Webhook")
        discord_label.setObjectName("settingsLabel")
        discord_toggle_row.addWidget(discord_label, 1)
        self.discord_toggle = AnimatedToggle("Enabled")
        discord_toggle_row.addWidget(self.discord_toggle)
        self.discord_toggle.toggled.connect(self._update_discord_status)
        discord_card.layout.addLayout(discord_toggle_row)

        auto_discord_row = QHBoxLayout()
        auto_discord_label = QLabel("Auto Send Results")
        auto_discord_label.setObjectName("settingsLabel")
        auto_discord_row.addWidget(auto_discord_label, 1)
        self.auto_discord_btn = AnimatedToggle("Auto Send")
        auto_discord_row.addWidget(self.auto_discord_btn)
        discord_card.layout.addLayout(auto_discord_row)

        mode_row = QHBoxLayout()
        mode_label = QLabel("Send Mode")
        mode_label.setObjectName("settingsLabel")
        mode_row.addWidget(mode_label, 1)
        mode_row.addSpacing(10)
        self.discord_mode_all = QPushButton("All Results")
        self.discord_mode_all.setObjectName("filterChip")
        self.discord_mode_all.setCheckable(True)
        self.discord_mode_all.setChecked(True)
        self.discord_mode_all.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.discord_mode_all.clicked.connect(lambda: self._set_discord_mode("all"))
        mode_row.addWidget(self.discord_mode_all)
        self.discord_mode_valid = QPushButton("Valid Only")
        self.discord_mode_valid.setObjectName("filterChip")
        self.discord_mode_valid.setCheckable(True)
        self.discord_mode_valid.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.discord_mode_valid.clicked.connect(lambda: self._set_discord_mode("valid"))
        mode_row.addWidget(self.discord_mode_valid)
        mode_row.addStretch()
        discord_card.layout.addLayout(mode_row)

        btn_row = QHBoxLayout()
        test_webhook_btn = CyberButton("\u2709  Test Webhook", color="#22c55e")
        test_webhook_btn.setMinimumHeight(40)
        test_webhook_btn.clicked.connect(self.test_webhook)
        btn_row.addWidget(test_webhook_btn)

        clear_sent_btn = CyberButton("\u21BA  Reset Sent Cache", color="#f59e0b")
        clear_sent_btn.setMinimumHeight(40)
        clear_sent_btn.clicked.connect(self._reset_sent_cache)
        btn_row.addWidget(clear_sent_btn)

        save_webhook_btn = CyberButton("\U0001F4BE  Save Settings", color="#00d4ff")
        save_webhook_btn.setMinimumHeight(40)
        save_webhook_btn.clicked.connect(lambda: self.save_settings_to_file())
        btn_row.addWidget(save_webhook_btn)
        btn_row.addStretch()
        discord_card.layout.addLayout(btn_row)

        layout.addWidget(discord_card)

        layout.addStretch()
        scroll.setWidget(container)
        return scroll

    def switch_page(self, index):
        self.content_stack.setCurrentIndex(index)
        for i, btn in enumerate(self.nav_buttons):
            btn.setProperty("active", i == index)
            btn.style().unpolish(btn)
            btn.style().polish(btn)

    def set_quick_search(self, tag):
        self.search_input.setText(tag)
        self.start_search()

    def start_search(self):
        query = self.search_input.text().strip()
        if not query:
            self.show_toast("Please enter a search query", "warning")
            return

        self.current_dork = query
        self._search_start = time.time()
        self.search_btn.setEnabled(False)
        self.search_btn.setText("\u23F3  Searching...")
        self.status_indicator.setText("\u25CF  Searching")
        self.status_indicator.setStyleSheet("color: #f59e0b;")
        self.status_detail.setText(f"Scanning dark web for: {query}")

        self.switch_page(0)

        self.worker_thread = QThread()
        self.worker = SearchWorker(query, verify=False)
        self.worker.moveToThread(self.worker_thread)

        self.worker_thread.started.connect(self.worker.run)
        self.worker.finished.connect(self.on_search_finished)
        self.worker.log.connect(self.on_search_log)
        self.worker.progress.connect(self.on_search_progress)
        self.worker.error.connect(self.on_search_error)
        self.worker.result_ready.connect(self._append_result)

        self.worker_thread.finished.connect(self.worker_thread.deleteLater)
        self.worker.finished.connect(self.worker_thread.quit)
        self.worker.finished.connect(self.worker.deleteLater)

        self.worker_thread.start()

    def on_search_log(self, msg):
        from datetime import datetime as dt
        ts = dt.now().strftime("%H:%M:%S")
        self.log_output.append(f"[{ts}] {msg}")
        cursor = self.log_output.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.End)
        self.log_output.setTextCursor(cursor)

    def on_search_progress(self, current, total):
        pass

    def on_search_error(self, msg):
        self.status_indicator.setText("\u25CF  Error")
        self.status_indicator.setStyleSheet("color: #ef4444;")
        self.status_detail.setText(f"Error: {msg}")
        self.search_btn.setEnabled(True)
        self.search_btn.setText("\U0001F50D  Search Dark Web")

    def on_search_finished(self, results):
        self.results_data = results
        self.search_btn.setEnabled(True)
        self.search_btn.setText("\U0001F50D  Search Dark Web")

        if results:
            self.status_indicator.setText("\u25CF  Complete")
            self.status_indicator.setStyleSheet("color: #22c55e;")
            self.status_detail.setText(f"Found {len(results)} valid results")
        else:
            self.status_indicator.setText("\u25CF  Ready")
            self.status_indicator.setStyleSheet("color: #6b7280;")
            self.status_detail.setText("No results found. Try a different query.")

        self.display_results(results)
        self.stat_total.update_value(int(self.stat_total.value_label.text()) + 1)
        self.stat_results.update_value(len(results))
        self.stat_valid.update_value(len(results))
        elapsed = time.time() - self._search_start
        self.stat_time.update_value(f"{elapsed:.1f}s")

        self.save_results_to_file(results)
        if self.auto_discord_btn.isChecked():
            self.send_to_discord(results)

    def display_results(self, results):
        self.results_list.clear()
        self._result_batch_buffer.clear()
        self._batch_timer.stop()

        self._full_results = results
        self._filter_text = ""
        self.res_filter_input.clear()

        seen = set()
        deduped = []
        dup_count = 0
        for r in results:
            url = r.get('url', '')
            url_norm = normalize_url(url)
            if url_norm:
                if url_norm in seen:
                    dup_count += 1
                    continue
                seen.add(url_norm)
            deduped.append(r)

        self._total_raw_count = len(results)
        self._duplicate_count = dup_count
        self._global_dedup = seen

        display_list = deduped if not self._show_duplicates else results
        unique_urls = len(seen)
        self.rs_total.set_value(len(results))
        self.rs_valid.set_value(len(deduped))
        self.rs_duplicates.set_value(dup_count)
        self.rs_time.set_value(f"{time.time() - self._search_start:.1f}s")

        self.show_dup_btn.setText(f"\U0001F504  Dups: {'ON' if self._show_duplicates else 'OFF'} ({dup_count})")

        if not display_list:
            self.results_stack.setCurrentIndex(1)
            return

        self.results_stack.setCurrentIndex(0)

        list_width = self.results_list.viewport().width() - 20
        if list_width < 100:
            list_width = 600
        for idx, r in enumerate(display_list):
            self._create_item_widget(r, r.get('index', idx), len(display_list), list_width)

        self.switch_page(1)

    def _toggle_duplicates(self, checked):
        self._show_duplicates = checked
        if self._full_results:
            self.display_results(self._full_results)

    def _set_discord_mode(self, mode):
        self.settings['discord_mode'] = mode
        self.discord_mode_all.setChecked(mode == "all")
        self.discord_mode_valid.setChecked(mode == "valid")

    def _update_discord_status(self):
        if not self.discord_toggle.isChecked():
            self.discord_status.setText("\u25CF  Disabled")
            self.discord_status.setStyleSheet("color: #6b7280; font-size: 12px; font-weight: 500;")
        elif not self.webhook_input.text().strip():
            self.discord_status.setText("\u25CF  No URL Configured")
            self.discord_status.setStyleSheet("color: #f59e0b; font-size: 12px; font-weight: 500;")
        else:
            self.discord_status.setText("\u25CF  Ready")
            self.discord_status.setStyleSheet("color: #22c55e; font-size: 12px; font-weight: 500;")

    def _reset_sent_cache(self):
        count = len(self._sent_urls)
        self._sent_urls.clear()
        self.show_toast(f"Cleared {count} cached sent URLs", "info")

    def _apply_filter(self):
        text = self.res_filter_input.text().lower()
        self._filter_text = text

        for i in range(self.results_list.count()):
            item = self.results_list.item(i)
            if not item:
                continue
            widget = self.results_list.itemWidget(item)
            if not widget or not hasattr(widget, 'result_data'):
                continue
            rd = widget.result_data
            show = True
            if text:
                match_title = text in rd.get('title', '').lower()
                match_url = text in rd.get('url', '').lower()
                show = match_title or match_url
            item.setHidden(not show)

    def save_results_to_file(self, results):
        if not results:
            return
        if not self.auto_save_btn.isChecked() and not self.settings.get('auto_save', True):
            return

        filepath = self.saver.save_results(self.current_dork, results)
        if filepath:
            self.saved_file = filepath
            self.on_search_log(f"[+] Results saved to: {filepath}")

    def send_to_discord(self, results):
        if not results:
            return
        if not self.discord_toggle.isChecked():
            return

        webhook_url = self.webhook_input.text().strip()
        if not webhook_url:
            return

        self.discord.set_url(webhook_url)
        self.discord.set_avatar_url(self.avatar_input.text().strip())

        mode = "valid" if self.discord_mode_valid.isChecked() else "all"

        if mode == "valid":
            results = [r for r in results if r.get('title', 'No Title') != 'No Title']

        new_results = []
        for r in results:
            u = r.get('url', '')
            u_norm = normalize_url(u)
            if u_norm and u_norm not in self._sent_urls:
                self._sent_urls.add(u_norm)
                new_results.append(r)

        if not new_results:
            return

        self.discord_status.setText("\u25CF  Sending...")
        self.discord_status.setStyleSheet("color: #f59e0b; font-size: 12px; font-weight: 500;")

        self._webhook_queue.append(new_results)
        self._process_webhook_queue()

    def _process_webhook_queue(self):
        self._webhook_processing = False
        if not self._webhook_queue:
            self._update_discord_status()
            return

        self._webhook_processing = True
        batch = self._webhook_queue.pop(0)

        self.discord_status.setText("\u25CF  Sending...")
        self.discord_status.setStyleSheet("color: #f59e0b; font-size: 12px; font-weight: 500;")

        def _send():
            last_err = ""
            for attempt in range(self._webhook_retries):
                ok, err = self.discord.send_results(self.current_dork, batch)
                if ok:
                    self.log_message.emit(f"[+] Discord: {len(batch)} results sent")
                    self.webhook_done.emit()
                    return
                last_err = err
                self.log_message.emit(f"[!] Discord attempt {attempt + 1}/{self._webhook_retries}: {err}")

                if attempt < self._webhook_retries - 1:
                    import time
                    time.sleep(2)

            self.log_message.emit(f"[!] Discord webhook failed: {last_err}")
            self.webhook_done.emit()

        t = threading.Thread(target=_send, daemon=True)
        t.start()

    def test_webhook(self):
        url = self.webhook_input.text().strip()
        if not url:
            QMessageBox.warning(self, "Webhook Test", "Please enter a webhook URL first.")
            return

        self.discord.set_url(url)
        self.discord.set_avatar_url(self.avatar_input.text().strip())
        ok, msg = self.discord.test()
        if ok:
            QMessageBox.information(self, "Webhook Test", f"Success! {msg}")
            self.on_search_log("[+] Discord webhook test successful")
        else:
            QMessageBox.critical(self, "Webhook Test", f"Failed: {msg}")
            self.on_search_log("[!] Discord webhook test failed: {msg}")

    def copy_results(self):
        if not self.results_data:
            self.show_toast("No results to copy", "warning")
            return

        lines = []
        for r in self.results_data:
            lines.append(f"Title: {r.get('title', 'N/A')}")
            lines.append(f"URL:   {r.get('url', 'N/A')}")
            if r.get('date'):
                lines.append(f"Date:  {r['date']}")
            lines.append("-" * 40)

        text = "\n".join(lines)
        cb = QApplication.clipboard()
        cb.setText(text)
        self.show_toast(f"Copied {len(self.results_data)} results to clipboard", "success")

    def open_results_folder(self):
        Path(RESULTS_DIR).mkdir(parents=True, exist_ok=True)
        import subprocess
        try:
            subprocess.Popen(['xdg-open', RESULTS_DIR])
        except:
            try:
                subprocess.Popen(['nautilus', RESULTS_DIR])
            except:
                self.show_toast("Could not open file manager", "error")

    def clear_results(self):
        self.results_list.clear()
        self._result_batch_buffer.clear()
        self._batch_timer.stop()
        self.results_data = []
        self._full_results = []
        self.res_filter_input.clear()
        self._global_dedup.clear()
        self._total_raw_count = 0
        self._duplicate_count = 0
        self.results_stack.setCurrentIndex(1)
        self.rs_total.set_value("0")
        self.rs_valid.set_value("0")
        self.rs_duplicates.set_value("0")
        self.rs_time.set_value("0s")
        self.show_dup_btn.setText("\U0001F504  Dups: OFF (0)")
        self.show_dup_btn.setChecked(False)
        self.show_toast("Results cleared", "info")

    def show_toast(self, message, msg_type="info"):
        colors = {"info": "#00d4ff", "success": "#22c55e", "warning": "#f59e0b", "error": "#ef4444"}
        color = colors.get(msg_type, "#00d4ff")
        from datetime import datetime as dt
        ts = dt.now().strftime("%H:%M:%S")
        self.log_output.append(f'<span style="color:{color};">[{ts}] {message}</span>')

    def _on_result_double_click(self, item):
        widget = self.results_list.itemWidget(item)
        if widget and hasattr(widget, 'result_data'):
            url = widget.result_data.get('url', '')
            if url:
                import subprocess
                try:
                    subprocess.Popen(['xdg-open', url])
                except:
                    pass

    def _append_result(self, result):
        url = result.get('url', '')
        url_norm = normalize_url(url)
        if url_norm and url_norm in self._global_dedup:
            return
        if url_norm:
            self._global_dedup.add(url_norm)
        self._result_batch_buffer.append(result)
        if not self._batch_timer.isActive():
            self._batch_timer.start()

    def _create_item_widget(self, r, idx, total, list_width):
        item = QListWidgetItem()
        widget = ResultItemWidget(r, idx, total)
        widget.setProperty("resultIdx", idx)
        widget.setFixedWidth(list_width)
        widget.layout().activate()
        sh = widget.sizeHint()
        if sh.height() < 40:
            sh.setHeight(80)
        item.setSizeHint(sh)
        self.results_list.addItem(item)
        self.results_list.setItemWidget(item, widget)

    def _flush_batch(self):
        batch = self._result_batch_buffer
        self._result_batch_buffer = []
        list_width = self.results_list.viewport().width() - 20
        if list_width < 100:
            list_width = 600
        for r in batch:
            idx = r.get('index', self.results_list.count())
            total = len(self._full_results) if self._full_results else 1
            self._create_item_widget(r, idx, total, list_width)
        if not self._result_batch_buffer:
            self._batch_timer.stop()

    def load_style(self):
        style = """
        /* === GLOBAL === */
        QMainWindow, QWidget {
            background-color: #0a0e1a;
            color: #e2e8f0;
            font-family: "Segoe UI", "Ubuntu", "Cantarell", sans-serif;
        }

        QScrollArea {
            border: none;
            background: transparent;
        }
        QScrollBar:vertical {
            width: 6px;
            background: #0f1529;
            border-radius: 3px;
        }
        QScrollBar::handle:vertical {
            background: #1e2a4a;
            border-radius: 3px;
            min-height: 40px;
        }
        QScrollBar::handle:vertical:hover {
            background: #2d3f6a;
        }
        QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
            height: 0px;
        }

        /* === SIDEBAR === */
        #sidebar {
            background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
                stop:0 #0b1120, stop:1 #0f1a2e);
            border-right: 1px solid rgba(0, 212, 255, 0.12);
        }
        #sidebarHeader {
            background: rgba(0, 212, 255, 0.04);
            border-bottom: 1px solid rgba(0, 212, 255, 0.08);
        }
        #sidebarLogo {
            font-size: 20px;
            font-weight: 700;
            color: #00d4ff;
            letter-spacing: 1px;
        }
        #sidebarSubtitle {
            font-size: 11px;
            color: #64748b;
            letter-spacing: 2px;
            text-transform: uppercase;
        }

        #navContainer {
            background: transparent;
        }
        #navBtn {
            background: transparent;
            color: #94a3b8;
            border: none;
            border-radius: 10px;
            padding: 12px 16px;
            font-size: 14px;
            font-weight: 500;
            text-align: left;
        }
        #navBtn:hover {
            background: rgba(0, 212, 255, 0.08);
            color: #00d4ff;
        }
        #navBtn[active="true"] {
            background: rgba(0, 212, 255, 0.12);
            color: #00d4ff;
            border-left: 3px solid #00d4ff;
        }

        #sidebarStatus {
            background: rgba(0, 0, 0, 0.2);
            border-top: 1px solid rgba(0, 212, 255, 0.08);
        }
        #statusIndicator {
            font-size: 13px;
            font-weight: 600;
            color: #6b7280;
        }
        #statusDetail {
            font-size: 11px;
            color: #64748b;
        }

        /* === DASHBOARD === */
        #dashboardPage, #dashContainer {
            background: transparent;
        }
        #dashTitle {
            font-size: 26px;
            font-weight: 700;
            color: #f1f5f9;
            letter-spacing: -0.5px;
        }
        #dashSubtitle {
            font-size: 13px;
            color: #64748b;
            margin-top: 2px;
        }
        #sectionTitle {
            font-size: 16px;
            font-weight: 600;
            color: #94a3b8;
            padding: 4px 0;
        }

        /* === GLASS CARDS === */
        #glassCard {
            background: rgba(15, 23, 42, 0.75);
            border: 1px solid rgba(0, 212, 255, 0.10);
            border-radius: 16px;
        }
        #searchCard {
            background: rgba(15, 23, 42, 0.8);
            border: 1px solid rgba(0, 212, 255, 0.12);
            border-radius: 16px;
        }
        #statsCard {
            background: rgba(15, 23, 42, 0.6);
            border: 1px solid rgba(0, 212, 255, 0.08);
            border-radius: 16px;
        }
        #cardTitle {
            font-size: 14px;
            font-weight: 600;
            color: #94a3b8;
            letter-spacing: 0.5px;
            text-transform: uppercase;
        }
        #fieldLabel {
            font-size: 13px;
            font-weight: 500;
            color: #cbd5e1;
        }

        /* === STAT CARDS === */
        #statCard {
            background: rgba(15, 23, 42, 0.5);
            border: 1px solid rgba(0, 212, 255, 0.06);
            border-radius: 14px;
        }
        #statCard:hover {
            border-color: rgba(0, 212, 255, 0.2);
            background: rgba(15, 23, 42, 0.7);
        }
        #statIcon {
            font-size: 22px;
        }
        #statValue {
            font-size: 28px;
            font-weight: 700;
        }
        #statLabel {
            font-size: 11px;
            color: #64748b;
            text-transform: uppercase;
            letter-spacing: 1px;
        }

        /* === INPUTS === */
        #cyberInput {
            background: rgba(15, 23, 42, 0.8);
            border: 1px solid rgba(0, 212, 255, 0.15);
            border-radius: 12px;
            padding: 10px 16px;
            font-size: 14px;
            color: #e2e8f0;
        }
        #cyberInput:focus {
            border-color: #00d4ff;
            background: rgba(0, 212, 255, 0.05);
        }
        #cyberInput:hover {
            border-color: rgba(0, 212, 255, 0.3);
        }

        /* === BUTTONS === */
        #cyberButton {
            background: rgba(0, 212, 255, 0.10);
            border: 1px solid rgba(0, 212, 255, 0.2);
            border-radius: 12px;
            padding: 8px 20px;
            font-size: 13px;
            font-weight: 600;
            color: #00d4ff;
        }
        #cyberButton:hover {
            background: rgba(0, 212, 255, 0.18);
            border-color: rgba(0, 212, 255, 0.4);
        }
        #cyberButton:pressed {
            background: rgba(0, 212, 255, 0.25);
        }

        #tagBtn {
            background: rgba(15, 23, 42, 0.6);
            border: 1px solid rgba(0, 212, 255, 0.08);
            border-radius: 20px;
            padding: 6px 14px;
            font-size: 11px;
            color: #64748b;
        }
        #tagBtn:hover {
            background: rgba(0, 212, 255, 0.1);
            border-color: rgba(0, 212, 255, 0.2);
            color: #00d4ff;
        }

        #engineSelect {
            background: rgba(15, 23, 42, 0.7);
            border: 1px solid rgba(0, 212, 255, 0.15);
            border-radius: 10px;
            padding: 6px 16px;
            font-size: 12px;
            font-weight: 600;
            color: #00d4ff;
            min-width: 120px;
        }
        #engineSelect:hover {
            background: rgba(0, 212, 255, 0.1);
            border-color: rgba(0, 212, 255, 0.3);
        }
        #engineMenu {
            background: rgba(10, 16, 30, 0.98);
            border: 1px solid rgba(0, 212, 255, 0.15);
            border-radius: 10px;
            padding: 4px;
        }
        #engineMenu::item {
            padding: 8px 20px;
            font-size: 12px;
            color: #94a3b8;
            border-radius: 6px;
        }
        #engineMenu::item:hover {
            background: rgba(0, 212, 255, 0.1);
            color: #00d4ff;
        }
        #engineMenu::item:selected {
            background: rgba(0, 212, 255, 0.15);
            color: #00d4ff;
        }

        /* === RESULTS PAGE === */
        #resultsPage, #resultsTitleBar, #resultsSummaryRow, #resultsActionBar {
            background: transparent;
        }
        #resultsPageTitle {
            font-size: 22px;
            font-weight: 700;
            color: #f1f5f9;
            letter-spacing: -0.3px;
        }

        /* === FILTER === */
        #resultFilterInput {
            background: rgba(10, 16, 30, 0.7);
            border: 1px solid rgba(0, 212, 255, 0.10);
            border-radius: 10px;
            padding: 6px 14px;
            font-size: 13px;
            color: #e2e8f0;
        }
        #resultFilterInput:focus {
            border-color: rgba(0, 212, 255, 0.3);
            background: rgba(0, 212, 255, 0.04);
        }
        #resultFilterInput:hover {
            border-color: rgba(0, 212, 255, 0.18);
        }

        #filterChip {
            background: rgba(10, 16, 30, 0.6);
            border: 1px solid rgba(0, 212, 255, 0.08);
            border-radius: 8px;
            padding: 4px 14px;
            font-size: 12px;
            font-weight: 500;
            color: #64748b;
        }
        #filterChip:hover {
            border-color: rgba(0, 212, 255, 0.2);
            color: #94a3b8;
        }
        #filterChip:checked {
            background: rgba(0, 212, 255, 0.12);
            border-color: rgba(0, 212, 255, 0.3);
            color: #00d4ff;
        }

        #resultsActionBtn {
            background: rgba(0, 212, 255, 0.06);
            border: 1px solid rgba(0, 212, 255, 0.12);
            border-radius: 10px;
            padding: 4px 16px;
            font-size: 12px;
            font-weight: 600;
            color: #00d4ff;
        }
        #resultsActionBtn:hover {
            background: rgba(0, 212, 255, 0.14);
            border-color: rgba(0, 212, 255, 0.25);
        }
        #resultsActionBtn:pressed {
            background: rgba(0, 212, 255, 0.2);
        }

        #resultsActionBtnDanger {
            background: rgba(239, 68, 68, 0.06);
            border: 1px solid rgba(239, 68, 68, 0.15);
            border-radius: 10px;
            padding: 4px 16px;
            font-size: 12px;
            font-weight: 600;
            color: #ef4444;
        }
        #resultsActionBtnDanger:hover {
            background: rgba(239, 68, 68, 0.14);
            border-color: rgba(239, 68, 68, 0.3);
        }

        /* === RESULTS STACK === */
        #resultsStack {
            border: 1px solid rgba(0, 212, 255, 0.06);
            border-radius: 14px;
            background: rgba(8, 14, 26, 0.4);
        }
        #resultsList {
            background: transparent;
            border: none;
            padding: 4px;
            outline: none;
        }
        #resultsList::item {
            border: none;
            background: transparent;
            border-radius: 12px;
        }
        #resultsList::item:hover {
            background: transparent;
        }
        #resultsList::item:selected {
            background: transparent;
        }

        /* === RESULT ITEM === */
        #resultItem {
            border-radius: 12px;
            margin: 0px 2px;
        }

        /* === EMPTY STATE === */
        #emptyState {
            background: transparent;
            border: none;
            min-height: 300px;
            padding: 40px;
        }

        /* === LOGS === */
        #logsPage, #logsHeader {
            background: transparent;
        }
        #logsTitle {
            font-size: 20px;
            font-weight: 700;
            color: #f1f5f9;
        }
        #logOutput {
            background: rgba(0, 0, 0, 0.4);
            border: 1px solid rgba(0, 212, 255, 0.08);
            border-radius: 12px;
            padding: 16px;
            font-family: "Courier New", "Ubuntu Mono", monospace;
            font-size: 12px;
            color: #94a3b8;
            line-height: 1.5;
        }

        /* === SETTINGS === */
        #settingsPage, #settingsContainer {
            background: transparent;
        }
        #settingsTitle {
            font-size: 22px;
            font-weight: 700;
            color: #f1f5f9;
        }
        #settingsLabel {
            font-size: 13px;
            font-weight: 500;
            color: #cbd5e1;
        }
        #discordStatus {
            font-size: 12px;
            font-weight: 500;
            color: #6b7280;
            padding: 4px 0;
        }
        #proxyInfo {
            font-size: 12px;
            color: #64748b;
            font-family: "Courier New", monospace;
            padding: 4px 0;
        }

        /* === TOGGLE === */
        #toggleBtn {
            background: rgba(15, 23, 42, 0.6);
            border: 1px solid rgba(0, 212, 255, 0.1);
            border-radius: 10px;
            padding: 8px 18px;
            font-size: 12px;
            font-weight: 600;
            color: #64748b;
            min-width: 90px;
        }
        #toggleBtn:checked {
            background: rgba(0, 212, 255, 0.15);
            border-color: #00d4ff;
            color: #00d4ff;
        }
        #toggleBtn:hover {
            border-color: rgba(0, 212, 255, 0.3);
        }

        """
        self.setStyleSheet(style)


def main():
    app = QApplication(sys.argv)
    app.setStyle("Fusion")

    dark_palette = QPalette()
    dark_palette.setColor(QPalette.ColorRole.Window, QColor(10, 14, 26))
    dark_palette.setColor(QPalette.ColorRole.WindowText, QColor(226, 232, 240))
    dark_palette.setColor(QPalette.ColorRole.Base, QColor(15, 23, 42))
    dark_palette.setColor(QPalette.ColorRole.Text, QColor(226, 232, 240))
    dark_palette.setColor(QPalette.ColorRole.Button, QColor(15, 23, 42))
    dark_palette.setColor(QPalette.ColorRole.ButtonText, QColor(0, 212, 255))
    dark_palette.setColor(QPalette.ColorRole.Highlight, QColor(0, 212, 255))
    dark_palette.setColor(QPalette.ColorRole.HighlightedText, QColor(10, 14, 26))
    app.setPalette(dark_palette)

    window = TorSearchGUI()
    window.show()

    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
