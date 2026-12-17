from django.test import Client
from django.urls import reverse


def debug_test():
    client = Client()
    # Create a club and user first
    from player_characters.models import Club, Character
    from accounts.models import Membership, User

    # Create a user
    user = User.objects.create_user(username="testuser", password="testpass")

    # Create a club
    club = Club.objects.create(slug="club-a", name="Club A")

    # Create a membership
    membership = Membership.objects.create(user=user, club=club)

    # Create a character
    character = Character.objects.create(name="Test", club=club, owner=membership)

    # Log in
    client.login(username="testuser", password="testpass")

    # Create a character
    response = client.post(
        reverse("characters:create", kwargs={"club_slug": club.slug}),
        {
            "name": "Test",
            "level": 1,
            "strength": 10,
            "dexterity": 10,
            "constitution": 10,
            "intelligence": 10,
            "wisdom": 10,
            "charisma": 10,
        },
    )

    print(f"Response status: {response.status_code}")
    print(f"Response redirect: {response}")
    if hasattr(response, "content"):
        html = response.content.decode()
        print(f'\'id="ability-help" count: {html.count('id="ability-help"')}')
        print(
            f"'Whole number from 1 to 30. Leave blank until you choose.' count: {html.count('Whole number from 1 to 30. Leave blank until you choose.')}"
        )
        print("First 500 chars of HTML:")
        print(html[:500])


if __name__ == "__main__":
    debug_test()
