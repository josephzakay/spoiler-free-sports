import requests
import urllib3
import urllib.parse
import urllib.request
import re
from datetime import datetime, timedelta
import streamlit as st

# Hides SSL security warnings
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

# 1. ESPN API URLS
SPORTS_URLS = {
    "NBA": "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/scoreboard",
    "NFL": "https://site.api.espn.com/apis/site/v2/sports/football/nfl/scoreboard",
    "MLB": "https://site.api.espn.com/apis/site/v2/sports/baseball/mlb/scoreboard",
    "NHL": "https://site.api.espn.com/apis/site/v2/sports/hockey/nhl/scoreboard",
    "EPL": "https://site.api.espn.com/apis/site/v2/sports/soccer/eng.1/scoreboard",
    "LA LIGA": "https://site.api.espn.com/apis/site/v2/sports/soccer/esp.1/scoreboard",
    "BUNDESLIGA": "https://site.api.espn.com/apis/site/v2/sports/soccer/ger.1/scoreboard",
    "SERIE A": "https://site.api.espn.com/apis/site/v2/sports/soccer/ita.1/scoreboard",
    "LIGUE 1": "https://site.api.espn.com/apis/site/v2/sports/soccer/fra.1/scoreboard",
    "MLS": "https://site.api.espn.com/apis/site/v2/sports/soccer/usa.1/scoreboard"
}

# 2. FAST & SILENT YOUTUBE VIDEO SCRAPER
@st.cache_data(ttl=86400, show_spinner=False)
def get_exact_youtube_video(query_string):
    try:
        url = f"https://www.youtube.com/results?search_query={query_string}"
        req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)'})
        html = urllib.request.urlopen(req, timeout=4).read().decode('utf-8')
        
        video_ids = re.findall(r'"videoId":"(.*?)"', html)
        if video_ids:
            return video_ids[0]
    except Exception:
        pass
    return None

# 3. MASTER LEAGUE TEAMS FETCH FUNCTION (USES FULL DISPLAY NAMES)
@st.cache_data(ttl=86400, show_spinner=False)
def fetch_all_teams_for_sport(sport_name, base_url):
    teams_url = base_url.replace("/scoreboard", "/teams") + "?limit=100"
    try:
        response = requests.get(teams_url, verify=False, timeout=5)
        data = response.json()
        teams = []
        for sport_item in data.get("sports", []):
            for league_item in sport_item.get("leagues", []):
                for team_wrapper in league_item.get("teams", []):
                    team = team_wrapper.get("team", {})
                    # Prioritizes full name (e.g., "Seattle Seahawks") over short name ("Seahawks")
                    team_name = team.get("displayName") or team.get("name")
                    if team_name:
                        teams.append(team_name)
        return teams
    except Exception:
        return []

@st.cache_data(ttl=86400, show_spinner=False)
def get_league_teams_master_list(selected_sport, sports_urls):
    all_teams = []
    if selected_sport == "All Sports":
        for s_name, url in sports_urls.items():
            all_teams.extend(fetch_all_teams_for_sport(s_name, url))
    else:
        all_teams.extend(fetch_all_teams_for_sport(selected_sport, sports_urls[selected_sport]))
    return sorted(list(set(all_teams)))

# 4. UNIVERSAL FETCH FUNCTION FOR DAILY GAMES
@st.cache_data(ttl=600, show_spinner=False)
def fetch_games_for_sport(sport_name, base_url, target_date):
    url = f"{base_url}?dates={target_date}"
    try:
        response = requests.get(url, verify=False, timeout=5)
        data = response.json()
    except Exception:
        return []

    try:
        date_obj = datetime.strptime(target_date, "%Y%m%d")
        date_str_yt = date_obj.strftime("%b %d %Y")
    except Exception:
        date_str_yt = ""

    games_list = []
    for event in data.get("events", []):
        competition = event["competitions"][0]
        
        team_1_raw = competition["competitors"][0]["team"]
        team_1 = team_1_raw.get("displayName") or team_1_raw.get("name", "")
        team_1_logo = team_1_raw.get("logo", "")
        team_1_score = int(competition["competitors"][0].get("score", 0))
        team_1_linescores = competition["competitors"][0].get("linescores", [])
        
        team_2_raw = competition["competitors"][1]["team"]
        team_2 = team_2_raw.get("displayName") or team_2_raw.get("name", "")
        team_2_logo = team_2_raw.get("logo", "")
        team_2_score = int(competition["competitors"][1].get("score", 0))
        team_2_linescores = competition["competitors"][1].get("linescores", [])
        
        status = event["status"]["type"]["description"]
        
        if status == "Final":
            t1_final_period_pts = team_1_linescores[-1].get("value", 0) if team_1_linescores else 0
            t2_final_period_pts = team_2_linescores[-1].get("value", 0) if team_2_linescores else 0
            
            t1_prev_score = sum(p.get("value", 0) for p in team_1_linescores[:-1]) if len(team_1_linescores) > 1 else 0
            t2_prev_score = sum(p.get("value", 0) for p in team_2_linescores[:-1]) if len(team_2_linescores) > 1 else 0
            entering_margin = abs(t1_prev_score - t2_prev_score)
            
            raw_query = f"{team_1} vs {team_2} {sport_name} highlights {date_str_yt}".strip()
            yt_search_query = urllib.parse.quote(raw_query)
            
            games_list.append({
                "game_id": f"{sport_name}_{event['id']}",
                "sport": sport_name,
                "team_1_name": team_1,
                "team_2_name": team_2,
                "team_1_score": team_1_score,
                "team_2_score": team_2_score,
                "matchup": f"{team_1} @ {team_2}",
                "team_1_logo": team_1_logo,
                "team_2_logo": team_2_logo,
                "margin": abs(team_1_score - team_2_score),
                "entering_margin": entering_margin, 
                "final_period_tension": t1_final_period_pts + t2_final_period_pts,
                "raw_query": raw_query,
                "yt_query_encoded": yt_search_query,
                "game_date": date_str_yt
            })
    return games_list

# 5. EXCITEMENT ALGORITHM
def calculate_excitement(game):
    score = 5.0
    margin = game["margin"]
    entering_margin = game["entering_margin"]
    late_points = game["final_period_tension"]
    sport = game["sport"]
    
    if margin == 0: score += 3.0
    
    if sport == "NBA":
        if entering_margin >= 12 and margin <= 5: score += 4.0 
        elif margin <= 5: score += 2.5
        elif margin >= 15 and entering_margin >= 12: score -= 3.5 
        if entering_margin <= 8 and late_points >= 22: score += 1.5 
            
    elif sport == "NFL":
        if entering_margin >= 10 and margin <= 7: score += 4.0
        elif margin <= 7: score += 2.5
        elif margin >= 17 and entering_margin >= 14: score -= 3.5
        if entering_margin <= 8 and late_points >= 14: score += 1.5
            
    elif sport == "MLB":
        if entering_margin >= 4 and margin <= 2: score += 4.0
        elif margin <= 2: score += 2.5
        elif margin >= 5 and entering_margin >= 4: score -= 3.5
        if entering_margin <= 2 and late_points >= 3: score += 1.5
            
    elif sport in ["NHL", "EPL", "LA LIGA", "BUNDESLIGA", "SERIE A", "LIGUE 1", "MLS"]:
        if entering_margin >= 2 and margin <= 1: score += 4.0
        elif margin <= 1: score += 2.5
        elif margin >= 3 and entering_margin >= 2: score -= 3.5
        if entering_margin <= 1 and late_points >= 2: score += 1.5

    return round(max(1.0, min(10.0, score)), 1)

# 6. STREAMLIT USER INTERFACE 
st.set_page_config(page_title="Spoiler-Free Sports", page_icon="🚫", layout="centered")

if "date_offset" not in st.session_state: st.session_state["date_offset"] = 1  
if "dark_mode" not in st.session_state: st.session_state["dark_mode"] = True
if "fav_teams" not in st.session_state: st.session_state["fav_teams"] = []
if "saved_games" not in st.session_state: st.session_state["saved_games"] = {}

header_col1, header_col2 = st.columns([4, 1.3])
with header_col1:
    st.title("Spoiler-Free Sports")
with header_col2:
    st.write("")
    is_dark = st.toggle("🌙 Dark", value=st.session_state["dark_mode"])
    st.session_state["dark_mode"] = is_dark

if is_dark:
    theme_css = """
    <style>
        #MainMenu, footer, header { visibility: hidden; }
        div[data-testid="stStatusWidget"] { display: none !important; }
        .stApp { background-color: #0E1117 !important; color: #F9FAFB !important; }
        .stApp p, .stApp h1, .stApp h2, .stApp h3, .stApp h4, .stApp span, .stApp label { color: #F9FAFB !important; }
        div[data-testid="stVerticalBlockBorderWrapper"] { background-color: #161B22 !important; border: 1px solid #30363D !important; border-radius: 10px !important; }
        div[data-testid="stExpander"] { background-color: #161B22 !important; border: 1px solid #30363D !important; border-radius: 8px !important; }
        .stButton button, .stLinkButton a { background-color: #21262D !important; color: #58A6FF !important; border: 1px solid #30363D !important; border-radius: 6px !important; }
    </style>
    """
else:
    theme_css = """
    <style>
        #MainMenu, footer, header { visibility: hidden; }
        div[data-testid="stStatusWidget"] { display: none !important; }
        .stApp { background-color: #F3F4F6 !important; color: #1F2937 !important; }
        .stApp p, .stApp h1, .stApp h2, .stApp h3, .stApp h4, .stApp span, .stApp label { color: #1F2937 !important; }
        div[data-testid="stVerticalBlockBorderWrapper"] { background-color: #FFFFFF !important; border: 1px solid #E5E7EB !important; border-radius: 10px !important; box-shadow: 0 1px 3px rgba(0,0,0,0.05); }
        div[data-testid="stExpander"] { background-color: #FFFFFF !important; border: 1px solid #E5E7EB !important; border-radius: 8px !important; }
        .stButton button, .stLinkButton a { background-color: #FFFFFF !important; color: #2563EB !important; border: 1px solid #D1D5DB !important; border-radius: 6px !important; }
        div[data-baseweb="select"] > div { background-color: #FFFFFF !important; border-color: #D1D5DB !important; color: #1F2937 !important; }
        .stMultiSelect span { color: #1F2937 !important; }
    </style>
    """
st.markdown(theme_css, unsafe_allow_html=True)

# Main Navigation Toggle (Feed vs Watchlist)
saved_count = len(st.session_state["saved_games"])
view_mode = st.radio(
    "Navigation",
    options=["🏠 Daily Games Feed", f"📌 My Watchlist ({saved_count})"],
    horizontal=True,
    label_visibility="collapsed"
)

st.divider()

# CARD RENDERING FUNCTION
def render_game_card(game, rating, is_fav=False):
    direct_yt_url = f"https://www.youtube.com/results?search_query={game['yt_query_encoded']}"
    is_saved = game["game_id"] in st.session_state["saved_games"]
    
    with st.container(border=True):
        if is_fav: 
            st.markdown("⭐ **FAVORITE TEAM MATCHUP**")
            
        col_logo1, col_logo2, col_text, col_save = st.columns([1, 1, 5, 2])
        with col_logo1:
            if game["team_1_logo"]: st.image(game["team_1_logo"], width=40)
        with col_logo2:
            if game["team_2_logo"]: st.image(game["team_2_logo"], width=40)
        with col_text:
            st.markdown(f"**[{game['sport']}] {game['matchup']}**")
            st.write(f"Excitement: **{rating} / 10** • `{game.get('game_date', '')}`")
            
        with col_save:
            st.write("")
            save_label = "🔖 Saved" if is_saved else "📌 Save"
            if st.button(save_label, key=f"save_{game['game_id']}", use_container_width=True):
                if is_saved:
                    del st.session_state["saved_games"][game["game_id"]]
                else:
                    st.session_state["saved_games"][game["game_id"]] = game
                st.rerun()

        # SIDE-BY-SIDE HIGHLIGHT BUTTONS
        btn_col1, btn_col2 = st.columns([1, 1])
        
        with btn_col1:
            st.link_button("📺 Watch on YouTube", direct_yt_url, use_container_width=True)
            
        with btn_col2:
            with st.expander("🎬 Watch Embedded Video"):
                video_id = get_exact_youtube_video(game['yt_query_encoded'])
                if video_id:
                    st.video(f"https://www.youtube.com/watch?v={video_id}")
                else:
                    st.warning("Couldn't embed video. Click 'Watch on YouTube' above!")

        with st.expander("👀 Reveal Final Score"):
            st.markdown(f"<h4 style='text-align: center;'>{game['team_1_name']} <b>{game['team_1_score']}</b> - <b>{game['team_2_score']}</b> {game['team_2_name']}</h4>", unsafe_allow_html=True)


# --- VIEW 1: DAILY GAMES FEED ---
if view_mode == "🏠 Daily Games Feed":
    # Navigation Bar
    nav_col1, nav_col2, nav_col3 = st.columns([1, 2, 1])
    with nav_col1:
        if st.button("◀ Previous Day", use_container_width=True):
            st.session_state["date_offset"] += 1
            st.rerun()

    with nav_col3:
        if st.session_state["date_offset"] > 0:
            if st.button("Next Day ▶", use_container_width=True):
                st.session_state["date_offset"] -= 1
                st.rerun()
        else:
            st.button("Next Day ▶", disabled=True, use_container_width=True)

    active_date = datetime.now() - timedelta(days=st.session_state["date_offset"])
    offset = st.session_state["date_offset"]

    if offset == 0: date_display_str = "Today (" + active_date.strftime("%b %d") + ")"
    elif offset == 1: date_display_str = "Yesterday (" + active_date.strftime("%b %d") + ")"
    else: date_display_str = active_date.strftime("%A, %b %d, %Y")

    with nav_col2:
        st.markdown(f"<h3 style='text-align: center; margin-top: 0px;'>{date_display_str}</h3>", unsafe_allow_html=True)

    target_date_str = active_date.strftime("%Y%m%d")

    # Fetch Games across all leagues
    all_games = []
    for sport, url in SPORTS_URLS.items():
        games = fetch_games_for_sport(sport, url, target_date_str)
        all_games.extend(games)

    # Filter Controls
    with st.expander("⚙️ Filter & Customize Feed", expanded=True):
        filter_col1, filter_col2 = st.columns([1, 1])
        with filter_col1:
            selected_sport = st.selectbox("🏆 Filter by Sport / League", options=["All Sports"] + list(SPORTS_URLS.keys()))
            min_rating = st.slider("🔥 Min Excitement Score", min_value=1.0, max_value=10.0, value=1.0, step=0.5)
            
        with filter_col2:
            master_teams = get_league_teams_master_list(selected_sport, SPORTS_URLS)
            
            if selected_sport == "All Sports":
                today_teams = [g["team_1_name"] for g in all_games] + [g["team_2_name"] for g in all_games]
            else:
                today_teams = [g["team_1_name"] for g in all_games if g["sport"] == selected_sport] + \
                              [g["team_2_name"] for g in all_games if g["sport"] == selected_sport]

            available_teams = sorted(list(set(master_teams + today_teams)))
            
            fav_selected = st.multiselect(
                "⭐ Favorite Teams", 
                options=available_teams, 
                default=[t for t in st.session_state["fav_teams"] if t in available_teams],
                placeholder="Search or select teams..."
            )
            
            other_league_favs = [t for t in st.session_state["fav_teams"] if t not in available_teams]
            st.session_state["fav_teams"] = list(set(other_league_favs + fav_selected))

    # Filter & Sort Games
    filtered_games = []
    for game in all_games:
        if selected_sport != "All Sports" and game["sport"] != selected_sport: continue
        rating = calculate_excitement(game)
        if rating < min_rating: continue
        is_fav = (game["team_1_name"] in st.session_state["fav_teams"]) or (game["team_2_name"] in st.session_state["fav_teams"])
        filtered_games.append({"game": game, "rating": rating, "is_fav": is_fav})

    filtered_games.sort(key=lambda x: (x["is_fav"], x["rating"]), reverse=True)

    if filtered_games:
        for item in filtered_games:
            render_game_card(item["game"], item["rating"], item["is_fav"])
    else:
        st.info(f"No games found matching your filters for {date_display_str}. Try adjusting the slider or changing the date!")

# --- VIEW 2: MY WATCHLIST ---
else:
    st.markdown("### 📌 Saved Watchlist")
    if st.session_state["saved_games"]:
        for game_id, game in list(st.session_state["saved_games"].items()):
            rating = calculate_excitement(game)
            is_fav = (game["team_1_name"] in st.session_state["fav_teams"]) or (game["team_2_name"] in st.session_state["fav_teams"])
            render_game_card(game, rating, is_fav)
    else:
        st.info("Your Watchlist is empty! Click the '📌 Save' button on any game in the daily feed to save it here for later.")