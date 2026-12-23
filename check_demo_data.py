#!/usr/bin/env python3

import os
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'west_marches_game_tracker_app.config.settings')

import django
django.setup()

from accounts.models import Club
from play_sessions.models import PlaySession, SessionAttendance
from accounts.models import User
from play_sessions.core import from_club_local
from datetime import timedelta

# Get demo club
club = Club.objects.get(slug='demo')
print(f"Club: {club.name}")

# Get demo user alice
alice = User.objects.get(email='alice@example.com')
print(f"Alice user: {alice.display_name}")

# Check sessions played by alice
membership = club.memberships.get(user=alice)
print(f"Alice's membership: {membership}")

# Get all sessions for this club
sessions = PlaySession.objects.filter(club=club)
print(f"Total sessions in club: {sessions.count()}")

# Check attendance for alice
attendance_count = 0
for session in sessions:
    attendance = SessionAttendance.objects.filter(session=session, character__user=alice)
    if attendance.exists():
        attendance_count += 1
        print(f"  Session '{session.title}': attended ({attendance_count})")

print(f"Alice has attended {attendance_count} sessions")

# Check if there are any locked milestones
locked_milestones = PlaySession.objects.filter(
    club=club
).values('milestone_count', 'milestone_label')  # This won't work directly

# Let's check the actual milestones data through the dashboard provider logic
from play_sessions.last_session import build, latest_ended_session

# Get the latest session for the club
latest_session = latest_ended_session(club, None)
print(f"Latest ended session: {latest_session}")

if latest_session:
    # Build context to see milestones
    context = build(club, None, None, None)  # This is complex, let's simplify
    print("Need to check actual milestone data...")
    
    # Let's just check if there are any PlaySession records with attendance
    sessions_with_attendance = PlaySession.objects.filter(
        club=club
    ).annotate(
        attendance_count=models.Count('attendance')
    ).order_by('-attendance_count')
    
    for session in sessions_with_attendance[:5]:  # Check first 5
        print(f"  Session '{session.title}': {session.attendance_count} attendances")