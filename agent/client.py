"""Claude API wrapper.

- The API key is read from settings (environment / .env) here and nowhere else.
- The SDK already retries rate limits (429), server errors (5xx) and network errors
  with exponential backoff; we set the retry count and a timeout.
- SDK exceptions are turned into AgentError with a message a business user can read.
"""

import anthropic

from config import settings

# On a safety decline, the API re-runs the request on a recommended fallback model
# inside the same call, instead of returning an empty refusal.
FALLBACK_BETA = "server-side-fallback-2026-07-01"


class AgentError(RuntimeError):
    """A problem talking to the AI service. The message is safe to show in the UI."""


def create_client() -> anthropic.Anthropic:
    """A configured client. Raises settings.MissingApiKeyError when no key is set."""
    return anthropic.Anthropic(api_key=settings.get_anthropic_api_key(), timeout=90.0, max_retries=3)


def create_message(client, *, system: str, messages: list, tools: list[dict] | None = None):
    """One Messages API call with our defaults. Returns the SDK response object.

    tools may be empty (a plain question/answer call, e.g. Company Research analysis).
    """
    extra = {"tools": tools} if tools else {}
    try:
        return client.beta.messages.create(
            model=settings.CHAT_MODEL,
            max_tokens=16000,
            system=system,
            messages=messages,
            **extra,
            output_config={"effort": settings.CHAT_EFFORT},
            betas=[FALLBACK_BETA],
            fallbacks="default",
        )
    # Most specific errors first, so each gets the right advice.
    except anthropic.AuthenticationError as exc:
        raise AgentError("The API key was rejected. Check ANTHROPIC_API_KEY in your .env file.") from exc
    except anthropic.PermissionDeniedError as exc:
        raise AgentError("This API key is not allowed to use the selected model.") from exc
    except anthropic.NotFoundError as exc:
        raise AgentError(f"Model '{settings.CHAT_MODEL}' was not found. Check CHAT_MODEL.") from exc
    except anthropic.RateLimitError as exc:
        raise AgentError("The AI service is busy (rate limit). Wait a minute and try again.") from exc
    except anthropic.BadRequestError as exc:
        raise AgentError(f"The request was rejected by the AI service: {exc.message}") from exc
    except anthropic.APITimeoutError as exc:
        raise AgentError("The AI service took too long to answer. Try a narrower question.") from exc
    except anthropic.APIConnectionError as exc:
        raise AgentError("Could not reach the AI service. Check your internet connection.") from exc
    except anthropic.APIStatusError as exc:
        raise AgentError(f"The AI service returned an error ({exc.status_code}). Try again later.") from exc
