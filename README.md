# YouTube Summarizer

A Python script that generates beautiful PDF notes from YouTube videos and playlists using Gemini via a browser. It automatically extracts key information and formats it into comprehensive, structured markdown, and then elegantly renders it into a high-quality PDF.

## Features
- Fetches metadata for YouTube videos and entire playlists using `yt-dlp`.
- Leverages the Gemini web interface via Selenium to generate extremely detailed notes.
- Converts Gemini's Markdown output into beautifully styled HTML.
- Uses Chrome's native print-to-PDF feature to create high-quality PDF summaries.
- Merges multiple PDFs into a single "Master Summary" when summarizing playlists.

## Requirements
- Python 3.8+
- Google Chrome installed on your system.

## Installation

1. Clone this repository:
```bash
git clone <your-repo-url>
cd Summarizer
```

2. Install the required dependencies:
```bash
pip install -r requirements.txt
```

## Usage

Run the script by passing a YouTube video or playlist URL:

```bash
python main.py "https://www.youtube.com/watch?v=..."
```

The script will launch a Chrome browser. You will need to log into your Google account for Gemini on the first run. The script will save your session in the `selenium_profile` folder so you won't need to log in again for subsequent runs.
