"""Invite several people at once from a pasted list.

`check` parses and tests every line before anything is written. `run` then uses the single-invite
path for each line inside one transaction. Any problem stops the whole batch.
"""

import re
from dataclasses import dataclass

from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import transaction
from django.db.models.functions import Lower

from . import invites
from .models import JoinRequest, Membership, User
from .passwords import discard_temporary_password, get_or_create_member
from .plan_limits import LimitReached, require_room

MAX_LINES = 50
MAX_NAME = 100

NEW = "new"
OFFER = "offer"
MEMBER = "member"

_ANGLE = re.compile(r"^(?P<name>.*?)\s*<(?P<email>[^<>]*)>\s*$")


class BatchRefused(Exception):
    """The batch cannot run. `errors` hold (line number, text); `plan_notice` is a plan text."""

    def __init__(self, errors=(), plan_notice=""):
        self.errors = list(errors)
        self.plan_notice = plan_notice
        super().__init__("Batch refused")


@dataclass
class ParsedLine:
    number: int
    email: str
    name: str = ""
    kind: str = NEW


@dataclass
class LineResult:
    email: str
    name: str
    outcome: str
    detail: str = ""
    temp_password: str = ""


def _clean_name(name):
    return name.strip().strip("\"'").strip()


def parse_lines(text):
    """Return (parsed lines, errors). Blank lines are skipped; numbers are the pasted ones."""
    parsed, errors, seen = [], [], {}
    count = 0
    for number, raw in enumerate((text or "").splitlines(), start=1):
        line = raw.strip()
        if not line:
            continue
        count += 1
        if count > MAX_LINES:
            errors.append((number, f"Add at most {MAX_LINES} people at a time."))
            break
        match = _ANGLE.match(line)
        if match:
            name, email = _clean_name(match["name"]), match["email"].strip()
        elif "," in line:
            email, _, name = line.partition(",")
            email, name = email.strip(), _clean_name(name)
        else:
            email, name = line, ""
        email = email.lower()
        try:
            validate_email(email)
        except ValidationError:
            errors.append((number, f"{line} is not an email address."))
            continue
        if len(name) > MAX_NAME:
            errors.append((number, f"The name is longer than {MAX_NAME} characters."))
            continue
        if email in seen:
            errors.append((number, f"{email} repeats line {seen[email]}."))
            continue
        seen[email] = number
        parsed.append(ParsedLine(number, email, name))
    return parsed, errors


def check(club, text):
    """Parse the text and test every line. Return the parsed lines or raise BatchRefused."""
    parsed, errors = parse_lines(text)
    if not parsed and not errors:
        errors.append((0, "Add at least one email address."))
    if errors:
        raise BatchRefused(errors)
    emails = [p.email for p in parsed]
    accounts = {
        u.email_lower: u
        for u in User.objects.annotate(email_lower=Lower("email")).filter(email_lower__in=emails)
    }
    member_ids = set(
        Membership.objects.current()
        .filter(club=club, user__in=accounts.values())
        .values_list("user_id", flat=True)
    )
    link_asked = set(
        JoinRequest.objects.filter(
            club=club,
            user__in=accounts.values(),
            status=JoinRequest.Status.PENDING,
            source=JoinRequest.Source.LINK,
        ).values_list("user_id", flat=True)
    )
    for line in parsed:
        user = accounts.get(line.email)
        if user is None:
            line.kind = NEW
        elif user.pk in member_ids:
            line.kind = MEMBER
        elif user.email_unconfirmed_since is not None:
            errors.append((line.number, f"{line.email} has not confirmed their email yet."))
        elif user.pk in link_asked:
            errors.append(
                (line.number, f"{line.email} asked to join. Approve it on Waiting to join.")
            )
        else:
            line.kind = OFFER
    if errors:
        raise BatchRefused(errors)
    new_people = sum(1 for p in parsed if p.kind != MEMBER)
    if new_people:
        try:
            require_room(club, "players", new_people)
        except LimitReached as exc:
            raise BatchRefused(plan_notice=exc.message) from exc
    return parsed


def run(club, parsed, *, role, created_by, send_welcome, queue_welcome, send_offer):
    """Invite every checked line in one transaction. Return a list of LineResult.

    `queue_welcome(user)` returns (status, reason). `send_offer(offer)` sends the offer email.
    Emails go out only after the transaction commits, so a rollback sends none.
    """
    flags = {"is_game_master": role == "gm", "is_club_admin": role == "admin"}
    results = []
    try:
        with transaction.atomic():
            for line in parsed:
                results.append(
                    _invite_one(
                        club, line, flags, created_by, send_welcome, queue_welcome, send_offer
                    )
                )
    except LimitReached as exc:
        raise BatchRefused(plan_notice=exc.message) from exc
    except invites.InviteError as exc:
        raise BatchRefused([(0, exc.message)]) from exc
    return results


def _invite_one(club, line, flags, created_by, send_welcome, queue_welcome, send_offer):
    email, name = line.email, line.name
    if line.kind == MEMBER:
        return LineResult(email, name, "Already a member")
    if line.kind == OFFER:
        offer = invites.offer_by_email(club, email, created_by=created_by, **flags)
        send_offer(offer)
        return LineResult(
            email,
            name,
            "Offered to an existing account",
            "They will see the invitation when they sign in.",
        )
    membership, temp = get_or_create_member(club, email, name, **flags)
    if send_welcome:
        status, reason = queue_welcome(membership.user)
        if status == "queued":
            if temp is not None:
                discard_temporary_password(membership.user)
            return LineResult(email, name, "Invited", f"Sign-in link queued for {email}.")
        detail = f"Could not send the sign-in link: {reason}. Use this temporary password."
        return LineResult(email, name, "Invited", detail, temp)
    return LineResult(email, name, "Invited", "Use this temporary password.", temp)
