"""Script to manage screenshot page coverage."""

# Add accounts:review_inbox to PAGES
PAGES = [
    # ... existing pages ...
    "accounts-review-inbox",
]

# Add accounts:review_inbox_preview and accounts:review_inbox_decide to EXCLUDED
EXCLUDED = [
    # ... existing excluded pages ...
    "accounts:review_inbox_preview",
    "accounts:review_inbox_decide",
]
