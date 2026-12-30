import json

from tenacity import retry, stop_after_attempt, wait_exponential

from app.config import get_settings

def generator(override):
    if override is not None:
        return override
    if get_settings().GOOGLE_AI_STUDIO_API_KEY:
        return generate

def parse_json(text):
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end < start:
        raise ValueError("expected a JSON object")
    return json.loads(text[start:end+1])

@retry(stop=stop_after_attempt(3), wait=wait_exponential(max=8), reraise=True)
def _invoke(model, prompt):
    return model.invoke(prompt).content

def generate(prompt, api_key=None, model=None, max_output_tokens=2048, temperature=0.4):
    settings = get_settings()
    key = api_key or settings.GOOGLE_AI_STUDIO_API_KEY
    if not key:
        raise RuntimeError("GOOGLE_AI_STUDIO_API_KEY is not set")

    from langchain_google_genai import ChatGoogleGenerativeAI
    llm = ChatGoogleGenerativeAI(
        api_key=key, model=model or settings.GEMINI_MODEL,
        max_output_tokens=max_output_tokens, temperature=temperature
    )
    text = _invoke(llm, prompt)
    if isinstance(text, list):
        return "".join(item if isinstance(item, str) else item.get("text", "") for item in text)
    return text
