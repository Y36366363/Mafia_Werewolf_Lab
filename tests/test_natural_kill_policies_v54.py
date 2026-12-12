from dataclasses import replace
from random import Random

from mafia_lab.engine import Message, PublicEvent
from mafia_lab.natural_kill_policies_v54 import choose_natural_target
from test_formal_source_conflict_v39 import sample


def test_natural_influence_reads_settled_nonteam_ballots_for_current_formal_calls():
    obs = sample(4)
    obs = replace(
        obs, day=1, teammates=(1, 5, 6), alive=tuple(p for p in obs.alive if p != 8),
        messages=(Message(9, "accuse", 2, day=1), Message(10, "accuse", 3, day=1),
                  Message(10, "nominate", 2, day=1)),
        public_events=(
            PublicEvent("vote", 1, ballots=((9, 2), (10, 3), (11, 2), (1, 3), (8, 3))),
            PublicEvent("pk_vote", 1, ballots=((11, 3), (13, 3), (14, 3))),
            PublicEvent("vote", 2, ballots=((11, 3), (13, 3), (14, 3))),
        ),
    )
    assert choose_natural_target(obs, 10, "default", Random(4)) == 10
    assert choose_natural_target(obs, 10, "influence", Random(4)) == 9


def test_influence_without_supported_calls_falls_back_to_position():
    obs = replace(sample(4), day=1, teammates=(1, 5, 6),
                  messages=(Message(9, "accuse", 2, day=1),),
                  public_events=(PublicEvent("vote", 1, ballots=((9, 2), (1, 2))),))
    position = choose_natural_target(obs, 9, "position", Random(4))
    assert position in set(obs.alive) - {4, 1, 5, 6}
    assert choose_natural_target(obs, 9, "influence", Random(4)) == position
