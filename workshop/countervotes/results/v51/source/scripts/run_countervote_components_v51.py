"""Run the six frozen v51 arms on matched returning-claimant openings."""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path
import platform
import shutil
import time

import scipy

from run_continuation_audit_v45 import verify_parent
from run_corroborated_hit_v44 import ROOT, digest, load_spec, save_gzip, save_json
from run_response_cost_v50 import play as play_v50, screen
from mafia_lab.countervote_components_v51 import CountervoteComponentsAPI
from mafia_lab.countervote_statistics_v51 import summarize_outcomes
from mafia_lab.police_execution_experiment_v26 import hash_events
from mafia_lab.simulation import continue_game, opening


WORKSHOP = ROOT / 'workshop/countervotes'
CONFIG = WORKSHOP / 'experiment_v51.json'
OPPONENTS = ('original', 'always')
RECEIVERS = ('neutral', 'ballot_only', 'challenge')
SCREEN_NAMES = ('original', 'always', 'protected')


def load_study(cfg):
    baseline = json.loads((ROOT / cfg['baseline_freeze']).read_text())['config']
    return load_spec(baseline), baseline['q']


def play(spec, q, setup, seed, pair, details=False):
    rules, good, (_, mafia, cooperation, relay) = spec
    api = CountervoteComponentsAPI(cooperation, relay, q, *setup)
    initial = opening(rules, good, mafia, seed, api)
    outcome = continue_game(initial, good, mafia, seed, trace=True,
                            decision_api=api, public_ballots=True)
    events = outcome.transcript
    roles = [role.value for role in initial.roles]
    assert api.pair == pair and sorted(roles[p] for p in pair) == ['mafia', 'police']
    first_votes = next(e['payload'] for e in events if e['day'] == 1 and e['event'] == 'votes')
    second_index = next(i for i, e in enumerate(events) if e['day'] == 2 and e['event'] == 'votes')
    votes = events[second_index]['payload']
    reports = [e['payload']['speaker'] for e in events[:second_index]
               if e['day'] == 2 and e['event'] == 'message'
               and e['payload']['kind'] == 'report' and e['payload']['context'] == 'day']
    assert sorted(reports) == list(pair)
    for attempt in api.counter_attempts:
        assert first_votes[attempt['voter']] == (attempt['baseline'] if attempt['blocked'] else attempt['source'])
    false_source = api.bluff_plan['source']
    true_source = next(source for source in pair if roles[source] == 'police')
    call = api.bluff_plan['call']
    assert all(v == call for p, v in votes.items() if roles[p] == 'mafia')
    counts = Counter(nominated=len(api.counter_speeches), attempted=len(api.counter_attempts),
                     fulfilled=len(api.counter_ballots),
                     redirected=sum(r['source'] != r['baseline'] for r in api.counter_ballots))
    counts['civilian_first_ballots'] = sum(roles[player] == 'civilian' for player in votes)
    for comparison in api.comparisons:
        actor = comparison['player']
        assert roles[actor] == 'civilian' and votes[actor] == comparison['target']
        counts['eligible'] += 1
        for label, field in (('opportunity', 'opportunities'),
                             ('ballot_only', 'ballot_only_challenges'),
                             ('bundled', 'bundled_challenges')):
            challenged = [source for source, witnesses in comparison[field].items() if witnesses]
            counts[f'{label}_{len(challenged)}'] += 1
            if len(challenged) == 1:
                favored = next(source for source in pair if source != challenged[0])
                counts[f'{label}_favors_{roles[favored]}'] += 1
        counts[f"challenge_{sum(map(bool, comparison['challenges'].values()))}"] += 1
        counts['actually_changed'] += comparison['target'] != comparison['baseline']
        counts['follows_true_call'] += votes[actor] == comparison['calls'][true_source]
        counts['follows_false_call'] += votes[actor] == comparison['calls'][false_source]
    exiles = {e['day']: e['payload']['victim'] for e in events if e['event'] == 'day_death'}
    exit = exiles.get(2)
    row = dict(seed=seed, pair=list(pair), win=outcome.good_win, trace=hash_events(events),
               opening=hash_events((initial.roles, initial.deaths, initial.investigations)),
               prefix=hash_events(events[:second_index]), night=api.night_adjustment,
               plan=api.bluff_plan, votes=votes, exit=exit,
               role=roles[exit] if exit is not None else 'none', counts=dict(counts))
    if details:
        row.update(events=events, roles=roles, exiles=exiles,
                   comparisons=api.comparisons, attempts=api.counter_attempts)
    return row


def batch(job):
    spec, q, cfg, seeds = job
    pairs, flow = [], []
    for seed in seeds:
        selected = [screen(spec, q, seed, pace)[0] for pace in cfg['screening_opponents']]
        flow.append(dict(seed=seed, **dict(zip(SCREEN_NAMES, selected, strict=True))))
        if selected[0] and selected[0] == selected[1] == selected[2]:
            pairs.append({arm: play(spec, q, setup, seed, selected[0])
                          for arm, setup in cfg['arms'].items()})
    return pairs, flow


def summarize(pairs, flow, cfg):
    selection = Counter()
    for row in flow:
        present = [name for name in SCREEN_NAMES if row[name]]
        selection['/'.join(present) or 'neither'] += 1
        if len(present) == 3 and len({tuple(row[name]) for name in present}) > 1:
            selection['different_pair'] += 1
    assert selection['original/always/protected'] - selection['different_pair'] == len(pairs)
    for group in pairs:
        assert set(group) == set(cfg['arms'])
        assert len({(row['seed'], tuple(row['pair']), row['opening']) for row in group.values()}) == 1
        for opponent in OPPONENTS:
            neutral, ballot, bundled = (group[f'{opponent}_{r}'] for r in RECEIVERS)
            assert neutral['prefix'] == ballot['prefix'] == bundled['prefix']
            assert neutral['night'] == ballot['night'] == bundled['night']
            assert neutral['plan'] == ballot['plan'] == bundled['plan']
            for before, after in ((neutral, ballot), (neutral, bundled), (ballot, bundled)):
                assert before['votes'].keys() == after['votes'].keys()
                assert before['votes'] != after['votes'] or before['trace'] == after['trace']
    arms = {}
    for arm in cfg['arms']:
        rows = [group[arm] for group in pairs]
        arms[arm] = dict(wins=sum(row['win'] for row in rows),
                         roles=Counter(row['role'] for row in rows),
                         counts=sum((Counter(row['counts']) for row in rows), Counter()),
                         eligible_games=sum(bool(row['counts'].get('eligible')) for row in rows),
                         counter_attempt_games=sum(bool(row['counts']['attempted']) for row in rows),
                         modified_nights=sum(row['night']['original'] != row['night']['victim']
                                             for row in rows))
    component_process = {}
    for opponent in OPPONENTS:
        before = [g[f'{opponent}_ballot_only'] for g in pairs]
        after = [g[f'{opponent}_challenge'] for g in pairs]
        component_process[opponent] = dict(
            changed_game_ballots=sum(a['votes'] != b['votes'] for a, b in zip(before, after, strict=True)),
            changed_ballots=sum(sum(vote != b['votes'][actor] for actor, vote in a['votes'].items())
                                for a, b in zip(before, after, strict=True)),
            changed_exiles=sum(a['exit'] != b['exit'] for a, b in zip(before, after, strict=True)),
            same_loss_changed=sum(not a['win'] and not b['win'] and a['trace'] != b['trace']
                                  for a, b in zip(before, after, strict=True)))
    return dict(n=len(pairs), screened=len(flow), selection=selection, arms=arms,
                outcomes=summarize_outcomes(pairs, equivalence_margin=cfg['practical_margin_pp'] / 100)
                if pairs else None,
                component_process=component_process)


def cases_for(spec, q, cfg, pairs):
    """Recheck fixed archive positions and retain the first cases in each category."""
    if not pairs:
        return {}, 0, 0
    positions = sorted({0, len(pairs) // 2, len(pairs) - 1})
    for index in positions:
        for arm, row in pairs[index].items():
            setup, seed, pair = cfg['arms'][arm], row['seed'], tuple(row['pair'])
            assert play(spec, q, setup, seed, pair) == row
            if setup[1] != 'ballot_only':
                assert play_v50(spec, q, (*setup, False), seed, pair)['trace'] == row['trace']
    cases = {}
    for opponent in OPPONENTS:
        ballot, bundled = (f'{opponent}_{r}' for r in ('ballot_only', 'challenge'))
        case_rules = (
            ('bundle_gain', lambda a, b: a['win'] < b['win']),
            ('bundle_loss', lambda a, b: a['win'] > b['win']),
            ('same_winner_changed_exile', lambda a, b: a['win'] == b['win'] and a['exit'] != b['exit']),
        )
        for label, qualifies in case_rules:
            group = next((g for g in pairs if qualifies(g[ballot], g[bundled])), None)
            if group is None:
                continue
            records = {}
            for arm in group:
                if not arm.startswith(opponent + '_'):
                    continue
                row = group[arm]
                replay = play(spec, q, cfg['arms'][arm], row['seed'], tuple(row['pair']), details=True)
                assert all(replay[key] == value for key, value in row.items())
                records[arm] = replay
            cases[f'{opponent}_{label}'] = records
    return cases, len(positions) * len(cfg['arms']), len(positions) * 4


def freeze_study(cfg, output, phase):
    source_paths = [
        CONFIG, WORKSHOP / 'README.md', WORKSHOP / 'protocol_v51.md', Path(__file__).resolve(),
        ROOT / 'mafia_lab/countervote_components_v51.py',
        ROOT / 'mafia_lab/countervote_statistics_v51.py',
        ROOT / 'tests/test_countervote_components_v51.py',
        ROOT / 'tests/test_countervote_statistics_v51.py',
        ROOT / 'scripts/verify_countervote_components_v51.py',
    ]
    assets = {str(path.relative_to(ROOT)): digest(path) for path in source_paths}
    parents = verify_parent(cfg['parent_freeze'])
    freeze = dict(config=cfg, parents=parents, assets=assets, phase=phase,
                  python=platform.python_version(), scipy=scipy.__version__)
    freeze_path = output / 'freeze.json'
    if not freeze_path.exists():
        for rel in assets:
            destination = output / 'source' / rel
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ROOT / rel, destination)
        save_json(freeze_path, freeze)
    assert json.loads(freeze_path.read_text()) == freeze
    assert all(digest(ROOT / rel) == digest(output / 'source' / rel) == h
               for rel, h in assets.items())
    return freeze


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--smoke', action='store_true')
    parser.add_argument('--freeze-only', action='store_true')
    parser.add_argument('--output', type=Path)
    parser.add_argument('--workers', type=int, default=6)
    args = parser.parse_args()
    cfg = json.loads(CONFIG.read_text())
    phase = 'smoke' if args.smoke else 'holdout'
    output = args.output or WORKSHOP / 'results' / ('v51_smoke' if args.smoke else 'v51')
    output.mkdir(parents=True, exist_ok=True)
    if (output / 'manifest.json').exists():
        parser.error(f'already completed: {output}')
    freeze_study(cfg, output, phase)
    if args.freeze_only:
        print(f'Frozen {phase} inputs in {output / "freeze.json"}', flush=True)
        return

    spec, q = load_study(cfg)
    run = cfg[phase]
    seeds = range(run['seed_start'], run['seed_start'] + run['n'])
    jobs = [(spec, q, cfg, seeds[i:i + 32]) for i in range(0, len(seeds), 32)]
    pairs, flow = [], []
    start = time.monotonic()
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        for games, selection in pool.map(batch, jobs):
            pairs.extend(games)
            flow.extend(selection)
            if len(flow) % 512 == 0:
                print(f'Screened {len(flow)} openings, admitted {len(pairs)}', flush=True)
    summary = summarize(pairs, flow, cfg)
    cases, sample_replays, compatibility = cases_for(spec, q, cfg, pairs)
    freeze_study(cfg, output, phase)
    save_gzip(output / 'pairs.json.gz', pairs)
    save_gzip(output / 'screen.json.gz', flow)
    save_gzip(output / 'cases.json.gz', cases)
    save_json(output / 'summary.json', summary)
    save_json(output / 'manifest.json', dict(
        screened=len(flow), qualified=len(pairs), games=len(pairs) * len(cfg['arms']),
        sample_replays=sample_replays, compatibility_replays=compatibility,
        case_replays=sum(map(len, cases.values())), elapsed=time.monotonic() - start,
        files={path.name: digest(path) for path in sorted(output.iterdir()) if path.is_file()}))
    print(f'{len(pairs)} matched openings. Town wins: '
          f'{ {arm: row["wins"] for arm, row in summary["arms"].items()} }', flush=True)


if __name__ == '__main__':
    main()
