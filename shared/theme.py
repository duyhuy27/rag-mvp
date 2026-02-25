"""
MEMORIA NEXUS Theme Module - Grok Style.

Minimalist, High-End Monochrome design inspired by Grok/Vercel.
Pure black background, subtle borders, monospace typography.
"""

# =============================================================================
# COLOR PALETTE (GROK STYLE - MONOCHROME)
# =============================================================================

COLOR_BG = "#000000"           # Pure Black
COLOR_SURFACE = "#111111"      # Dark Gray Cards
COLOR_SURFACE_HOVER = "#1a1a1a"  # Hover state
COLOR_BORDER = "#333333"       # Subtle Borders
COLOR_BORDER_FOCUS = "#555555"  # Focus state
COLOR_TEXT_MAIN = "#FFFFFF"    # High contrast text
COLOR_TEXT_DIM = "#888888"     # Secondary text
COLOR_TEXT_MUTED = "#555555"   # Muted text
COLOR_ACCENT = "#FFFFFF"       # White accents (No colors)
COLOR_SUCCESS = "#00CC66"      # Subtle green for success
COLOR_ERROR = "#CC3333"        # Subtle red for errors

# =============================================================================
# TYPOGRAPHY
# =============================================================================

FONT_MONO = "'JetBrains Mono', 'Fira Code', 'SF Mono', 'Consolas', monospace"
FONT_SANS = "'Inter', 'SF Pro Display', -apple-system, sans-serif"

# =============================================================================
# SPACING & SIZING
# =============================================================================

BORDER_RADIUS = "6px"
BORDER_RADIUS_SM = "4px"
SPACING_XS = "4px"
SPACING_SM = "8px"
SPACING_MD = "16px"
SPACING_LG = "24px"


def get_grok_styles() -> str:
    """
    Generate complete CSS for Grok-style minimalist theme.
    
    Returns:
        CSS string to inject via st.markdown.
    """
    return f"""
    <style>
        /* ===== IMPORTS ===== */
        @import url('https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@400;500;600&family=Inter:wght@400;500;600&display=swap');
        
        /* ===== GLOBAL RESET ===== */
        .stApp {{
            background-color: {COLOR_BG};
            color: {COLOR_TEXT_MAIN};
        }}
        
        /* Hide Streamlit branding - SAFE VERSION */
        .stDeployButton {{display: none;}}
        
        /* ===== SIDEBAR ===== */
        [data-testid="stSidebar"] {{
            background-color: {COLOR_BG};
            border-right: 1px solid {COLOR_BORDER};
        }}
        
        [data-testid="stSidebar"] .stMarkdown h1,
        [data-testid="stSidebar"] .stMarkdown h2,
        [data-testid="stSidebar"] .stMarkdown h3 {{
            color: {COLOR_TEXT_MAIN};
            font-family: {FONT_MONO};
            font-weight: 500;
            letter-spacing: -0.02em;
        }}
        
        /* ===== TYPOGRAPHY ===== */
        .stMarkdown {{
            font-family: {FONT_SANS};
        }}
        
        .stMarkdown code {{
            font-family: {FONT_MONO};
            background-color: {COLOR_SURFACE};
            color: {COLOR_TEXT_MAIN};
            padding: 2px 6px;
            border-radius: {BORDER_RADIUS_SM};
        }}
        
        /* ===== INPUT FIELDS ===== */
        .stTextInput > div > div > input,
        .stTextArea > div > div > textarea {{
            background-color: {COLOR_SURFACE} !important;
            border: 1px solid {COLOR_BORDER} !important;
            border-radius: {BORDER_RADIUS} !important;
            color: {COLOR_TEXT_MAIN} !important;
            font-family: {FONT_MONO} !important;
        }}
        
        .stTextInput > div > div > input:focus,
        .stTextArea > div > div > textarea:focus {{
            border-color: {COLOR_BORDER_FOCUS} !important;
            box-shadow: none !important;
        }}
        
        .stTextInput > label,
        .stTextArea > label {{
            color: {COLOR_TEXT_DIM} !important;
            font-family: {FONT_MONO} !important;
            font-size: 0.85rem !important;
            text-transform: uppercase !important;
            letter-spacing: 0.05em !important;
        }}
        
        /* ===== BUTTONS ===== */
        .stButton > button {{
            background-color: {COLOR_TEXT_MAIN} !important;
            color: {COLOR_BG} !important;
            border: none !important;
            border-radius: {BORDER_RADIUS} !important;
            font-family: {FONT_MONO} !important;
            font-weight: 500 !important;
            text-transform: uppercase !important;
            letter-spacing: 0.05em !important;
            transition: opacity 0.2s ease !important;
        }}
        
        .stButton > button:hover {{
            opacity: 0.85 !important;
            box-shadow: none !important;
        }}
        
        /* Secondary button style */
        .stButton > button[kind="secondary"] {{
            background-color: transparent !important;
            color: {COLOR_TEXT_MAIN} !important;
            border: 1px solid {COLOR_BORDER} !important;
        }}
        
        /* ===== EXPANDER ===== */
        div[data-testid="stExpander"] {{
            background-color: {COLOR_SURFACE};
            border: 1px solid {COLOR_BORDER};
            border-radius: {BORDER_RADIUS};
        }}
        
        .streamlit-expanderHeader {{
            background-color: transparent !important;
            color: {COLOR_TEXT_MAIN} !important;
            font-family: {FONT_MONO} !important;
            font-weight: 500 !important;
        }}
        
        /* ===== CODE BLOCKS ===== */
        div.stCodeBlock {{
            background-color: {COLOR_SURFACE};
            border: 1px solid {COLOR_BORDER};
            border-radius: {BORDER_RADIUS};
        }}
        
        div.stCodeBlock code {{
            font-family: {FONT_MONO} !important;
            font-size: 0.85rem !important;
        }}
        
        /* ===== PROGRESS BAR ===== */
        .stProgress > div > div > div {{
            background-color: {COLOR_TEXT_MAIN} !important;
        }}
        
        /* ===== CHAT MESSAGE CARDS ===== */
        .msg-user {{
            background-color: transparent;
            border-left: 2px solid {COLOR_BORDER};
            padding: {SPACING_MD};
            margin: {SPACING_SM} 0;
            font-family: {FONT_SANS};
            color: {COLOR_TEXT_MAIN};
        }}
        
        .msg-ai {{
            background-color: {COLOR_SURFACE};
            border: 1px solid {COLOR_BORDER};
            border-radius: {BORDER_RADIUS};
            padding: {SPACING_MD};
            margin: {SPACING_SM} 0;
            font-family: {FONT_SANS};
            color: {COLOR_TEXT_MAIN};
        }}
        
        .msg-label {{
            font-family: {FONT_MONO};
            font-size: 0.75rem;
            color: {COLOR_TEXT_DIM};
            text-transform: uppercase;
            letter-spacing: 0.1em;
            margin-bottom: {SPACING_XS};
        }}
        
        /* ===== BRIDGE BADGES (Grok Style) ===== */
        .bridge-badge {{
            display: inline-block;
            background-color: #222222;
            color: #dddddd;
            border: 1px solid #444444;
            padding: 4px 10px;
            border-radius: {BORDER_RADIUS_SM};
            font-family: {FONT_MONO};
            font-size: 0.75rem;
            font-weight: 500;
            letter-spacing: 0.5px;
            text-transform: uppercase;
            margin: 2px 4px 2px 0;
        }}
        
        /* ===== SOURCE CARDS ===== */
        .source-card {{
            background-color: {COLOR_SURFACE};
            border: 1px solid {COLOR_BORDER};
            border-radius: {BORDER_RADIUS};
            padding: {SPACING_MD};
            margin: {SPACING_SM} 0;
        }}
        
        .source-path {{
            font-family: {FONT_MONO};
            font-size: 0.8rem;
            color: {COLOR_TEXT_DIM};
        }}
        
        .source-score {{
            font-family: {FONT_MONO};
            font-size: 0.7rem;
            color: {COLOR_TEXT_MUTED};
            background-color: #1a1a1a;
            padding: 2px 8px;
            border-radius: {BORDER_RADIUS_SM};
        }}
        
        /* ===== STATUS INDICATORS ===== */
        .status-running {{
            color: {COLOR_TEXT_DIM};
            font-family: {FONT_MONO};
            font-size: 0.85rem;
        }}
        
        .status-success {{
            color: {COLOR_SUCCESS};
            font-family: {FONT_MONO};
            font-size: 0.85rem;
        }}
        
        .status-error {{
            color: {COLOR_ERROR};
            font-family: {FONT_MONO};
            font-size: 0.85rem;
        }}
        
        /* ===== DIVIDER ===== */
        .divider {{
            height: 1px;
            background-color: {COLOR_BORDER};
            margin: {SPACING_LG} 0;
        }}
        
        /* ===== TITLE ===== */
        .nexus-title {{
            font-family: {FONT_MONO};
            font-size: 1.5rem;
            font-weight: 600;
            color: {COLOR_TEXT_MAIN};
            letter-spacing: -0.02em;
        }}
        
        .nexus-subtitle {{
            font-family: {FONT_MONO};
            font-size: 0.8rem;
            color: {COLOR_TEXT_DIM};
            text-transform: uppercase;
            letter-spacing: 0.1em;
        }}
        
        /* ===== THINKING STEPS (Gemini-style for Deep ask) ===== */
        .thinking-block {{
            background: linear-gradient(135deg, #0d0d0d 0%, #151515 100%);
            border: 1px solid {COLOR_BORDER};
            border-radius: {BORDER_RADIUS};
            padding: {SPACING_MD};
            margin-bottom: {SPACING_SM};
        }}
        .thinking-header {{
            font-family: {FONT_MONO};
            font-size: 0.75rem;
            color: {COLOR_TEXT_DIM};
            text-transform: uppercase;
            letter-spacing: 0.1em;
            margin-bottom: {SPACING_SM};
        }}
        .thinking-step {{
            font-family: {FONT_SANS};
            font-size: 0.9rem;
            color: {COLOR_TEXT_MAIN};
            line-height: 1.5;
            padding: {SPACING_XS} 0;
            padding-left: 1.5rem;
            position: relative;
            border-left: 1px solid transparent;
        }}
        .thinking-step + .thinking-step {{
            border-top: 1px solid rgba(255,255,255,0.04);
        }}
        .thinking-num {{
            position: absolute;
            left: 0;
            font-family: {FONT_MONO};
            font-size: 0.7rem;
            color: {COLOR_TEXT_MUTED};
            font-weight: 600;
        }}
        /* ===== SCROLLBAR ===== */
        ::-webkit-scrollbar {{
            width: 8px;
            height: 8px;
        }}
        
        ::-webkit-scrollbar-track {{
            background: {COLOR_BG};
        }}
        
        ::-webkit-scrollbar-thumb {{
            background: {COLOR_BORDER};
            border-radius: 4px;
        }}
        
        ::-webkit-scrollbar-thumb:hover {{
            background: {COLOR_BORDER_FOCUS};
        }}
    </style>
    """


def render_bridge_badge(key: str) -> str:
    """
    Generate HTML for a single bridge key badge (Grok style).
    
    Args:
        key: Bridge key identifier (method name, channel name).
    
    Returns:
        HTML string for the badge.
    """
    return f'<span class="bridge-badge">{key}</span>'


def render_bridge_badges(keys: list[str]) -> str:
    """
    Generate HTML for multiple bridge key badges.
    
    Args:
        keys: List of bridge key identifiers.
    
    Returns:
        HTML string with all badges.
    """
    if not keys:
        return ""
    
    # Limit to 5 badges
    badges = [render_bridge_badge(k) for k in keys[:5]]
    return "".join(badges)
