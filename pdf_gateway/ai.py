"""KI-Klassifizierung ohne UI: Anfrage an Ollama (lokal) oder Gemini und
Auswertung der Antwort zu Kategorie und Dateiname.
"""
from __future__ import annotations

import base64
import json
import re
from typing import Any

import requests

from .constants import CATEGORIES
from .util import fix_date_format, sanitize_filename

PROVIDER_OLLAMA: str = "ollama"
PROVIDER_GEMINI: str = "gemini"

# Fest auf den eigenen Rechner: bei "lokal" verlässt kein Dokument den PC.
OLLAMA_URL: str = "http://127.0.0.1:11434"
OLLAMA_DEFAULT_MODEL: str = "gemma4:12b"

_FALLBACK_CATEGORY: str = "Information"

PROMPT: str = (
    'Analysiere die gezeigte Seite (Deckblatt) eines Dokuments. Falls es sich um ein '
    'gebündeltes Dokument mit mehreren Belegen handelt, ist ausschließlich der erste '
    'Beleg auf dem Deckblatt relevant – ignoriere alle weiteren. '
    'Gib NUR ein einzelnes JSON-Objekt zurück, ohne Erklärungen und ohne Array: '
    '{{"kategorie": "...", "datum": "JJJJ-MM-TT", "aussteller": "...", "betrag": "..."}}. '
    'Erlaubte Kategorien: {cats}.'
).format(cats=CATEGORIES[1:])

_OLLAMA_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "kategorie": {"type": "string", "enum": CATEGORIES[1:]},
        "datum": {"type": "string"},
        "aussteller": {"type": "string"},
        "betrag": {"type": "string"},
    },
    "required": ["kategorie", "datum", "aussteller", "betrag"],
}

# Platzhalter, die Modelle statt einer fehlenden Angabe als Text liefern.
_EMPTY_VALUES: frozenset[str] = frozenset({
    "", "-", "--", "?", "null", "none", "nil", "n/a", "na", "unbekannt",
    "unknown", "keine angabe", "nicht angegeben", "nicht vorhanden",
    "jjjj-mm-tt", "...",
})


class OllamaError(Exception):
    """Fehler beim Zugriff auf Ollama. Die Meldung ist für den Nutzer gedacht.

    ``fatal`` heißt: weitere Dateien zu versuchen ist sinnlos.
    """

    def __init__(self, message: str, fatal: bool = False) -> None:
        super().__init__(message)
        self.fatal = fatal


# ---------------------------------------------------------------- Ollama

def _ollama_request(method: str, path: str, timeout: float, **kwargs: Any) -> Any:
    session = requests.Session()
    # Keine Proxy-Einstellungen aus der Umgebung: die Anfrage bleibt auf dem PC.
    session.trust_env = False
    try:
        resp = session.request(
            method, OLLAMA_URL + path,
            timeout=(5, timeout), allow_redirects=False, **kwargs,
        )
    except requests.exceptions.ReadTimeout as exc:
        raise OllamaError(
            f"Ollama hat nach {int(timeout)} Sekunden nicht geantwortet."
        ) from exc
    except requests.exceptions.RequestException as exc:
        raise OllamaError(
            "Ollama ist nicht erreichbar.\n"
            "Bitte Ollama starten und die KI-Analyse erneut ausführen.",
            fatal=True,
        ) from exc
    finally:
        session.close()

    try:
        body = resp.json()
    except ValueError:
        body = None
    if resp.status_code != 200 or not isinstance(body, dict):
        detail = body.get("error") if isinstance(body, dict) else resp.text[:200]
        raise OllamaError(f"Ollama meldet einen Fehler ({resp.status_code}):\n{detail}")
    return body


def check_ollama(model: str) -> None:
    """Prüft vor dem Stapellauf, ob Ollama läuft und das Modell installiert ist."""
    body = _ollama_request("GET", "/api/tags", timeout=10)
    installed = {str(m.get("name", "")) for m in body.get("models", [])}
    if model not in installed and f"{model}:latest" not in installed:
        raise OllamaError(
            f"Das Modell „{model}“ ist in Ollama nicht installiert.\n"
            f"Installieren mit:  ollama pull {model}",
            fatal=True,
        )


def analyze_ollama(img_bytes: bytes, model: str) -> Any:
    """Schickt eine Seite (JPEG) an Ollama und liefert die JSON-Antwort."""
    body = _ollama_request(
        "POST", "/api/chat",
        timeout=300,  # das erste Laden des Modells kann dauern
        json={
            "model": model,
            "stream": False,
            "think": False,
            "format": _OLLAMA_SCHEMA,
            "options": {"temperature": 0, "num_ctx": 8192},
            "keep_alive": "3m",
            "messages": [{
                "role": "user",
                "content": PROMPT,
                "images": [base64.b64encode(img_bytes).decode("ascii")],
            }],
        },
    )
    content = (body.get("message") or {}).get("content", "")
    try:
        return json.loads(content)
    except ValueError as exc:
        raise OllamaError("Ollama hat keine auswertbare Antwort geliefert.") from exc


# ---------------------------------------------------------------- Gemini

def create_gemini_client(api_key: str) -> Any:
    # Lazy-Import: google-genai ist eine schwere Dependency,
    # bei jedem Programmstart vermeiden wir den Import.
    from google import genai

    return genai.Client(api_key=api_key)


def analyze_gemini(client: Any, img_bytes: bytes, model: str) -> Any:
    from google.genai import types

    resp = client.models.generate_content(
        model=model,
        contents=[types.Part.from_bytes(data=img_bytes, mime_type="image/jpeg"), PROMPT],
        config=types.GenerateContentConfig(response_mime_type="application/json"),
    )
    return json.loads(resp.text)


# ---------------------------------------------------------------- Auswertung

def _clean_value(value: Any) -> str:
    """Liefert den Wert als Text, fehlende Angaben als Leerstring."""
    if value is None:
        return ""
    text = str(value).strip()
    return "" if text.lower() in _EMPTY_VALUES else text


def parse_amount(value: Any) -> float:
    """Liest einen Betrag wie ``1.286,45``, ``238,00 EUR`` oder ``1,286.45``.

    Liefert 0.0, wenn kein Betrag erkennbar ist.
    """
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return abs(float(value))

    # Zahlen im Text; Leerzeichen/Apostroph nur als Tausendertrenner zulassen.
    tokens = re.findall(
        r"\d+(?:[.,'’]\d+|[   ]\d{3}(?!\d))*",
        _clean_value(value),
    )
    if not tokens:
        return 0.0
    # Bei mehreren Zahlen ("19 % ... 74,31") die mit Nachkommastellen nehmen.
    token = next((t for t in tokens if re.search(r"[.,]\d{2}$", t)), tokens[0])
    token = re.sub(r"[^0-9.,]", "", token)

    # Der letzte Trenner ist das Dezimalzeichen – außer es folgen genau drei
    # Ziffern, dann ist es ein Tausendertrenner ("1.286" = 1286).
    last = max(token.rfind("."), token.rfind(","))
    if last >= 0 and len(token) - last - 1 != 3:
        whole = re.sub(r"[.,]", "", token[:last])
        return float(f"{whole}.{token[last + 1:]}")
    return float(re.sub(r"[.,]", "", token))


def parse_result(res: Any) -> tuple[str, str] | None:
    """Macht aus der Modellantwort ``(kategorie, dateiname)``.

    Liefert None, wenn die Antwort nichts Verwertbares enthält.
    """
    if isinstance(res, list):
        res = res[0] if res else None
    if not isinstance(res, dict) or not res:
        return None

    raw_cat = _clean_value(res.get("kategorie")).lower()
    cat = next((c for c in CATEGORIES[1:] if c.lower() == raw_cat), _FALLBACK_CATEGORY)

    date = _clean_value(res.get("datum"))
    date = sanitize_filename(fix_date_format(date)) if date else ""
    if date == "Unbenannt":
        date = ""
    issuer = _clean_value(res.get("aussteller"))
    issuer = (sanitize_filename(issuer) if issuer else "") or "Unbenannt"
    amount = parse_amount(res.get("betrag"))

    parts = [p for p in (date, issuer) if p]
    if amount > 0:
        parts.append(f"{str(amount).replace('.', '-')}EUR")
    return cat, sanitize_filename(f"{cat}_-_" + "_".join(parts))
