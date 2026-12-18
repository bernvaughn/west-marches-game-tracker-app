import sys

file_path = "play_sessions/report.py"

with open(file_path, "r") as f:
    lines = f.readlines()

# Find the function definition line
start_line = None
for i, line in enumerate(lines):
    if line.strip() == "def character_rows(club, qs):":
        start_line = i
        break

if start_line is None:
    print("Function definition not found")
    sys.exit(1)

# Find the return line (the line that contains 'return rows')
return_line = None
for i in range(start_line, len(lines)):
    if "return rows" in lines[i]:
        return_line = i
        break

if return_line is None:
    print("Return line not found")
    sys.exit(1)

# Determine the slice to replace: from line after the docstring (start_line+1) to return_line (inclusive)
# But we need to keep the docstring line (start_line+1) and the function definition line (start_line)
# So we replace lines from start_line+1 up to return_line (inclusive)
# However we also need to keep the return line itself (which is part of the function body)
# Actually we want to replace everything from the docstring line (start_line+1) to the return line (return_line)
# Let's define start_replace = start_line+1 (docstring line)
# end_replace = return_line (inclusive)

start_replace = start_line + 1
end_replace = return_line

# Create new body
new_body = [
    '    """Group played sessions by character: name, owner, distinct session count."""\n',
    "    # Count sessions per character in the given queryset\n",
    "    counts = dict(\n",
    '        qs.values("character_id")\n',
    '        .annotate(n=Count("session_id", distinct=True))\n',
    '        .values_list("character_id", "n")\n',
    "    )\n",
    "    # Get characters that are either not archived or have played sessions in range\n",
    "    from django.db.models import Q\n",
    "    chars = Character.objects.for_club(club).filter(\n",
    "        Q(archived_at__isnull=True) | Q(pk__in=list(counts))\n",
    '    ).select_related("owner__user")\n',
    "    # Build rows preserving the order of the queryset, then sort\n",
    "    rows = []\n",
    "    for item in qs.values(\n",
    '        "character_id", "character__name", "character__owner__user__display_name", "character__owner__user__email"\n',
    "    ):\n",
    "        rows.append(\n",
    "            {\n",
    '                "character_id": item["character_id"],\n',
    '                "name": item["character__name"],\n',
    '                "owner": _owner_display(\n',
    '                    item["character__owner__user__display_name"],\n',
    '                    item["character__owner__user__email"],\n',
    "                ),\n",
    '                "sessions": counts.get(item["character_id"], 0),\n',
    "            }\n",
    "        )\n",
    "    # Sort by sessions descending, then name case-insensitively\n",
    '    rows.sort(key=lambda r: (-r["sessions"], r["name"].casefold()))\n',
    "    return rows\n",
]

# Replace the lines
del lines[start_replace : end_replace + 1]  # include return line
# Insert new body after the function definition line
lines[start_line + 1 : start_line + 1] = new_body

# Write back
with open(file_path, "w") as f:
    f.writelines(lines)

print("Function body updated")
