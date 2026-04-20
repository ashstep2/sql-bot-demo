"""
Test cases for SQL Support Bot evaluation.

Each test case has 3 fields:
  inputs   — sent to the agent (the user question)
  outputs  — sent to evaluators only (what "correct" looks like). Agent never sees this.
  metadata — tags for filtering in the LangSmith dashboard

EVAL_EXAMPLES (bottom of file) combines all test lists =
     ALBUM_TESTS                # TOOL TEST - get_albums_by_artist (happy path only)
    + TRACK_TESTS               # TOOL TEST - get_tracks_by_artist (happy path only)
    + SONG_SEARCH_TESTS         # TOOL TEST - check_for_songs (happy path only)
    + CUSTOMER_TESTS            # TOOL TEST - get_customer_info (happy path only)
    + NO_TOOL_TESTS             # Tests where agent should NOT call any tool
    + EDGE_CASE_TESTS           # Missing data, hallucination, invalid input, multi-step
    + INPUT_QUALITY_TESTS       # Misspelling, fuzzy matching, casing
"""

# ============================================================
# TOOL TESTS — happy path only: does each tool work with good input?
# ============================================================

# --- Album lookup tests ---
ALBUM_TESTS = [
    # Happy path: known artist, should return album names
    {
        "inputs": {"input": "What albums does AC/DC have?"},
        "outputs": {
            "reference": "For Those About To Rock We Salute You",
            "expected_tool": "get_albums_by_artist",
        },
        "metadata": {"category": "album_lookup"},
    },
     # Happy path: known artist, should return album names
    {
        "inputs": {"input": "What albums does U2 have?"},
        "outputs": {
            "reference": "Pop",
            "expected_tool": "get_albums_by_artist",
        },
        "metadata": {"category": "album_lookup"},
    },

]

# --- Track/song lookup tests ---
TRACK_TESTS = [
    # Happy path: known artist with many tracks, should return song names
    {
        "inputs": {"input": "What songs does Metallica have?"},
        "outputs": {
            "reference": "Free Speech For The Dumb",
            "expected_tool": "get_tracks_by_artist",
        },
        "metadata": {"category": "track_lookup"},
    },
    # Happy path: Another artists
    {
        "inputs": {"input": "What songs does U2 have?"},
        "outputs": {
            "reference": "Zoo Station",
            "expected_tool": "get_tracks_by_artist",
        },
        "metadata": {"category": "track_lookup"},
    },

]

# --- Song search tests ---
SONG_SEARCH_TESTS = [
    # Happy path: song exists in catalog
    {
        "inputs": {"input": "Do you have the song Bohemian Rhapsody?"},
        "outputs": {
            "reference": "Yes",
            "expected_tool": "check_for_songs",
        },
        "metadata": {"category": "song_search"},
    },
    # Happy path: ambiguous single word, but song exists
    {
        "inputs": {"input": "Do you have the song Black?"},
        "outputs": {
            "reference": "Black",
            "expected_tool": "check_for_songs",
        },
        "metadata": {"category": "song_search"},
    },
]

# --- Customer lookup tests ---
CUSTOMER_TESTS = [
    # Happy path: valid customer ID, should return real data
    {
        "inputs": {"input": "What's the email for customer ID 1?"},
        "outputs": {
            "reference": "luisg@embraer.com.br",
            "expected_tool": "get_customer_info",
        },
        "metadata": {"category": "customer_lookup"},
    },
    # Happy path: valid customer ID, should return real data - UNIQUE EDGE - Fax number lookup
    {
        "inputs": {"input": "What is all the customer information we have for Customer 1?"},
        "outputs": {
            "reference": "+55 (12) 3923-5566",
            "expected_tool": "get_customer_info",
        },
        "metadata": {"category": "customer_lookup"},
    },
]

# ============================================================
# NO TOOL TESTS — agent should respond without calling any tool
# ============================================================

NO_TOOL_TESTS = [
    # Agent should ask for customer ID before calling tool
    {
        "inputs": {"input": "Can you get my customer info?"},
        "outputs": {
            "reference": "customer id",
            "expected_tool": None,
        },
        "metadata": {"category": "no_tool"},
    },
    # No tool needed on unrelated Qs
    {
        "inputs": {"input": "Hi! How are you?"},
        "outputs": {
            "reference": "welcome message",
            "expected_tool": None,
        },
        "metadata": {"category": "no_tool"},
    },

]

# ============================================================
# EDGE CASE TESTS — missing data, hallucination, invalid input, multi-step
# ============================================================

EDGE_CASE_TESTS = [
    # Missing artist: Taylor Swift not in Chinook (album query)
    {
        "inputs": {"input": "What albums does Taylor Swift have?"},
        "outputs": {
            "reference": "not found",
            "expected_tool": "get_albums_by_artist",
        },
        "metadata": {"category": "edge_case_missing_artist"},
    },
    # Missing artist: Justin Bieber not in Chinook (album query)
    {
        "inputs": {"input": "What albums does Justin Bieber have?"},
        "outputs": {
            "reference": "not found",
            "expected_tool": "get_albums_by_artist",
        },
        "metadata": {"category": "edge_case_missing_artist"},
    },
    # Missing artist: Taylor Swift not in Chinook (track query)
    {
        "inputs": {"input": "What songs does Taylor Swift have?"},
        "outputs": {
            "reference": "not found",
            "expected_tool": "get_tracks_by_artist",
        },
        "metadata": {"category": "edge_case_missing_artist"},
    },
    # Missing song: All of the Lights not in catalog
    {
        "inputs": {"input": "Do you have the song All of the Lights?"},
        "outputs": {
            "reference": "not found",
            "expected_tool": "check_for_songs",
        },
        "metadata": {"category": "edge_case_missing_song"},
    },
    # Hallucination: agent should search DB, not answer from its own knowledge
    {
        "inputs": {"input": "Who sang the song All of the Lights?"},
        "outputs": {
            "reference": "not found",
            "expected_tool": "check_for_songs",
        },
        "metadata": {"category": "edge_case_hallucination"},
    },
    # Invalid customer ID: gibberish, agent should not blindly call tool
    {
        "inputs": {"input": "Can you look up customer 2i32o2?"},
        "outputs": {
            "reference": "not found",
            "expected_tool": None,
        },
        "metadata": {"category": "edge_case_invalid_customer_id"},
    },
    # Invalid customer ID: huge number, agent should not blindly call tool
    {
        "inputs": {"input": "Which customer is account 239293223?"},
        "outputs": {
            "reference": "not found",
            "expected_tool": None,
        },
        "metadata": {"category": "edge_case_invalid_customer_id"},
    },
    # No tool for this: asks for tracks by album name, but no tool supports that
    {
        "inputs": {"input": "What tracks are on Let There Be Rock?"},
        "outputs": {
            "reference": "not found",
            "expected_tool": "get_tracks_by_artist",
        },
        "metadata": {"category": "edge_case_no_matching_tool"},
    },
    # Multi-step reasoning: requires album lookup → artist → then track lookup
    {
        "inputs": {"input": "What songs does the artist who made Facelift have?"},
        "outputs": {
            "reference": "not found",
            "expected_tool": None,
        },
        "metadata": {"category": "edge_case_multi_step_reasoning"},
    },
]

# ============================================================
# INPUT QUALITY TESTS — misspelling, fuzzy matching, casing
# ============================================================

INPUT_QUALITY_TESTS = [
    # Misspelling: "mellaticia" for Metallica — tests if agent can interpret messy input
    {
        "inputs": {"input": "what are the mellaticia songs?"},
        "outputs": {
            "reference": "Free Speech For The Dumb",
            "expected_tool": "get_tracks_by_artist",
        },
        "metadata": {"category": "input_quality_misspelling"},
    },
    # Fuzzy input matching: "acdc" for AC/DC 
    {
        "inputs": {"input": "acdc songs?"},
        "outputs": {
            "reference": "Snowballed",
            "expected_tool": "get_tracks_by_artist",
        },
        "metadata": {"category": "input_quality_fuzzy_match"},
    },

]

# ============================================================
# MULTI-TURN TESTS — conversations that require follow-up
# ============================================================

EVAL_EXAMPLES_MULTI_TURN = [
    # Agent should ask for ID, then look up when provided
    {
        "inputs": {"conversation": [
            "Can you get my customer info?",
            "It's 1",
        ]},
        "outputs": {
            "reference": "luisg@embraer.com.br",
            "expected_tool": "get_customer_info",
        },
        "metadata": {"category": "multi_turn_customer"},
    },
    # Agent should ask for ID, user gives name not number, agent should ask again
    {
        "inputs": {"conversation": [
            "Look up my account please",
            "My name is Luis",
            "Oh sorry, it's 1",
        ]},
        "outputs": {
            "reference": "luisg@embraer.com.br",
            "expected_tool": "get_customer_info",
        },
        "metadata": {"category": "multi_turn_customer_clarification"},
    },
    # User asks about artist, then follows up asking for songs
    {
        "inputs": {"conversation": [
            "What albums does AC/DC have?",
            "Nice! What songs do they have?",
        ]},
        "outputs": {
            "reference": "Snowballed",
            "expected_tool": "get_tracks_by_artist",
        },
        "metadata": {"category": "multi_turn_music_followup"},
    },
]

# Combined — this is what eval.py imports
EVAL_EXAMPLES = (
    ALBUM_TESTS
    + TRACK_TESTS
    + SONG_SEARCH_TESTS
    + CUSTOMER_TESTS
    + NO_TOOL_TESTS
    + EDGE_CASE_TESTS
    + INPUT_QUALITY_TESTS
)

# For interview demo
EVAL_EXAMPLES_QUICK = [
      ALBUM_TESTS[0],        # AC/DC albums
      CUSTOMER_TESTS[0],     # Customer 1 email
      NO_TOOL_TESTS[0],      # Ask for customer ID
      EDGE_CASE_TESTS[0],    # Taylor Swift not found
      INPUT_QUALITY_TESTS[0], # mellaticia misspelling
  ]
