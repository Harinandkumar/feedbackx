from django.contrib import messages
from django.db.models import Avg, Count, Q
from django.shortcuts import redirect, render

from feedback.models import Feedback, FeedbackAnalysis

from .forms import ContactForm

FEATURES = [
    ("hash", "Feedback with a tracking ID", "Every submission gets a unique FBX-XXXXXXXX ID so nothing gets lost."),
    ("check2-circle", "Complaint status tracking", "Pending, In Progress, Resolved or Rejected, with replies from your team."),
    ("star", "Ratings, categories and types", "1 to 5 stars, eight categories, and feedback type (complaint, suggestion, appreciation, general)."),
    ("paperclip", "Private attachments", "Add a screenshot or document. Only the sender and administrators can open it."),
    ("bell", "Notifications", "In-app alerts when your feedback gets a reply or a status change."),
    ("bar-chart-line", "Admin dashboard", "Totals, sentiment, categories, ratings and daily trends in clear charts."),
    ("search", "Search and filters", "Find feedback by text, category, rating, status, priority and date."),
    ("journal-text", "Activity log", "Important actions are recorded so changes can be reviewed."),
]
AI_ITEMS = [
    ("Sentiment", "Marks feedback as positive, negative or neutral, with a short reason."),
    ("Priority suggestion", "Suggests low, medium, high or critical, with a recommended next step. Admins can override it."),
    ("Summaries", "Groups common complaints, praise and suggestions from real records."),
    ("Reply drafts", "Writes a polite first draft. An admin must review, edit and send it."),
    ("Improvement ideas", "Turns patterns in the data into concrete actions."),
    ("Ask the assistant", "Questions like 'Which category has the most complaints?' are answered from your own data using fixed, safe database queries."),
]
STEPS = [
    ("Submit", "Choose a category, rate your experience, describe the issue and add a file if needed."),
    ("Get your tracking ID", "You receive an ID such as FBX-AB12CD34 and can follow it from your dashboard."),
    ("Review and respond", "An administrator reads the feedback, sets a priority, replies and updates the status."),
    ("AI assists", "Sentiment, priority hints and summaries help the admin work faster. The admin decides."),
    ("Improve", "Charts and reports show trends, so the organization can fix the biggest problems first."),
]
FAQS = [
    ("Do I need an account to give feedback?", "Yes. An account lets you track your feedback with its ID and see replies. Registration needs only your name, email and a password."),
    ("What is a tracking ID?", "A unique code such as FBX-AB12CD34 given to every submission. You can find it in your dashboard and open the feedback from there."),
    ("Can I edit or delete my feedback?", "Yes, while it is still Pending and has no reply. After that, only administrators can change it."),
    ("Who can see my feedback and files?", "You and the administrators. Other users cannot open your feedback or attachments."),
    ("Does AI decide what happens to my complaint?", "No. AI only gives suggestions to administrators. A person reviews every complaint, and AI replies are never sent without approval."),
    ("Is the AI always on?", "If the AI service is unavailable, FeedBackX uses simple rule-based analysis and labels it that way. Nothing stops working."),
    ("What files can I attach?", "PDF, PNG, JPG, WEBP or TXT, up to the size shown on the form."),
    ("How long does a reply take?", "That depends on the organization running FeedBackX. You will get a notification when something changes."),
]


def home(request):
    """Landing page. The numbers shown are real counts from the database."""
    agg = Feedback.objects.aggregate(
        total=Count("id"), resolved=Count("id", filter=Q(status=Feedback.Status.RESOLVED)), avg=Avg("rating"))
    analysed = FeedbackAnalysis.objects.count()
    positive = FeedbackAnalysis.objects.filter(sentiment="positive").count()
    # Honest numbers only: "n/a" when there is nothing to average, never an invented value.
    stats = {
        "total": agg["total"], "resolved": agg["resolved"],
        "avg_rating": f"{agg['avg']:.1f} / 5" if agg["avg"] else "n/a",
        "positive_pct": f"{round(100 * positive / analysed)}%" if analysed else "n/a",
    }
    return render(request, "core/home.html", {"stats": stats, "features": FEATURES, "ai_items": AI_ITEMS, "steps": STEPS, "faqs": FAQS})


def about(request):
    return render(request, "core/about.html")


def contact(request):
    form = ContactForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Thanks! Your message has been received.")
        return redirect("core:contact")
    return render(request, "core/contact.html", {"form": form})


def error_403(request, exception=None):
    return render(request, "errors/403.html", status=403)


def error_404(request, exception=None):
    return render(request, "errors/404.html", status=404)


def error_500(request):
    return render(request, "errors/500.html", status=500)
