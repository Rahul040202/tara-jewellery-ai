"""Basic integration checks for the configured Ollama connection and chat."""

import pytest

from app.llm.ollama_client import chat, load_model


@pytest.mark.asyncio
async def test_ollama_connection_model_load_and_chat():
    """Connect to Ollama, load the model, and verify a basic chat response."""
    await load_model()
    response = await chat(
        [
            {"role": "system", "content": "Reply briefly."},
            {"role": "user", "content": "Say hello."},
        ],
        options={"temperature": 0, "num_predict": 128},
    )
    print(f"Ollama chat response: {response}")
    assert response
