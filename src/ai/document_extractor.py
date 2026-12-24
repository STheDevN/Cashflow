"""Invoice and bill document field extraction helper (PRD Section 8.5 INV-08).

All extracted fields are strictly suggestions presented for human review and
confirmation before anything is saved to the database.
"""

from __future__ import annotations

import base64
import io
import json
import logging
import re
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Any

import requests

from src.ai.assistant import GROQ_CHAT_COMPLETIONS_URL
from src.config.settings import Settings, get_settings
from src.utils.dates import parse_date
from src.utils.money import ZERO, to_decimal

logger = logging.getLogger(__name__)

_EXTRACTION_PROMPT = """Extract structured fields from this business {doc_kind} document.
Return ONLY a valid JSON object (no markdown fences, no commentary) with these keys:
{{
  "invoice_number": string or null,
  "counterparty_name": string or null,
  "issue_date": "YYYY-MM-DD" or null,
  "due_date": "YYYY-MM-DD" or null,
  "subtotal": number or null,
  "tax_amount": number or null,
  "total_amount": number or null,
  "description": string or null,
  "notes": string or null
}}
Rules:
- Never guess or invent missing values; use null when a field is not clearly visible.
- For a customer invoice, counterparty_name is the customer/buyer billed.
- For a supplier bill/expense, counterparty_name is the vendor/supplier issuing the bill.
- Use numeric values without currency symbols or commas for subtotal, tax_amount, and total_amount.
"""


@dataclass
class ExtractedDocumentResult:
    invoice_number: str | None = None
    counterparty_name: str | None = None
    issue_date: date | None = None
    due_date: date | None = None
    subtotal: Decimal | None = None
    tax_amount: Decimal | None = None
    total_amount: Decimal | None = None
    description: str | None = None
    notes: str | None = None
    raw_text_preview: str = ""
    extractor_used: str = "manual_only"
    warnings: list[str] = field(default_factory=list)


def _strip_json_fences(raw: str) -> str:
    text = (raw or "").strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.IGNORECASE)
        text = re.sub(r"\s*```$", "", text)
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end != -1 and end > start:
        return text[start : end + 1]
    return text


def _safe_decimal(val: Any) -> Decimal | None:
    if val is None or val == "":
        return None
    try:
        dec = to_decimal(val)
        return dec if dec >= ZERO else None
    except ValueError:
        return None


def _safe_date(val: Any) -> date | None:
    if not val:
        return None
    try:
        return parse_date(str(val))
    except ValueError:
        return None


def parse_extracted_json(raw: str, extractor_used: str) -> ExtractedDocumentResult:
    """Parse an LLM JSON payload defensively into an ExtractedDocumentResult."""
    data = json.loads(_strip_json_fences(raw))
    if not isinstance(data, dict):
        raise ValueError("Extracted payload was not a JSON object.")

    subtotal = _safe_decimal(data.get("subtotal"))
    tax = _safe_decimal(data.get("tax_amount"))
    total = _safe_decimal(data.get("total_amount"))

    # Keep amounts consistent without fabricating tax.
    if subtotal is None and total is not None:
        subtotal = to_decimal(total - tax) if tax is not None and total >= tax else total
    if total is None and subtotal is not None:
        total = to_decimal(subtotal + (tax or ZERO))

    return ExtractedDocumentResult(
        invoice_number=str(data["invoice_number"]).strip() if data.get("invoice_number") else None,
        counterparty_name=str(data["counterparty_name"]).strip() if data.get("counterparty_name") else None,
        issue_date=_safe_date(data.get("issue_date")),
        due_date=_safe_date(data.get("due_date")),
        subtotal=subtotal,
        tax_amount=tax,
        total_amount=total,
        description=str(data["description"]).strip() if data.get("description") else None,
        notes=str(data["notes"]).strip() if data.get("notes") else None,
        extractor_used=extractor_used,
    )


def _extract_pdf_text(file_bytes: bytes) -> tuple[str, str | None]:
    """Extract embedded text from a PDF if pypdf is installed."""
    try:
        from pypdf import PdfReader  # optional dependency
    except ImportError:
        return "", (
            "PDF text extraction requires optional package `pypdf` (`pip install pypdf`). "
            "You can still attach this PDF and enter the details manually below."
        )

    try:
        reader = PdfReader(io.BytesIO(file_bytes))
        chunks = [page.extract_text() or "" for page in reader.pages[:6]]
        text = "\n".join(chunks).strip()
        if not text:
            return "", (
                "No embedded text was found in this PDF (it may be a scanned image). "
                "Upload a screenshot/image (PNG/JPG) for vision extraction, or enter details manually."
            )
        return text[:12000], None
    except Exception as exc:
        logger.warning("PDF text extraction failed: %s", type(exc).__name__)
        return "", "Could not read text from this PDF. You can still attach it and fill in fields manually."


def _regex_extract_from_text(text: str) -> ExtractedDocumentResult:
    """Conservative offline fallback extraction from raw text (never guesses missing values)."""
    inv_match = re.search(
        r"(?:invoice|inv|bill)\s*(?:no|number|#)[:.\s-]*([A-Z0-9][A-Z0-9/_-]{2,30})",
        text,
        flags=re.IGNORECASE,
    )
    date_matches = re.findall(r"\b(\d{4}-\d{2}-\d{2}|\d{2}[/-]\d{2}[/-]\d{4})\b", text)
    total_match = re.search(
        r"(?:grand\s*total|total\s*due|amount\s*due|total)\s*[:₹$€£\s]*([0-9,]+\.\d{2}|[0-9,]+)",
        text,
        flags=re.IGNORECASE,
    )

    issue_dt = _safe_date(date_matches[0]) if date_matches else None
    due_dt = _safe_date(date_matches[1]) if len(date_matches) > 1 else None
    total = _safe_decimal(total_match.group(1)) if total_match else None

    return ExtractedDocumentResult(
        invoice_number=inv_match.group(1).strip() if inv_match else None,
        issue_date=issue_dt,
        due_date=due_dt,
        subtotal=total,
        total_amount=total,
        raw_text_preview=text[:1000],
        extractor_used="local_text_regex",
        warnings=["Extracted using basic local text patterns — please carefully verify all fields before saving."],
    )


def _call_groq_vision(file_bytes: bytes, mime_type: str, doc_kind: str, settings: Settings) -> str:
    b64 = base64.b64encode(file_bytes).decode("ascii")
    headers = {
        "Authorization": f"Bearer {settings.groq_api_key.strip()}",  # type: ignore[union-attr]
        "Content-Type": "application/json",
    }
    payload = {
        "model": settings.groq_vision_model,
        "messages": [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": _EXTRACTION_PROMPT.format(doc_kind=doc_kind)},
                    {"type": "image_url", "image_url": {"url": f"data:{mime_type};base64,{b64}"}},
                ],
            }
        ],
        "temperature": 0.0,
        "max_tokens": 1200,
    }
    resp = requests.post(GROQ_CHAT_COMPLETIONS_URL, headers=headers, json=payload, timeout=45)
    if not resp.ok:
        raise RuntimeError(f"Groq Vision HTTP {resp.status_code}: {resp.text[:200]}")
    choices = resp.json().get("choices") or []
    content = (choices[0].get("message") or {}).get("content") if choices else None
    if not content:
        raise RuntimeError("Empty response from Groq Vision API.")
    return content


def _call_groq_text(text: str, doc_kind: str, settings: Settings) -> str:
    headers = {
        "Authorization": f"Bearer {settings.groq_api_key.strip()}",  # type: ignore[union-attr]
        "Content-Type": "application/json",
    }
    payload = {
        "model": settings.groq_model,
        "messages": [
            {
                "role": "user",
                "content": f"{_EXTRACTION_PROMPT.format(doc_kind=doc_kind)}\n\nDocument text:\n{text}",
            }
        ],
        "temperature": 0.0,
        "max_tokens": 1200,
    }
    resp = requests.post(GROQ_CHAT_COMPLETIONS_URL, headers=headers, json=payload, timeout=40)
    if not resp.ok:
        raise RuntimeError(f"Groq HTTP {resp.status_code}: {resp.text[:200]}")
    choices = resp.json().get("choices") or []
    content = (choices[0].get("message") or {}).get("content") if choices else None
    if not content:
        raise RuntimeError("Empty response from Groq API.")
    return content


def _call_gemini_multimodal(file_bytes: bytes, mime_type: str, doc_kind: str, settings: Settings) -> str:
    import google.generativeai as genai

    genai.configure(api_key=settings.gemini_api_key)
    model = genai.GenerativeModel(model_name=settings.gemini_model)
    resp = model.generate_content(
        [
            _EXTRACTION_PROMPT.format(doc_kind=doc_kind),
            {"mime_type": mime_type, "data": file_bytes},
        ]
    )
    text = getattr(resp, "text", None)
    if not text:
        raise RuntimeError("Empty response from Gemini API.")
    return text


def extract_document_fields(
    file_bytes: bytes,
    file_name: str,
    mime_type: str,
    *,
    doc_kind: str = "invoice",  # "invoice" | "bill/expense"
    allow_external_ai: bool = False,
    settings: Settings | None = None,
) -> ExtractedDocumentResult:
    """Attempt to extract fields from a PDF or image for human review."""
    cfg = settings or get_settings()
    provider = cfg.active_ai_provider if allow_external_ai else None

    if mime_type == "application/pdf":
        # Gemini supports direct PDF bytes; Groq parses extracted PDF text.
        if provider == "gemini":
            try:
                raw = _call_gemini_multimodal(file_bytes, mime_type, doc_kind, cfg)
                res = parse_extracted_json(raw, "gemini_pdf")
                res.warnings.append("Please review all AI-extracted fields before saving.")
                return res
            except Exception as exc:
                logger.warning("Gemini PDF extraction failed: %s", type(exc).__name__)

        text, pdf_warn = _extract_pdf_text(file_bytes)
        if not text:
            return ExtractedDocumentResult(
                extractor_used="manual_only",
                warnings=[pdf_warn or "Enter document fields manually below."],
            )

        if provider == "groq":
            try:
                raw = _call_groq_text(text, doc_kind, cfg)
                res = parse_extracted_json(raw, "groq_pdf_text")
                res.raw_text_preview = text[:1000]
                res.warnings.append("Please review all AI-extracted fields before saving.")
                return res
            except Exception as exc:
                logger.warning("Groq PDF text extraction failed: %s", exc)
                res = _regex_extract_from_text(text)
                res.warnings.append(f"Groq AI extraction failed ({str(exc)[:140]}).")
                return res

        res = _regex_extract_from_text(text)
        if not allow_external_ai and cfg.active_ai_provider:
            res.warnings.append(
                "External AI extraction is disabled. Enable consent under Settings → Privacy & Data for higher accuracy."
            )
        return res

    # Image upload (PNG / JPG / JPEG / WEBP)
    if mime_type.startswith("image/"):
        if not allow_external_ai:
            return ExtractedDocumentResult(
                extractor_used="manual_only",
                warnings=[
                    "Enable AI consent under Settings → Privacy & Data to auto-read uploaded invoice/bill images, "
                    "or fill in the details manually below to attach this image."
                ],
            )
        if provider == "groq":
            try:
                raw = _call_groq_vision(file_bytes, mime_type, doc_kind, cfg)
                res = parse_extracted_json(raw, "groq_vision")
                res.warnings.append("Please review all AI-extracted fields before saving.")
                return res
            except Exception as exc:
                logger.warning("Groq Vision extraction failed: %s", exc)
                return ExtractedDocumentResult(
                    extractor_used="manual_only",
                    warnings=[
                        f"Groq Vision extraction failed ({str(exc)[:160]}). "
                        "You can still attach this image and fill in the details manually below."
                    ],
                )
        if provider == "gemini":
            try:
                raw = _call_gemini_multimodal(file_bytes, mime_type, doc_kind, cfg)
                res = parse_extracted_json(raw, "gemini_vision")
                res.warnings.append("Please review all AI-extracted fields before saving.")
                return res
            except Exception as exc:
                logger.warning("Gemini Vision extraction failed: %s", type(exc).__name__)
                return ExtractedDocumentResult(
                    extractor_used="manual_only",
                    warnings=[
                        f"Gemini Vision extraction failed ({type(exc).__name__}). "
                        "You can still attach this image and fill in the details manually below."
                    ],
                )
        return ExtractedDocumentResult(
            extractor_used="manual_only",
            warnings=[
                "No external AI key configured (add GROQ_API_KEY or GEMINI_API_KEY in .env). "
                "You can still attach this image and fill in the fields manually below."
            ],
        )

    return ExtractedDocumentResult(
        extractor_used="manual_only",
        warnings=["Unsupported format for extraction. Please enter fields manually."],
    )
