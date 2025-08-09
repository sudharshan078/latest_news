import feedparser
import requests
import streamlit as st
import google.generativeai as genai
import time

# ======================
# CONFIGURATION
# ======================
st.set_page_config(page_title="📰 Live Trending News", layout="wide", page_icon="📰")

# Custom CSS for better UI
st.markdown("""
    <style>
        .main-title {
            text-align: center;
            font-size: 2.2rem;
            font-weight: 700;
            margin-bottom: 1rem;
            color: #1a73e8;
        }
        .news-card {
            background-color: #ffffff;
            padding: 1rem;
            border-radius: 10px;
            box-shadow: 0px 2px 8px rgba(0,0,0,0.08);
            margin-bottom: 1.2rem;
        }
        .news-title {
            font-size: 1.25rem;
            font-weight: bold;
            margin-bottom: 0.5rem;
            color: #333333;
        }
        .news-summary {
            text-align: justify;
            color: #444444;
        }
    </style>
""", unsafe_allow_html=True)

TAVILY_API_KEY = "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"
GEMINI_API_KEY = "AIzaSyD5zAO0RsAASNfoT818TWq5776OY3-Ve4g"  # Replace with your API key

ARTICLES_PER_BATCH = 5
TOTAL_ARTICLES_LIMIT = 50
DEFAULT_GAP_SECONDS = 60

RSS_FEEDS = {
    "general": {
        "national": "https://timesofindia.indiatimes.com/rssfeedstopstories.cms",
        "international": "https://feeds.bbci.co.uk/news/rss.xml"
    },
    "sports": {
        "national": "https://timesofindia.indiatimes.com/rssfeeds/4719148.cms",
        "international": "https://www.espn.com/espn/rss/news"
    },
    "business": {
        "national": "https://economictimes.indiatimes.com/rssfeedstopstories.cms",
        "international": "https://feeds.bbci.co.uk/news/business/rss.xml"
    },
    "technology": {
        "national": "https://gadgets360.com/rss/news",
        "international": "https://techcrunch.com/feed/"
    },
    "entertainment": {
        "national": "https://timesofindia.indiatimes.com/rssfeeds/1081479906.cms",
        "international": "https://www.hollywoodreporter.com/feed/"
    }
}

# Initialize Gemini
try:
    genai.configure(api_key=GEMINI_API_KEY)
    gemini_model = genai.GenerativeModel("gemini-1.5-flash")
except Exception as e:
    st.error(f"Gemini init error: {e}")
    gemini_model = None

def tavily_search(query, news_type):
    if news_type == "national":
        query = f"{query} site:.in OR India news"
    payload = {
        "api_key": TAVILY_API_KEY,
        "query": query,
        "search_depth": "basic",
        "max_results": 3,
        "include_content": True,
        "max_tokens": 4000
    }
    try:
        response = requests.post("https://api.tavily.com/search", json=payload, timeout=8)
        if response.status_code == 200:
            return response.json().get("results", [])
    except requests.exceptions.RequestException:
        pass
    return []

def process_article(entry, news_type):
    title = getattr(entry, "title", "Untitled")
    link = getattr(entry, "link", "")
    combined_text = (getattr(entry, "summary", "") or "").strip() + "\n\n"

    for res in tavily_search(title, news_type):
        snippet = res.get("content") or res.get("snippet", "")
        if snippet:
            combined_text += snippet.strip() + "\n\n"

    if len(combined_text.split()) < 50:
        return None

    summary_text = ""
    try:
        if gemini_model:
            prompt = (
                f"Summarize this {'India-focused' if news_type == 'national' else 'international'} "
                f"news in a detailed manner, covering the main points, background, and context. "
                f"Write about 6–8 sentences:\n\n{combined_text}"
            )
            summary_resp = gemini_model.generate_content(prompt)
            summary_text = getattr(summary_resp, "text", "").strip()
        else:
            summary_text = combined_text[:1200] + "..."
    except:
        summary_text = combined_text[:1200] + "..."

    image_url = ""
    try:
        if hasattr(entry, "media_content") and entry.media_content:
            image_url = entry.media_content[0].get("url", "")
        elif hasattr(entry, "media_thumbnail") and entry.media_thumbnail:
            image_url = entry.media_thumbnail[0].get("url", "")
        elif hasattr(entry, "links"):
            for l in entry.links:
                if "image" in l.get("type", ""):
                    image_url = l.get("href", "")
                    break
    except:
        pass

    return {"title": title, "url": link, "summary": summary_text, "image": image_url}

# ======================
# Streamlit UI
# ======================
st.markdown("<div class='main-title'>📰 Live Trending News Dashboard</div>", unsafe_allow_html=True)

with st.container():
    col1, col2, col3 = st.columns([1, 1, 1])
    with col1:
        news_type = st.selectbox("🌍 Choose News Type", ["national", "international"])
    with col2:
        selected_domain = st.selectbox("📌 Choose News Domain", list(RSS_FEEDS.keys()))
    with col3:
        gap_seconds = st.number_input("⏳ Refresh Interval (seconds)", min_value=10, value=DEFAULT_GAP_SECONDS, step=10)

if "articles" not in st.session_state:
    st.session_state.articles = []
if "processed_titles" not in st.session_state:
    st.session_state.processed_titles = set()
if "last_fetch_time" not in st.session_state:
    st.session_state.last_fetch_time = 0

if st.button("🚀 Fetch Latest News", use_container_width=True):
    now = time.time()
    if now - st.session_state.last_fetch_time < gap_seconds:
        wait = int(gap_seconds - (now - st.session_state.last_fetch_time))
        st.warning(f"Please wait {wait} seconds before fetching news again.")
    else:
        feed_url = RSS_FEEDS[selected_domain][news_type]
        feed = feedparser.parse(feed_url)
        new_batch = []
        for entry in feed.entries:
            title = getattr(entry, "title", "")
            if title and title not in st.session_state.processed_titles:
                st.session_state.processed_titles.add(title)
                article_data = process_article(entry, news_type)
                if article_data:
                    new_batch.append(article_data)
            if len(new_batch) >= ARTICLES_PER_BATCH:
                break

        if new_batch:
            st.session_state.articles.extend(new_batch)
            if len(st.session_state.articles) > TOTAL_ARTICLES_LIMIT:
                st.session_state.articles = st.session_state.articles[-TOTAL_ARTICLES_LIMIT:]
            st.session_state.last_fetch_time = now
        else:
            st.info("No new articles found.")

# Display news articles
if st.session_state.articles:
    for article in st.session_state.articles:
        with st.container():
            st.markdown("<div class='news-card'>", unsafe_allow_html=True)
            st.markdown(f"<div class='news-title'><a href='{article['url']}' target='_blank'>{article['title']}</a></div>", unsafe_allow_html=True)
            if article["image"]:
                st.image(article["image"], use_container_width=True)
            st.markdown(f"<div class='news-summary'>{article['summary']}</div>", unsafe_allow_html=True)
            st.markdown("</div>", unsafe_allow_html=True)
else:
    st.info("No news articles loaded yet. Click '🚀 Fetch Latest News' to get started.")
