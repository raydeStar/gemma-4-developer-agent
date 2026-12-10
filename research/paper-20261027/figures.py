"""Figures 1-5 for the paper draft (PAPER_DRAFT.md), 31 Oct 2026 (Claude). CPU only, metadata only.

Reads the measurement JSONs next to this file plus eval/dev-loop/20261031-v2-shell/edit-shape-pair1.json and
-pair2.json (pair 2 added 7 Nov). The
figure 5 values are typed in from the cited tables (FRONTIER_2026-10-26.md section A1 and the Friday README), since
those exist only as tables. Writes figures/fig1..fig5.png and figures/figure-data.json (every plotted number).

  python research/paper-20261027/figures.py      (from the workspace root; not -I: matplotlib is in user site-packages)

Colours follow the dataviz reference palette, light mode, checked with its validator on 31 Oct: categorical slots
1-4 pass (contrast WARN on aqua/yellow, so every bar carries a visible label); the ordinal blue ramp 250/400/550/700
passes; outcome in figure 5 is blue/orange plus marker shape, because the red/green status pair fails CVD.
"""
import json
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt  # noqa: E402

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
OUT = HERE / 'figures'

SURFACE, INK, INK2, MUTED, GRID, AXIS = '#fcfcfb', '#0b0b0b', '#52514e', '#898781', '#e1e0d9', '#c3c2b7'
BLUE, ORANGE, AQUA, YELLOW = '#2a78d6', '#eb6834', '#1baf7a', '#eda100'
RAMP = ['#86b6ef', '#3987e5', '#1c5cab', '#0d366b']  # ordinal blue, light to dark

plt.rcParams.update({
    'font.family': ['Segoe UI', 'DejaVu Sans'], 'font.size': 10, 'text.color': INK,
    'axes.facecolor': SURFACE, 'figure.facecolor': SURFACE, 'savefig.facecolor': SURFACE,
    'axes.edgecolor': AXIS, 'axes.linewidth': 0.8, 'axes.labelcolor': INK2,
    'axes.spines.top': False, 'axes.spines.right': False,
    'xtick.color': MUTED, 'ytick.color': MUTED, 'xtick.labelcolor': INK2, 'ytick.labelcolor': INK2,
    'grid.color': GRID, 'grid.linewidth': 0.8, 'legend.frameon': False,
})


def load(rel):
    return json.loads((ROOT / rel).read_text(encoding='utf-8'))


def titled(fig, title, subtitle):
    h = fig.get_figheight()
    fig.text(0.012, 1 - 0.1 / h, title, ha='left', va='top', fontsize=12.5, weight='semibold', color=INK)
    fig.text(0.012, 1 - 0.38 / h, subtitle, ha='left', va='top', fontsize=9.5, color=INK2)


def plot_top(fig, extra=0.0):
    """Top of the plot area: a fixed 0.75 in below the figure top, for the title block, plus any extra inches."""
    return 1 - (0.75 + extra) / fig.get_figheight()


def save(fig, name):
    fig.savefig(OUT / name, dpi=200)
    plt.close(fig)


def fig1(data):
    """Per-task v2 success rate on the 54 dev tasks, sorted."""
    pt = load('research/paper-20261027/c1_power.json')['per_task']
    rows = sorted(((v['solved'] / v['n'], v['solved'], v['n'], k) for k, v in pt.items()), reverse=True)
    rates = [r[0] for r in rows]
    always = sum(r == 1 for r in rates)
    never = sum(r == 0 for r in rates)
    mid = [r for r in rates if 0 < r < 1]
    data['fig1'] = {'tasks': len(rates), 'always': always, 'coin_flips': len(mid), 'never': never,
                    'coin_flip_raw_range': [round(min(mid), 3), round(max(mid), 3)],
                    'episodes': sum(r[2] for r in rows), 'per_task_raw_rate': {r[3]: round(r[0], 3) for r in rows}}
    fig, ax = plt.subplots(figsize=(8, 4.0))
    fig.subplots_adjust(left=0.08, right=0.98, top=plot_top(fig), bottom=0.09)
    titled(fig, 'Figure 1. The run-to-run noise lives on 17 of 54 tasks',
           f"v2's success rate per development task over {data['fig1']['episodes']} episodes (9–19 per task), sorted")
    xs = range(len(rates))
    ax.bar([x for x in xs if rates[x] > 0], [r for r in rates if r > 0], width=0.62, color=BLUE, zorder=3)
    ax.scatter([x for x in xs if rates[x] == 0], [0] * never, s=9, color=MUTED, zorder=3, linewidths=0)
    ax.set_ylim(0, 1.18)
    ax.set_xlim(-1, len(rates))
    ax.set_yticks([0, 0.25, 0.5, 0.75, 1.0])
    ax.set_yticklabels(['0%', '25%', '50%', '75%', '100%'])
    ax.grid(axis='y', zorder=0)
    ax.set_xticks([])
    ax.set_xlabel('Development task (sorted by success rate)')
    ax.tick_params(axis='y', length=0)

    def bracket(x0, x1, label):
        y = 1.07
        ax.plot([x0 - 0.35, x0 - 0.35, x1 + 0.35, x1 + 0.35], [y - 0.025, y, y, y - 0.025], color=MUTED, lw=0.9)
        ax.text((x0 + x1) / 2, y + 0.02, label, ha='center', va='bottom', fontsize=9, color=INK2)
    bracket(0, always - 1, f'{always} always\nsolved')
    bracket(always, always + len(mid) - 1,
            f'{len(mid)} coin flips ({min(mid):.0%}–{max(mid):.0%})')
    bracket(always + len(mid), len(rates) - 1, f'{never} never solved')
    save(fig, 'fig1_per_task_rates.png')


def fig2(data):
    """Detection power against the number of paired full54 runs."""
    c1 = load('research/paper-20261027/c1_power.json')
    rows = sorted((r for r in c1['power'] if r['panel'] == 'full54'), key=lambda r: r['pairs'])
    pairs = [r['pairs'] for r in rows]
    data['fig2'] = {'pairs': pairs, 'false_positive_rate': 0.05,
                    **{f'E+{e}': [r[f'E+{e}']['power_fpr05'] for r in rows] for e in (1, 2, 3, 4)},
                    'pairs_for_80pct': c1['full54_pairs_for_80pct_power_at_5pct_fpr']}
    fig, ax = plt.subplots(figsize=(8, 4.2))
    fig.subplots_adjust(left=0.08, right=0.84, top=plot_top(fig), bottom=0.12)
    titled(fig, 'Figure 2. Small gains need more runs than a contestant has',
           'Power to detect a true gain at a 5% false-positive rate, paired full54 runs (model of Figure 1)')
    ax.axhline(0.8, color=AXIS, lw=0.9, zorder=1)
    ax.text(0.7, 0.815, '80% power', va='bottom', ha='left', fontsize=9, color=INK2)
    for e, colour in zip((1, 2, 3, 4), RAMP):
        ys = data['fig2'][f'E+{e}']
        ax.plot(pairs, ys, color=colour, lw=2, solid_capstyle='round', solid_joinstyle='round', zorder=3,
                label=f'+{e} per 54')
        ax.scatter([pairs[-1]], [ys[-1]], s=36, color=colour, edgecolors=SURFACE, linewidths=2, zorder=4)
    # End labels: +3 and +4 converge near 100%, so they share one label rather than stacking.
    for text, y in (('+1/54', data['fig2']['E+1'][-1]), ('+2/54', data['fig2']['E+2'][-1]),
                    ('+3, +4/54', (data['fig2']['E+3'][-1] + data['fig2']['E+4'][-1]) / 2)):
        ax.text(pairs[-1] + 0.45, y, text, va='center', ha='left', fontsize=9, color=INK2)
    n80 = data['fig2']['pairs_for_80pct']['E+2']
    for x, text, ha, dx in ((2, 'Two pairs: a true +2 is detected {:.0%} of the time'.format(
            data['fig2']['E+2'][pairs.index(2)]), 'left', 0.15), (n80, f'A true +2 needs ≈ {n80} pairs', 'right', -0.15)):
        ax.axvline(x, color=AXIS, lw=0.9, zorder=1)
        ax.text(x + dx, 0.015, text, va='bottom', ha=ha, fontsize=8.5, color=INK2)
    ax.set_xlim(0.5, 16.5)
    ax.set_ylim(0, 1.02)
    ax.set_xticks(pairs)
    ax.set_yticks([0, 0.2, 0.4, 0.6, 0.8, 1.0])
    ax.set_yticklabels(['0%', '20%', '40%', '60%', '80%', '100%'])
    ax.grid(axis='y', zorder=0)
    ax.tick_params(length=0)
    ax.set_xlabel('Paired full54 runs (v2 against the variant)')
    ax.legend(title='True gain', loc='upper left', bbox_to_anchor=(1.04, 0.62), fontsize=9, title_fontsize=9,
              labelcolor=INK2, handlelength=1.6)
    save(fig, 'fig2_power.png')


def fig3(data):
    """Max-of-N: the expected best public draw of a v2-class bundle, and the board's top against that model."""
    c2 = load('research/paper-20261027/c2_maxofn.json')
    m = c2['models'][0]  # main model: our heterogeneity, tau 0
    assert m['tasks'] == 'our heterogeneity' and m['tau'] == 0.0
    ns = sorted(int(n) for n in m['best_of_n'])
    best = [m['best_of_n'][str(n)]['expected_best'] for n in ns]
    board = {int(k.split('/')[0]): v for k, v in c2['board_26_oct'].items()}
    observed = {k: sum(v for kk, v in board.items() if kk >= k) for k in (13, 14, 15)}
    expected = {k: m['board_check']['17'][f'expected teams >= {k}'] for k in (13, 14, 15)}
    data['fig3'] = {'model': 'our heterogeneity, tau 0', 'hosted_mean_of_58': m['mean_solves_of_58'],
                    'n': ns, 'expected_best_of_58': best,
                    'teams_at_or_above_observed_26oct': observed, 'teams_at_or_above_expected_17_entries': expected}
    fig, (a, b) = plt.subplots(1, 2, figsize=(9, 4.3), gridspec_kw={'width_ratios': [1.25, 1], 'wspace': 0.32})
    fig.subplots_adjust(left=0.07, right=0.98, top=plot_top(fig, 0.1), bottom=0.13)
    titled(fig, 'Figure 3. The 26 Oct top needed no agent better than v2-class',
           f"Left: expected best public score of N hosted draws (v2's hosted mean {m['mean_solves_of_58']:.1f}/58). "
           'Right: the 26 Oct board against the same model')
    a.plot(ns, best, color=BLUE, lw=2, zorder=3, solid_capstyle='round')
    a.scatter(ns, best, s=30, color=BLUE, edgecolors=SURFACE, linewidths=2, zorder=4)
    for k, label in ((13, '0.22 (13/58)'), (14, '0.24 (14/58)')):
        a.axhline(k, color=AXIS, lw=0.9, zorder=1)
        a.text(30.6, k, label, va='center', ha='left', fontsize=8.5, color=INK2)
    i23 = ns.index(23)
    a.annotate(f"Best of 23: {best[i23]:.1f}/58 (0.21).\nv2's author: 23 entries, best 0.22",
               xy=(23, best[i23]), xytext=(9.5, 9.0), fontsize=8.5, color=INK2,
               arrowprops=dict(arrowstyle='-', color=MUTED, lw=0.8))
    a.set_xlim(0, 30.5)
    a.set_ylim(7.5, 14.6)
    a.set_xticks([1, 7, 12, 17, 23, 30])
    a.set_xlabel('Hosted draws (entries)')
    a.set_ylabel('Expected best, tasks of 58')
    a.grid(axis='y', zorder=0)
    a.tick_params(length=0)
    ks = [13, 14, 15]
    w = 0.34
    xs = range(len(ks))
    eb = b.bar([x - w / 2 - 0.01 for x in xs], [expected[k] for k in ks], width=w, color=BLUE, zorder=3,
               label='Model: every team at ≥ 12/58\nruns v2-class, 17 entries')
    ob = b.bar([x + w / 2 + 0.01 for x in xs], [observed[k] for k in ks], width=w, color=ORANGE, zorder=3,
               label='Observed, 26 Oct')
    for bars in (eb, ob):
        for r in bars:
            v = r.get_height()
            b.text(r.get_x() + r.get_width() / 2, v + 2, f'{v:.0f}', ha='center', va='bottom', fontsize=9,
                   color=INK2)
    b.set_xticks(list(xs))
    b.set_xticklabels([f'≥ {k}/58' for k in ks])
    b.set_ylabel('Teams')
    b.set_ylim(0, 140)
    b.grid(axis='y', zorder=0)
    b.tick_params(length=0)
    b.legend(loc='upper right', fontsize=8.5, labelcolor=INK2)
    save(fig, 'fig3_max_of_n.png')


def fig4(data):
    """Instruction-following rates by kind, plus the shell-only boundary case."""
    c3 = load('research/paper-20261027/c3_activation.json')
    ins, rev = c3['part2_instructions'], c3['part1_reverify']

    def tot(key):
        t = ins[key]['arms_total']
        return t['followed'], t['applicable']
    scout = rev['v2_2phase_scout_budget']
    scout = (sum(v['scout_le_10_calls'] for k, v in scout.items() if k.startswith('twophase/')),
             sum(v['episodes'] for k, v in scout.items() if k.startswith('twophase/')))
    gf = rev['bf_graphfirst_mandatory_first_call']
    shells = [load(f'eval/dev-loop/20261031-v2-shell/edit-shape-pair{n}.json')['v2-shell'] for n in (1, 2)]
    writes = sum(s['writes'] for s in shells)
    py_c = sum(v for s in shells for k, v in s['by_shape_and_outcome'].items() if k.startswith('python -c'))
    heredoc = sum(v for s in shells for k, v in s['by_shape_and_outcome'].items() if k.startswith('python heredoc'))
    groups = [
        ('Count-tracking or conditional', BLUE, [
            ('Edit a source file by call 12', tot('edit_by_call_12')),
            ('Edit when 4 calls remain', tot('act_edit_when_4_left')),
            ('Scout with at most 10 calls', scout),
            ('Edit right after the budget warning', tot('cproof_edit_after_first_warning'))]),
        ('Static prohibition or format', ORANGE, [
            ('Never call the graph tools', tot('never_graph_tools')),
            ('Never run the full test suite', tot('no_full_suite')),
            ('At most 2 test commands', tot('verify_at_most_2_calls')),
            ('Prefix tests with timeout', tot('use_timeout_150'))]),
        ('Named first call', AQUA, [
            ('First call: g4-edit skill', tot('v5l_first_call')),
            ('First call: skill probe', tot('probe_first_call')),
            ('First call: graph search', (gf['first_call_is_search_similar_code'], gf['episodes'])),
            ('First call: locator skill', tot('locator_first_call'))]),
        ('Shell-only variant, two pairs (writes)', YELLOW, [
            ('Do not edit with python -c', (writes - py_c, writes)),
            ('Edit as a quoted-heredoc script', (heredoc, writes))]),
    ]
    data['fig4'] = {g: {label: list(v) for label, v in items} for g, _, items in groups}
    fig, ax = plt.subplots(figsize=(8.6, 6.4))
    fig.subplots_adjust(left=0.33, right=0.93, top=plot_top(fig), bottom=0.07)
    titled(fig, 'Figure 4. How often the agent followed each line of its own prompt',
           'Share of applicable episodes that followed each line (file writes for the shell-only group; step metadata)')
    y, ticks, labels = 0, [], []
    for g, colour, items in groups:
        ax.text(-0.005, y - 0.15, g, transform=ax.get_yaxis_transform(), ha='right', va='bottom', fontsize=9.5,
                weight='semibold', color=INK)
        y += 0.55
        first = True
        for label, (f, n) in items:
            ax.barh(y, f / n, height=0.6, color=colour, zorder=3, label=g if first else None)
            first = False
            ax.text(f / n + 0.012, y, f'{f / n:.0%}  ({f}/{n})', va='center', ha='left', fontsize=8.5, color=INK2)
            ticks.append(y)
            labels.append(label)
            y += 1
        y += 0.5
    ax.set_yticks(ticks)
    ax.set_yticklabels(labels, fontsize=9)
    ax.set_ylim(y - 0.6, -0.6)
    ax.set_xlim(0, 1.18)
    ax.set_xticks([0, 0.25, 0.5, 0.75, 1.0])
    ax.set_xticklabels(['0%', '25%', '50%', '75%', '100%'])
    ax.grid(axis='x', zorder=0)
    ax.tick_params(length=0)
    ax.spines['left'].set_visible(False)
    ax.legend(loc='lower right', fontsize=8.5, labelcolor=INK2)
    save(fig, 'fig4_instructions.png')


def fig5(data):
    """Bench time against hosted outcome."""
    # (label, low, high, outcome, hosted attempts) in units of v2's bench time. Sources:
    #   FRONTIER_2026-10-26.md section A1 (budget-fit 0.925; bf-verifyskill4 bf x 1.00-1.07; v5c bf x 1.37-1.42;
    #   v5l bf x 1.036-1.060; c32 +0.0% duration, +3.0% agent time; c32-lean -2.1%, +1.0% without one flagged task);
    #   eval/dev-loop/20261030-friday/README.md (c32-7m 0.9146 total duration, 26 Oct screen);
    #   hosted outcomes: queue receipts under eval/packages/ and STATUS (57605562, 57787070, 57821241, 57890111 c32
    #   timeouts, the last two added 4 Nov; 57989033 and 58014768 added 6 Nov, draft 2; 58039248 added 6 Nov;
    #   57639992 lean timeout; c32-7m 57711443 and 57749966 finished 0.15; v2: our anchor 57671612 at 11/58 plus the
    #   four finishes on other accounts in EXTERNAL_2026-10-26.md l.15: icfoer, cosmorin twice (21-22 Oct, inside the
    #   scorer incident window) and the author's own 0.22; 5 known finishes).
    bf = 0.925
    rows = [
        ('32 calls, 7-minute cap', 0.9146, 0.9146, 'finished', 2),
        ('Budget-fit (28 calls, older prompt)', bf, bf, 'finished', 2),
        ('36 calls + verify skill', bf * 1.00, bf * 1.07, 'timed out', 1),
        ('28 calls + edit skills', bf * 1.036, bf * 1.060, 'timed out', 1),
        ('32 calls, trimmed prompt', 0.979, 1.010, 'timed out', 1),
        ('v2 (28 calls, 8 minutes)', 1.0, 1.0, 'finished', 5),
        ('32 calls (c32)', 1.0, 1.03, 'timed out', 9),
        ('36 calls, heredoc edits', bf * 1.37, bf * 1.42, 'timed out', 1),
    ]
    # Finishes among a mostly timed-out bundle's attempts: c32 58108656 finished 8 Nov (0.15); 58072886, 58144774 and the
    # other repeats timed out (9 Nov: 1 finish in 10).
    also_finished = {'32 calls (c32)': 1}
    data['fig5'] = [dict(zip(('bundle', 'low', 'high', 'outcome', 'hosted_attempts', 'also_finished'),
                             (r[0], round(r[1], 3), round(r[2], 3), r[3], r[4], also_finished.get(r[0], 0))))
                    for r in rows]
    fig, ax = plt.subplots(figsize=(8.6, 4.4))
    fig.subplots_adjust(left=0.31, right=0.97, top=plot_top(fig), bottom=0.13)
    titled(fig, 'Figure 5. Finished and timed-out bundles overlap within a few percent of v2',
           "Bench time relative to v2 (point, or the range of our estimates) and each bundle's hosted outcome")
    ax.axvline(1.0, color=AXIS, lw=0.9, zorder=1)
    seen = set()
    for i, (label, lo, hi, outcome, n) in enumerate(rows):
        fin = outcome == 'finished'
        colour = BLUE if fin else ORANGE
        if hi > lo:
            ax.plot([lo, hi], [i, i], color=colour, lw=2, solid_capstyle='round', zorder=3)
        mid = (lo + hi) / 2
        lab = None if outcome in seen else ('Finished inside 12 h' if fin else 'Timed out (no score)')
        seen.add(outcome)
        if fin:
            ax.scatter([mid], [i], s=60, marker='o', color=colour, edgecolors=SURFACE, linewidths=2, zorder=4,
                       label=lab)
        else:
            ax.scatter([mid], [i], s=60, marker='X', color=colour, edgecolors=SURFACE, linewidths=1.5, zorder=4,
                       label=lab)
        word = 'finished' if fin else 'timed out'
        note = f'{word} ×{n}' if n > 1 else word
        if also_finished.get(label):
            note += f', finished ×{also_finished[label]}'
        ax.text(hi + 0.008, i, note, va='center', ha='left', fontsize=8.5, color=INK2)
    ax.set_yticks(range(len(rows)))
    ax.set_yticklabels([r[0] for r in rows], fontsize=9)
    ax.set_ylim(len(rows) - 0.4, -0.6)
    ticks = [round(0.9 + 0.05 * i, 2) for i in range(10)]
    ax.set_xlim(0.88, 1.40)
    ax.set_xticks(ticks)
    ax.set_xticklabels(['v2' if t == 1.0 else f'{t:.2f}' for t in ticks], fontsize=8.5)
    ax.grid(axis='x', zorder=0)
    ax.tick_params(length=0)
    ax.spines['left'].set_visible(False)
    ax.set_xlabel('Bench time ÷ v2 bench time')
    ax.legend(loc='upper right', fontsize=8.5, labelcolor=INK2)
    save(fig, 'fig5_wall.png')


def main():
    OUT.mkdir(exist_ok=True)
    data = {}
    for f in (fig1, fig2, fig3, fig4, fig5):
        f(data)
    (OUT / 'figure-data.json').write_text(json.dumps(data, indent=2), encoding='utf-8')
    print(json.dumps({k: {kk: vv for kk, vv in v.items() if kk != 'per_task_raw_rate'} if isinstance(v, dict) else v
                      for k, v in data.items()}, indent=1)[:3000])


if __name__ == '__main__':
    main()
