#!/usr/bin/env python3

import os
import django

# Set up Django
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
django.setup()

print("Testing post_content implementation...")

# Import our implementation
from newsletter.post_content import build
from play_sessions.models import PlaySession
from newsletter.access import get_or_create_draft

# Create a test session
session = PlaySession.objects.create(
    club__slug="test-club",
    title="Test Session",
    starts_at="2023-12-01T10:00:00",
    location="Test Location",
    notes="Test notes",
    cancelled=False,
)

# Create a draft issue
issue, _ = get_or_create_draft(session, "post")

# Build the document
doc = build(issue)

print("Document keys:", list(doc.keys()))
print("Document version:", doc.get("version"))
print("Document kind:", doc.get("kind"))
print("Document recap:", doc.get("recap")[:50] + "..." if doc.get("recap") else "None")
print("Document sections:", len(doc.get("sections", [])))

print("Implementation test completed successfully!")
