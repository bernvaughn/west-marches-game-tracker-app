"""Original questions for the four personality fields on each default background."""

from .models import PROMPT_FIELDS

GENERAL_PROMPTS = {
    "personality_traits": [
        "What do you do first when you arrive somewhere new?",
        "How can a friend tell when you are excited?",
    ],
    "ideals": [
        "What would you stand up for even if you stood alone?",
        "What do you hope others learn from you?",
    ],
    "bonds": [
        "Who would you travel a long way to see again?",
        "What do you carry that reminds you of home?",
    ],
    "flaws": [
        "What mistake do you keep making?",
        "When is it hard for you to ask for help?",
    ],
}


def prompts_for(background):
    if background is None:
        return GENERAL_PROMPTS
    return {
        field: background.prompt_lines(field) or GENERAL_PROMPTS[field] for field in PROMPT_FIELDS
    }


BACKGROUND_PROMPTS = {
    "Acolyte": {
        "personality_traits": (
            "What do you whisper when you light a candle?",
            "How do you greet someone who comes in out of the rain?",
        ),
        "ideals": (
            "What should anyone be able to ask of a temple?",
            "Which teaching would you defend in public?",
        ),
        "bonds": (
            "Who saved you a seat at your first service?",
            "What small shrine do you hope to visit again?",
        ),
        "flaws": (
            "Whose prayers do you find easy to ignore?",
            "When do you mistake a coincidence for a sign?",
        ),
    },
    "Artisan": {
        "personality_traits": (
            "What do you turn over in your hands while you think?",
            "How do you sign your work?",
        ),
        "ideals": (
            "What makes a repair worth more than a new piece?",
            "What skill should every child get to learn?",
        ),
        "bonds": (
            "Who still uses the first thing you made?",
            "Whose tool do you keep sharp even now?",
        ),
        "flaws": (
            "What tiny detail makes you miss a deadline?",
            "How do you react when someone fixes your work?",
        ),
    },
    "Charlatan": {
        "personality_traits": (
            "What name slips out when a stranger introduces themselves?",
            "How does your voice change when you put on a disguise?",
        ),
        "ideals": (
            "What truth do you think everyone deserves to hear?",
            "Where do you draw the line when playing a trick?",
        ),
        "bonds": (
            "Who knows you by your real name?",
            "Who still sends letters to someone you made up?",
        ),
        "flaws": (
            "What lie has grown too big to take back?",
            "When does a quiet room tempt you to invent a story?",
        ),
    },
    "Criminal": {
        "personality_traits": (
            "What do you notice about a lock at a glance?",
            "How do you signal a friend across a crowded room?",
        ),
        "ideals": (
            "What would make you walk away from an easy job?",
            "Who deserves a fresh start after a crime?",
        ),
        "bonds": (
            "Who kept your secret when it cost them a job?",
            "What did you take that you hope to return?",
        ),
        "flaws": (
            "What makes you suspect a friend is setting you up?",
            "When do you hide things even from your friends?",
        ),
    },
    "Entertainer": {
        "personality_traits": (
            "How do you warm up before telling a story?",
            "What do you do with your hands when all eyes turn to you?",
        ),
        "ideals": (
            "Whose stories deserve a bigger crowd?",
            "What would you risk to give someone a good laugh?",
        ),
        "bonds": (
            "Who clapped for you when the room went quiet?",
            "What town keeps asking you to come back for one last show?",
        ),
        "flaws": (
            "How do you spoil a surprise when you get excited?",
            "When does a joke go too far for your friends?",
        ),
    },
    "Farmer": {
        "personality_traits": (
            "What do you check before the sun comes up?",
            "How do you tell that rain is on the way?",
        ),
        "ideals": (
            "How should a village share a small harvest?",
            "What land would you fight to keep open to everyone?",
        ),
        "bonds": (
            "Who helped you bring in the last crop before a storm?",
            "What seeds from home do you carry in your pocket?",
        ),
        "flaws": (
            "What do you save long after it goes bad?",
            "When do you push tired friends to keep working?",
        ),
    },
    "Guard": {
        "personality_traits": (
            "Where do you sit when you walk into an inn?",
            "What keeps you awake on a long watch?",
        ),
        "ideals": (
            "What makes a rule worth enforcing?",
            "Who should get through the gate after dark?",
        ),
        "bonds": (
            "Who brought you hot food on cold nights?",
            "What street do you still check on your way through town?",
        ),
        "flaws": (
            "Who do you judge too quickly at the gate?",
            "What noise makes you raise a false alarm?",
        ),
    },
    "Guide": {
        "personality_traits": (
            "What do you point out on an easy stretch of trail?",
            "How do you set the pace for a new group?",
        ),
        "ideals": (
            "What part of the woods should stay off every map?",
            "When is it right to turn a whole group around?",
        ),
        "bonds": (
            "Who taught you to read tracks in the mud?",
            "Which trail do you keep clear for someone else?",
        ),
        "flaws": (
            "How do you cover up a wrong turn?",
            "What kind of shortcut keeps getting you into trouble?",
        ),
    },
    "Hermit": {
        "personality_traits": (
            "What sound breaks the silence in your camp each morning?",
            "How do you spend your first hour alone in a new place?",
        ),
        "ideals": (
            "What is worth coming out of hiding for?",
            "What should people be free to keep private?",
        ),
        "bonds": (
            "Who left food by your door all winter?",
            "What place do you trust someone else to guard while you travel?",
        ),
        "flaws": (
            "When do you slip away without telling anyone?",
            "What simple request feels like too much company?",
        ),
    },
    "Merchant": {
        "personality_traits": (
            "What do you ask about first at a new market?",
            "How do you mark the end of a good deal?",
        ),
        "ideals": (
            "What should stay cheap even when supplies run low?",
            "What promise matters more than a signed contract?",
        ),
        "bonds": (
            "Who lent you the money for your first cart?",
            "Which town still counts on your deliveries?",
        ),
        "flaws": (
            "What do you buy even when your pack is full?",
            "When do you start bargaining with friends?",
        ),
    },
    "Noble": {
        "personality_traits": (
            "How do you introduce yourself far from home?",
            "What table manners follow you to the campfire?",
        ),
        "ideals": (
            "What should a family name stand for?",
            "What duty would you keep if you lost your title?",
        ),
        "bonds": (
            "Who taught you how to sneak out of a banquet?",
            "Whose portrait did you take when you left home?",
        ),
        "flaws": (
            "What task do you expect someone else to handle?",
            "Whose opinion makes you spend more than you can afford?",
        ),
    },
    "Sage": {
        "personality_traits": (
            "What question do you ask every traveler you meet?",
            "How do you explain a hard idea to a curious child?",
        ),
        "ideals": (
            "What knowledge should a library share for free?",
            "What would make you admit your teacher was wrong?",
        ),
        "bonds": (
            "Who shares your search for a missing book?",
            "What puzzle did a friend leave for you to solve?",
        ),
        "flaws": (
            "When do you keep talking after people lose interest?",
            "What theory are you too proud to test?",
        ),
    },
    "Sailor": {
        "personality_traits": (
            "How do you find your balance on dry land?",
            "What do you count as you fall asleep on shore?",
        ),
        "ideals": (
            "What does a captain owe the last person on deck?",
            "What is worth turning a ship around for?",
        ),
        "bonds": (
            "Who taught you to tie a knot with cold hands?",
            "What waits for you at the end of your favorite pier?",
        ),
        "flaws": (
            "What do you blame on bad luck at sea?",
            "When do you ignore a warning about the weather?",
        ),
    },
    "Scribe": {
        "personality_traits": (
            "What do you doodle in the margins of your notes?",
            "How do you keep track of names in a busy room?",
        ),
        "ideals": (
            "Whose side of a story should go on the record?",
            "When should a letter stay sealed?",
        ),
        "bonds": (
            "Whose handwriting would you know anywhere?",
            "What unfinished letter do you carry with you?",
        ),
        "flaws": (
            "What do you write down that others wish you would forget?",
            "When does a small error distract you from a bigger problem?",
        ),
    },
    "Soldier": {
        "personality_traits": (
            "How do you pack for a march at short notice?",
            "What do you do when a friend falls behind?",
        ),
        "ideals": (
            "What cause would bring you back into uniform?",
            "When should a soldier speak up to a commander?",
        ),
        "bonds": (
            "Who traded shifts with you so you could go home?",
            "Whose name is scratched into your gear?",
        ),
        "flaws": (
            "What order do you wish you had questioned?",
            "When do you bark orders at people who came to help?",
        ),
    },
    "Wayfarer": {
        "personality_traits": (
            "How do you make a strange room feel like home?",
            "What do you look for first in a new town?",
        ),
        "ideals": (
            "What should every town offer a stranger?",
            "When is a place worth settling down for?",
        ),
        "bonds": (
            "Who keeps a spare bed ready for you?",
            "What message did you promise to carry across the country?",
        ),
        "flaws": (
            "What makes you leave just when people start to trust you?",
            "When do you talk yourself out of asking for directions?",
        ),
    },
}


def prompt_text(name, field):
    """Return one prompt per line, as stored on a background."""
    return "\n".join(BACKGROUND_PROMPTS.get(name, {}).get(field, ()))
