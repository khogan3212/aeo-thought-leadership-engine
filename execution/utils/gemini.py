"""One place that talks to Gemini. Every caller has an offline stand-in for when there is no key."""
import json
import os
import time

SUMMARY_MODELS = ("gemini-2.5-flash", "gemini-2.5-flash-lite")


def available():
    return bool(os.getenv("GOOGLE_API_KEY"))


def client():
    from google import genai  # imported here so the sample run does not need the package
    return genai.Client(api_key=os.environ["GOOGLE_API_KEY"])


def strip_fences(text):
    text = (text or "").strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[1] if "\n" in text else ""
        text = text.rsplit("```", 1)[0]
    return text.strip()


def _retryable(err):
    return any(code in str(err) for code in ("503", "429"))


def generate(prompt, models=SUMMARY_MODELS, config=None, attempts=3, api=None, sleep=time.sleep):
    """Text from the first model that answers, or None. Retries rate limits and overloads."""
    api = api or client()
    for model in models:
        for attempt in range(attempts):
            try:
                return api.models.generate_content(model=model, contents=prompt, config=config).text or ""
            except Exception as err:  # the SDK raises several error types
                if _retryable(err) and attempt < attempts - 1:
                    sleep(2 * (attempt + 1))
                    continue
                print(f"  [warn] {model}: {type(err).__name__}")
                break
    return None


def generate_json(prompt, **kwargs):
    """Parsed JSON from generate(), or None when there is no usable answer."""
    text = generate(prompt, **kwargs)
    if text is None:
        return None
    try:
        return json.loads(strip_fences(text))
    except json.JSONDecodeError:
        print("  [warn] the model did not return JSON")
        return None
