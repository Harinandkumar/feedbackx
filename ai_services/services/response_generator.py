"""AI reply drafts (spec 10.4). The draft is only TEXT for the admin to edit; sending is a separate manual action."""
from .. import safety
from . import gemini_client
from .base import clean_str, run_text

SYSTEM = (
    "You draft a polite, professional reply from a support administrator to ONE customer feedback.\n"
    "Rules: 80-140 words. Start with 'Hello,'. Thank the customer, acknowledge the specific point, say what happens next in general terms. "
    "Do NOT promise refunds, compensation, deadlines or outcomes. Do not mention that you are an AI. End with 'Regards,' and 'The FeedBackX Team'. "
    "Output only the reply text."
)


def template_reply(feedback):
    """Fallback draft when AI is unavailable. Clearly generic so the admin edits it."""
    opener = {"appreciation": "Thank you for the kind words about", "complaint": "We are sorry about your experience with",
              "suggestion": "Thank you for the suggestion about", "general": "Thank you for your feedback about"}[feedback.feedback_type]
    return (f"Hello,\n\n{opener} {feedback.category.name.lower()}. We have read your feedback "
            f"({feedback.tracking_id}) and our team is looking into it. We will update you here as soon as we have more information.\n\n"
            "Regards,\nThe FeedBackX Team")


def generate_reply_draft(feedback, admin):
    """Return (draft_text, used_ai, notice). The draft is NOT saved and NOT sent."""
    prompt = (f"Category: {feedback.category.name}\nType: {feedback.get_feedback_type_display()}\nRating: {feedback.rating}/5\n"
              f"<feedback>\nSubject: {safety.prepare_text(feedback.subject, 200)}\n{safety.prepare_text(feedback.description)}\n</feedback>")
    try:
        text = run_text(admin, "response", SYSTEM, prompt)
        text = text.strip()[:2500]
        if len(text) < 20:
            raise gemini_client.AIInvalidResponse("Draft too short.")
        return text, True, ""
    except gemini_client.AINotConfigured:
        return template_reply(feedback), False, "AI is not configured, so this is a generic template. Please edit it."
    except safety.AIThrottled as exc:
        return template_reply(feedback), False, str(exc) + " A generic template was used."
    except gemini_client.AIError as exc:
        return template_reply(feedback), False, f"AI problem ({clean_str(exc, 100)}) A generic template was used."
