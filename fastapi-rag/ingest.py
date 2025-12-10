import os
import asyncio
from dotenv import load_dotenv
from qdrant_client import QdrantClient, models
from openai import OpenAI
from pathlib import Path
import re

# Load environment variables
load_dotenv()

# Configuration from environment variables
QDRANT_URL = os.getenv("QDRANT_URL")
QDRANT_API_KEY = os.getenv("QDRANT_API_KEY")
QDRANT_COLLECTION_NAME = os.getenv("QDRANT_COLLECTION_NAME")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
VECTOR_DIMENSION = 1536 # Must match the dimension in vector_db.py

# Initialize clients
qdrant_client = QdrantClient(
    url=QDRANT_URL,
    api_key=QDRANT_API_KEY,
)
openai_client = OpenAI(api_key=OPENAI_API_KEY)

async def create_qdrant_collection():
    """Ensures the Qdrant collection exists."""
    current_collections = qdrant_client.get_collections().collections
    if QDRANT_COLLECTION_NAME not in [c.name for c in current_collections]:
        qdrant_client.recreate_collection(
            collection_name=QDRANT_COLLECTION_NAME,
            vectors_config=models.VectorParams(size=VECTOR_DIMENSION, distance=models.Distance.COSINE),
        )
        print(f"Collection '{QDRANT_COLLECTION_NAME}' created.")
    else:
        print(f"Collection '{QDRANT_COLLECTION_NAME}' already exists.")

def get_embedding(text: str, model: str = "text-embedding-3-small") -> list[float]:
    """Generates embeddings for the given text using OpenAI's text-embedding-3-small model."""
    response = openai_client.embeddings.create(
        input=text,
        model=model
    )
    return response.data[0].embedding

def read_markdown_file(file_path: Path) -> str:
    """Reads content from a markdown file."""
    with open(file_path, 'r', encoding='utf-8') as f:
        return f.read()

def chunk_text(text: str, chunk_size: int = 1000, overlap: int = 100) -> list[str]:
    """Chunks text into smaller pieces with a specified overlap."""
    chunks = []
    start = 0
    while start < len(text):
        end = start + chunk_size
        chunk = text[start:end]
        chunks.append(chunk)
        start += chunk_size - overlap
    return chunks

async def ingest_document(file_path: Path):
    """Reads a markdown document, chunks it, generates embeddings, and upserts to Qdrant."""
    print(f"Processing {file_path}...")
    content = read_markdown_file(file_path)
    chunks = chunk_text(content)
    
    points = []
    for i, chunk in enumerate(chunks):
        embedding = get_embedding(chunk)
        payload = {
            "text": chunk,
            "source_file": str(file_path),
            "chunk_id": i
        }
        points.append(
            models.PointStruct(
                id=str(file_path.stem) + f"-{i}", # Unique ID for each chunk
                vector=embedding,
                payload=payload
            )
        )
    
    if points:
        qdrant_client.upsert(
            collection_name=QDRANT_COLLECTION_NAME,
            points=points
        )
        print(f"Upserted {len(points)} chunks from {file_path}")

async def main():
    await create_qdrant_collection()
    
    docs_path = Path("physical-ai-book/docs")
    markdown_files = list(docs_path.rglob("*.md"))
    
    for file_path in markdown_files:
        await ingest_document(file_path)

if __name__ == "__main__":
    asyncio.run(main())
