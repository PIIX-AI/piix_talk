"""Which extra checks each model gets. The prompts are the same for every model; what differs is how many times a
model's answer is looked at again, since a check that catches a small model's mistakes only slows a larger one
down. Each setting is backed by `piix-talk-eval` runs, on/off, on dev and then held-out."""

from dataclasses import dataclass, replace


@dataclass(frozen=True)
class ModelProfile:
    # Read a corrected chat message once more for mistakes left in it (correction.reread). Off: on the small first
    # sets it looked like a gain for gemma-4-e4b, but on the larger ones (2 runs) it fixed a few more wrong
    # sentences and flagged as many more correct casual ones: dev 93% either way, held-out 91% -> 87%, +3 s.
    reread: bool = False
    # Look again at a review answer the first pass called right, and make it Almost on doubt (grading.second_look).
    # Off until it is shown to help: on e4b it halved the wrong answers passed on dev (12% -> 6%), but on held-out
    # answers it made right ones Almost (0% -> 20%), since a small model reads the people the wrong way round when an
    # answer is said another way ("I got it from her" for "she sent it to me").
    second_look: bool = False


# Measured models that differ from the default. A model not listed gets the default: no extra check, until one is
# shown to help on held-out cases.
MEASURED: dict[str, ModelProfile] = {}


class Profiles:
    """The profile of each model, with checks that can be forced on or off for every model (to measure them)."""

    def __init__(self) -> None:
        self.forced: dict[str, bool] = {}

    def force(self, **checks: bool) -> None:
        self.forced = checks

    def of(self, model: str) -> ModelProfile:
        return replace(MEASURED.get(model, ModelProfile()), **self.forced)


profiles = Profiles()
