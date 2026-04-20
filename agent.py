"""
Customer Support Bot using DeepAgents

A customer support chatbot for a music store that can:
1. Help customers find songs, albums, and artists in the catalog
2. Look up customer account information

Built with DeepAgents - the agent autonomously decides which tools to use.
"""

from dotenv import load_dotenv
import sqlite3
import requests
from langchain_community.utilities.sql_database import SQLDatabase
from langchain_core.tools import tool
from langchain_openai import ChatOpenAI
from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool
from deepagents import create_deep_agent
from agent_config import MODEL_NAME, TEMPERATURE, SYSTEM_PROMPT, TOOL_DESCRIPTIONS

# Load environment variables
load_dotenv()


# Database setup
def get_engine_for_chinook_db():
    """Pull sql file, populate in-memory database, and create engine."""
    url = "https://raw.githubusercontent.com/lerocha/chinook-database/master/ChinookDatabase/DataSources/Chinook_Sqlite.sql"
    response = requests.get(url)
    sql_script = response.text

    connection = sqlite3.connect(":memory:", check_same_thread=False)
    connection.executescript(sql_script)
    return create_engine(
        "sqlite://",
        creator=lambda: connection,
        poolclass=StaticPool,
        connect_args={"check_same_thread": False},
    )

engine = get_engine_for_chinook_db()
db = SQLDatabase(engine)

# Music-related tools
@tool(description=TOOL_DESCRIPTIONS["get_albums_by_artist"])
def get_albums_by_artist(artist: str):
    return db.run(
        """
        SELECT Album.Title, Artist.Name
        FROM Album
        JOIN Artist ON Album.ArtistId = Artist.ArtistId
        WHERE Artist.Name LIKE :artist;
        """,
        parameters={"artist": f"%{artist}%"},
        include_columns=True
    )


@tool(description=TOOL_DESCRIPTIONS["get_tracks_by_artist"])
def get_tracks_by_artist(artist: str):
    return db.run(
        """
        SELECT Track.Name as SongName, Artist.Name as ArtistName
        FROM Album
        LEFT JOIN Artist ON Album.ArtistId = Artist.ArtistId
        LEFT JOIN Track ON Track.AlbumId = Album.AlbumId
        WHERE Artist.Name LIKE :artist;
        """,
        parameters={"artist": f"%{artist}%"},
        include_columns=True
    )


@tool(description=TOOL_DESCRIPTIONS["check_for_songs"])
def check_for_songs(song_title: str):
    return db.run(
        """
        SELECT Name, Composer
        FROM Track 
        WHERE Name LIKE :title;
        """,
        parameters={"title": f"%{song_title}%"},
        include_columns=True
    )


# Customer-related tools
@tool(description=TOOL_DESCRIPTIONS["get_customer_info"])
def get_customer_info(customer_id: int):
    return db.run(
        """
        SELECT * 
        FROM Customer 
        WHERE CustomerID = :id;
        """,
        parameters={"id": customer_id},
    )


def create_agent():
    """
    Create a DeepAgent with all tools.
    The agent autonomously decides which tools to use based on the user's query.
    Config lives in agent_config.py — edit that file to tune the agent.
    """
    agent = create_deep_agent(
        model=ChatOpenAI(model=MODEL_NAME, temperature=TEMPERATURE),
        tools=[
            get_albums_by_artist,
            get_tracks_by_artist,
            check_for_songs,
            get_customer_info
        ],
        system_prompt=SYSTEM_PROMPT
    )

    return agent


# Main entry point
if __name__ == "__main__":
    print("=== SQL Support Bot with DeepAgents ===\n")
    print("Initializing agent...\n")

    agent = create_agent()

    print("Agent ready! Type 'quit' to exit.\n")

    # Interactive loop
    conversation_history = []

    while True:
        user_input = input("You: ")
        if user_input.lower() in ['quit', 'exit', 'q']:
            print("Goodbye!")
            break

        conversation_history.append({"role": "user", "content": user_input})

        # Invoke the agent
        result = agent.invoke({"messages": conversation_history})

        # Extract the latest AI response
        if result and "messages" in result:
            ai_message = result["messages"][-1]
            ai_content = ai_message.content if hasattr(ai_message, 'content') else str(ai_message)

            print(f"\nAssistant: {ai_content}\n")

            # Add to conversation history
            conversation_history.append({"role": "assistant", "content": ai_content})
