from dataclasses import replace

from mafia_lab.countervote_components_v51 import day_one_challenges
from mafia_lab.engine import Message, PublicEvent
from mafia_lab.novelty_ablation_v48 import corroborated_challenges
from test_formal_source_conflict_v39 import sample


def test_ballot_only_admits_an_unannounced_countervote_with_a_reply_opportunity():
    hit = Message(4, 'report', 11, True, 'day', 1)
    speech = Message(11, 'civilian', context='day', day=1)
    vote = PublicEvent('vote', 1, ballots=((11, 4),))
    obs = replace(sample(), messages=(hit, speech), public_events=(vote,))
    assert day_one_challenges(obs, (0, 4)) == ({0: [], 4: [11]}, {0: [], 4: [11]})
    assert corroborated_challenges(obs, (0, 4)) == {0: [], 4: []}

    nomination = Message(11, 'nominate', 4, context='day', day=1)
    announced = replace(obs, messages=(*obs.messages, nomination))
    assert day_one_challenges(announced, (0, 4))[1] == corroborated_challenges(announced, (0, 4))


def test_ballot_only_keeps_the_ordinary_turn_and_completed_first_ballot_gates():
    hit = Message(4, 'report', 11, True, 'day', 1)
    speech = Message(11, 'civilian', context='day', day=1)
    regular = PublicEvent('vote', 1, ballots=((11, 4),))
    obs = replace(sample(), messages=(hit, speech), public_events=(regular,))
    for ballots in ((PublicEvent('pk_vote', 1, ballots=regular.ballots),),
                    (PublicEvent('live_vote', 1, ballots=regular.ballots),),
                    (replace(regular, day=2),),
                    (replace(regular, ballots=((11, None),)),)):
        assert day_one_challenges(replace(obs, public_events=ballots), (0, 4)) == (
            {0: [], 4: [11]}, {0: [], 4: []})

    for messages in ((speech, hit), (hit,), (replace(hit, context='last_words'), speech),
                     (replace(hit, verdict=False), speech),
                     (replace(hit, target=0), replace(speech, speaker=0))):
        assert day_one_challenges(replace(obs, messages=messages), (0, 4)) == (
            {0: [], 4: []}, {0: [], 4: []})
