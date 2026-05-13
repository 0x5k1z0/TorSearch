<div align="center">

<img src="https://www.torproject.org/static/images/home/svg/surveillance.svg" width="130">

# TorSearch

### Advanced Dark Web Intelligence Platform

Professional multi-engine OSINT & onion indexing dashboard built with Python and PyQt6.

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.10+-3776AB?style=for-the-badge&logo=python">
  <img src="https://img.shields.io/badge/PyQt6-Desktop_UI-41CD52?style=for-the-badge&logo=qt">
  <img src="https://img.shields.io/badge/Platform-Kali_Linux-557C94?style=for-the-badge&logo=kalilinux">
  <img src="https://img.shields.io/badge/License-MIT-blue?style=for-the-badge">
</p>

<p align="center">
  Premium Cybersecurity Dashboard • Multi-Provider Search • Live Validation • Real-Time Results
</p>

</div>

---

# Overview

TorSearch is a modern cybersecurity-focused search aggregation platform designed for researching publicly accessible onion services and indexing data from multiple providers simultaneously.

The application combines:

* Multi-provider concurrent searching
* Real-time result processing
* Live status validation
* Duplicate filtering
* Modern PyQt6 cyber dashboard
* Discord webhook integration
* Organized result management

All wrapped inside a premium dark-mode desktop interface optimized for Linux environments.

---

# Features

## Multi-Provider Search Engine

* Concurrent search execution across multiple providers
* Async worker queue architecture
* Unified aggregated results
* Intelligent provider timeout handling
* Automatic retry management

---

## Smart Result Processing

* Real-time result rendering
* Duplicate URL filtering
* Response-time measurement
* LIVE / OFFLINE status system
* URL normalization engine
* Automatic dead endpoint filtering

---

## Modern Cybersecurity UI

* Premium dark-mode dashboard
* Neon blue/purple glow effects
* Glassmorphism components
* Smooth animations
* Responsive desktop layout
* Real-time statistics cards
* Scrollable live results viewer

---

## Results Management

* Auto-save results
* Organized `/results/` directory
* Timestamped result files
* Copy URL / Copy All actions
* Open Results Folder button
* Live filtering/searching

---

## Discord Integration

* Discord webhook support
* Auto-send results
* Custom avatar/logo
* Modern embed formatting
* Retry & error handling
* Live webhook notifications

---

# Dashboard Preview

```text
✔ LIVE Results
✔ Concurrent Search
✔ Duplicate Filtering
✔ Discord Integration
✔ Professional PyQt6 Dashboard
✔ Kali Linux Optimized
```

---

# Installation

## 1. Install Tor

```bash
sudo apt update
sudo apt install tor -y
sudo systemctl start tor
```

---

## 2. Clone Repository

```bash
git clone https://github.com/yourname/TorSearch.git
cd TorSearch
```

---

## 3. Create Virtual Environment

```bash
python3 -m venv venv
source venv/bin/activate
```

---

## 4. Install Dependencies

```bash
pip install -r requirements.txt
```

---

## 5. Launch Application

```bash
python3 TorSearchGUI.py
```

---

# Project Structure

```text
TorSearch/
│
├── TorSearchGUI.py
├── backend/
├── providers/
├── workers/
├── ui/
├── assets/
├── results/
├── requirements.txt
├── run.sh
└── README.md
```

---

# Result System

Results are automatically saved inside:

```text
/results/
```

Example:

```text
market_results.txt
forum_results_1.txt
```

Features:

* Real-time saving
* Duplicate prevention
* Auto-generated filenames
* Timestamp support

---

# LIVE Status System

Each result can display:

| Status   | Meaning                 |
| -------- | ----------------------- |
| LIVE     | Endpoint reachable      |
| CHECKING | Validation in progress  |
| OFFLINE  | Temporarily unavailable |
| DEAD     | Unreachable             |

---

# Performance Optimizations

* Async worker queues
* Thread-safe processing
* Background validation
* Intelligent caching
* Rate limiting
* Lazy rendering
* Optimized memory usage

---

# Discord Webhook

Supports:

* Auto-send results
* Premium embeds
* Custom branding
* Avatar/logo support
* Retry system
* Error handling

---

# Requirements

* Python 3.10+
* Tor Service
* Kali Linux / Linux Desktop
* PyQt6

---

# Disclaimer

This project is intended strictly for educational, research, and authorized security testing purposes.

Users are responsible for complying with all applicable laws and regulations.

---

<div align="center">

### TorSearch

Modern Cybersecurity Intelligence Dashboard

</div>
