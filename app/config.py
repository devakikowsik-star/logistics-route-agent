import os
from dataclasses import dataclass
from dotenv import load_dotenv

load_dotenv(override=True)
os.environ.setdefault("GOOGLE_GENAI_USE_VERTEXAI", "False")  # Gemini API key only

@dataclass
class AgentConfig:
    # Reads model from environment GEMINI_MODEL. Default gemini-2.5-flash (the 1.5 family is retired and returns 404). Use gemini-2.5-flash-lite for tighter free-tier quota.
    model: str = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
    mcp_server_port: int = 8090
    max_iterations: int = 3
    pii_redaction_enabled: bool = True
    injection_detection_enabled: bool = True

config = AgentConfig()

# Rate limit mitigation and automatic retry for free tier:
# Sub-agents and orchestrator make many API calls in parallel/quick succession.
# 1. We check _is_wrapped to prevent recursive wrapping loops during hot-reloads.
# 2. We pace requests with a 13-second sleep to stay under the 5 RPM limit.
# 3. We catch 503 (UNAVAILABLE) and 429 (RESOURCE_EXHAUSTED) errors and retry with exponential backoff.
import asyncio
import logging
from google.adk.models import Gemini

logger = logging.getLogger("wrapped_gemini")

if not hasattr(Gemini, "_is_wrapped"):
    original_generate_content_async = Gemini.generate_content_async

    async def wrapped_generate_content_async(self, llm_request, stream=False):
        max_attempts = 5
        base_delay = 13.0
        
        for attempt in range(max_attempts):
            try:
                responses = []
                async for response in original_generate_content_async(self, llm_request, stream):
                    responses.append(response)
                
                for resp in responses:
                    yield resp
                return
                
            except Exception as e:
                error_msg = str(e)
                is_retryable = any(code in error_msg for code in ["503", "429", "UNAVAILABLE", "RESOURCE_EXHAUSTED"])
                
                if is_retryable and attempt < max_attempts - 1:
                    wait_time = 15.0 * (attempt + 1)
                    logger.warning(
                        "Gemini API returned error: %s. Retrying in %s seconds (attempt %s/%s)...",
                        error_msg.replace('\n', ' '), wait_time, attempt + 1, max_attempts
                    )
                    await asyncio.sleep(wait_time)
                else:
                    raise e

    Gemini.generate_content_async = wrapped_generate_content_async
    Gemini._is_wrapped = True


