"""Club admin editor for a complete keyed adventure tree."""

import hashlib
import json
from uuid import uuid4

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db import transaction
from django.http import Http404, HttpResponseBadRequest
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_http_methods

from accounts.permissions import club_admin_required
from accounts.plan_gate import plan_required
from accounts.scoping import club_get_object_or_404
from downtime.adventure.builder_forms import ChoiceForm, PromptForm, RewardForm, RewardItems
from downtime.adventure.limits import (
    MAX_CHOICES_PER_PROMPT,
    MAX_ENTRIES_PER_OUTCOME,
    MAX_PROMPTS_PER_PATH,
)
from downtime.adventure.tree import save_tree, tree_to_dict
from downtime.models import DowntimeAction


def _baseline(tree):
    return hashlib.sha256(json.dumps(tree, sort_keys=True).encode()).hexdigest()


def _selection(request, name, rows):
    value = request.GET.get(name)
    if value in (None, "new"):
        return None, None
    if not value.isascii() or not value.isdecimal() or len(value) > 3:
        raise Http404
    index = int(value)
    if index >= len(rows):
        raise Http404
    return index, rows[index]


class AdventureDraft:
    def __init__(self, request, action):
        self.request = request
        self.action = action
        self.session_key = f"downtime.adventure.{request.club.pk}.{action.pk}"
        self.url = reverse("downtime:adventure_builder", args=[request.club.slug, action.pk])
        self.state = request.session.get(self.session_key)
        if self.state is None:
            saved = tree_to_dict(action, include_secret=True)
            self.state = {
                "baseline": _baseline(saved),
                "tree": saved
                or {"prompts": [{"key": "root", "is_root": True, "text": "", "choices": []}]},
            }
            self.store()
        self.tree = self.state["tree"]
        self._normalize_targets(self.tree)
        self.prompts = {prompt["key"]: prompt for prompt in self.tree["prompts"]}
        key = request.GET.get("prompt", next(iter(self.prompts)))
        if key not in self.prompts:
            raise Http404
        self.prompt = self.prompts[key]
        self.choices = self.prompt["choices"]
        self.choice_index, self.choice = _selection(request, "choice", self.choices)
        self.target = self.choice["goes_to"] if self.choice else {}
        self.outcome = self.target.get("outcome")
        self.entries = self.outcome["entries"] if self.outcome else []
        self.entry_index, self.entry = _selection(request, "entry", self.entries)
        self.problems = []
        self.prompt_form = PromptForm(initial=self.prompt)
        self.choice_form = self.reward_form = self.reward_items = None

    @staticmethod
    def _normalize_targets(tree):
        """Convert tree_to_dict's nested prompt targets to key strings.

        tree_to_dict writes prompt targets as {"prompt": {"key": "..."}}. save_tree and the
        validator expect key strings {"prompt": "..."}. Normalize on load so the rest of the
        editor (depth, remove_branch, templates) works with plain key strings.
        """
        for prompt in tree.get("prompts", []):
            for choice in prompt.get("choices", []):
                target = choice.get("goes_to", {})
                prompt_target = target.get("prompt")
                if isinstance(prompt_target, dict):
                    target["prompt"] = prompt_target.get("key")

    def store(self):
        self.state["revision"] = uuid4().hex
        self.request.session[self.session_key] = self.state

    def select(self, *, choice=None):
        self.store()
        url = f"{self.url}?prompt={self.prompt['key']}"
        if choice is not None:
            url += f"&choice={choice}"
        return redirect(url)

    def depth(self):
        parents = {
            choice["goes_to"]["prompt"]: key
            for key, prompt in self.prompts.items()
            for choice in prompt["choices"]
            if "prompt" in choice["goes_to"]
        }
        depth, key = 1, self.prompt["key"]
        while key in parents:
            depth += 1
            key = parents[key]
        return depth

    def remove_branch(self, target):
        key = target.get("prompt")
        if key:
            prompt = self.prompts.pop(key)
            self.tree["prompts"].remove(prompt)
            for choice in prompt["choices"]:
                self.remove_branch(choice["goes_to"])

    def edit_prompt(self):
        self.prompt_form = PromptForm(self.request.POST)
        if self.prompt_form.is_valid():
            self.prompt.update(self.prompt_form.cleaned_data)
            return self.select(choice=self.choice_index)

    def edit_choice(self):
        if self.choice is None and len(self.choices) >= MAX_CHOICES_PER_PROMPT:
            return HttpResponseBadRequest("This prompt already has the maximum number of choices.")
        self.choice_form = self.make_choice_form(self.request.POST)
        if not self.choice_form.is_valid():
            return None
        target_kind = self.choice_form.cleaned_data["target"]
        if target_kind not in self.target:
            self.remove_branch(self.target)
            if target_kind == "prompt":
                key = f"draft_{uuid4().hex}"
                self.tree["prompts"].append({"key": key, "text": "", "choices": []})
                self.target = {"prompt": key}
            else:
                self.target = {"outcome": {"entries": []}}
        fields = {**self.choice_form.choice_fields(), "goes_to": self.target}
        if self.choice is None:
            index = len(self.choices)
            self.choices.append(fields)
        else:
            index = self.choice_index
            self.choice.update(fields)
        return self.select(choice=index)

    def remove_choice(self):
        if self.choice_index is None:
            raise Http404
        self.remove_branch(self.target)
        self.choices.pop(self.choice_index)
        return self.select()

    def make_choice_form(self, data=None):
        return ChoiceForm(
            data,
            club=self.request.club,
            choice=self.choice,
            may_add_prompt=self.depth() < MAX_PROMPTS_PER_PATH,
        )

    def make_reward_forms(self, data=None):
        initial = dict(self.entry or {}, position=(self.entry_index or 0) + 1)
        if self.entry is None:
            initial["position"] = len(self.entries) + 1
        form = RewardForm(
            data, initial=initial, max_position=len(self.entries) + (self.entry is None)
        )
        items = RewardItems(
            data, initial=initial.get("items", []), form_kwargs={"club": self.request.club}
        )
        return form, items

    def edit_reward(self):
        if self.outcome is None:
            raise Http404
        if self.entry is None and len(self.entries) >= MAX_ENTRIES_PER_OUTCOME:
            return HttpResponseBadRequest("This outcome already has the maximum number of rewards.")
        form, items = self.make_reward_forms(self.request.POST)
        self.reward_form, self.reward_items = form, items
        entry_valid = form.is_valid()
        items_valid = items.is_valid()
        if not (entry_valid and items_valid):
            return None
        reward = {**(self.entry or {}), **form.cleaned_data}
        position = reward.pop("position")
        reward["items"] = [
            {"item_id": data["item_id"].pk, "quantity": data.get("quantity") or 1}
            for data in items.cleaned_data
            if data.get("item_id") and not data.get("DELETE")
        ]
        if self.entry_index is not None:
            self.entries.pop(self.entry_index)
        self.entries.insert(position - 1, reward)
        return self.select(choice=self.choice_index)

    def remove_reward(self):
        if self.entry_index is None:
            raise Http404
        self.entries.pop(self.entry_index)
        return self.select(choice=self.choice_index)

    def save(self):
        try:
            with transaction.atomic():
                action = DowntimeAction.objects.select_for_update().get(pk=self.action.pk)
                if _baseline(tree_to_dict(action, include_secret=True)) != self.state["baseline"]:
                    raise ValidationError(
                        "Someone changed the saved adventure. Discard this draft to reload it."
                    )
                save_tree(action, self.tree)
                DowntimeAction.objects.filter(pk=action.pk).update(is_starter=False)
        except ValidationError as error:
            self.problems = [line for message in error.messages for line in message.splitlines()]
            return None
        del self.request.session[self.session_key]
        messages.success(self.request, "Saved adventure.")
        return redirect(self.url)

    def discard(self):
        del self.request.session[self.session_key]
        return redirect(self.url)

    def post(self):
        if self.request.POST.get("revision") != self.state["revision"]:
            self.problems = ["This draft changed. Review the current draft before trying again."]
            return None
        operations = {
            "prompt": self.edit_prompt,
            "choice": self.edit_choice,
            "remove_choice": self.remove_choice,
            "reward": self.edit_reward,
            "remove_reward": self.remove_reward,
            "save": self.save,
            "discard": self.discard,
        }
        operation = operations.get(self.request.POST.get("operation"))
        return operation() if operation else HttpResponseBadRequest("Unknown draft operation.")

    def render(self):
        query = self.request.GET
        if self.choice_form is None and (self.choice or query.get("choice") == "new"):
            self.choice_form = self.make_choice_form()
        if (
            self.reward_form is None
            and self.outcome
            and (self.entry or query.get("entry") == "new")
        ):
            self.reward_form, self.reward_items = self.make_reward_forms()
        total = sum(entry["weight"] for entry in self.entries)
        return render(
            self.request,
            "downtime/manage/adventure_builder.html",
            {
                "action": self.action,
                "has_plain_rewards": self.action.plain_entries().exists(),
                "prompts": self.tree["prompts"],
                "prompt": self.prompt,
                "choices": self.choices,
                "choice": self.choice,
                "choice_index": self.choice_index,
                "target": self.target,
                "outcome": self.outcome,
                "entry": self.entry,
                "reward_rows": [(entry, 100 * entry["weight"] / total) for entry in self.entries],
                "may_add_choice": len(self.choices) < MAX_CHOICES_PER_PROMPT,
                "may_add_reward": len(self.entries) < MAX_ENTRIES_PER_OUTCOME,
                "revision": self.state["revision"],
                "problems": self.problems,
                "prompt_form": self.prompt_form,
                "choice_form": self.choice_form,
                "reward_form": self.reward_form,
                "reward_items": self.reward_items,
            },
        )


@club_admin_required
@plan_required("adventures", "The adventure builder")
@require_http_methods(["GET", "POST"])
def adventure_builder(request, club_slug, pk):
    action = club_get_object_or_404(request, DowntimeAction, pk=pk)
    draft = AdventureDraft(request, action)
    if request.method == "POST":
        response = draft.post()
        if response is not None:
            return response
    return draft.render()
