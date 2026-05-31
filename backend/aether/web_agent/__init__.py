"""Web Agent (Fase 3): navegação dirigida por LLM via Playwright."""

from aether.web_agent.base import IWebAgent, WebActionResult
from aether.web_agent.playwright_agent import PlaywrightWebAgent

__all__ = ["IWebAgent", "PlaywrightWebAgent", "WebActionResult"]
