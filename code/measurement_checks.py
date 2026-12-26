"""Cross-channel checks with the original time splits and equal weight per observation.
The comparison of two signed changes uses the same bus at both resolutions.
Positive switches indicate a move from cold history to all history.
"""
from pathlib import Path
import os
import numpy as np
import pandas as pd
from primary import P, OUT, hamburg, sources
from paired import paired




def score(df, key):
    rows = []
    for bus, d in df.groupby("bus"):
        a = d[d.train]
        c = a[a.air < 5]
        e = d[~d.train & (d.air < 5)]
        if len(c) < 30 or e.empty:
            continue
        assert a.h.max() < e.h.min()
        qa, qc = [np.quantile(v[key], .90, method="higher") for v in [a, c]]
        month = pd.factorize(e.h.dt.to_period("M"), sort=True)[0]
        result = paired(e[key].to_numpy(), qa, qc, .90, month)
        rows.append(dict(bus=bus, history=len(a), cold_history=len(c), qa=qa, qc=qc,
                         switch=result["lost"] - result["gained"], **result))
    return pd.DataFrame(rows)


def run(out=OUT):
    ref = pd.read_csv(OUT / "paired_vehicles.csv").query("case=='month'")
    frames, checks = [], []
    for city, d in sources():
        if city == "Zurich":
            continue
        r = ref[ref.city == city].set_index("bus")
        d = d[d.bus.isin(r.index) & d.y.notna()].copy()
        channels = {"soc": "y"}
        masks = {"all": np.ones(len(d), dtype=bool)}
        if city == "Goettingen":
            src = Path(os.environ.get("CROSS_RAW", "raw")) / "central/omniplus_lines_202312091505.csv"
            # sources() has already verified the file digest and removed repeated starts.
            meters = pd.read_csv(src, parse_dates=["start_time"]).rename(
                columns={"vehicle": "bus", "start_time": "h"})
            meters = meters[~meters.duplicated(["bus", "h"], keep=False)]
            d = d.merge(meters[["bus", "h", "distance", "W_el", "W_aux"]],
                        on=["bus", "h"], how="left", validate="one_to_one")
            assert d.distance.gt(0).all()
            d["difference"] = d.W_el - d.W_aux
            d["soc_rate"] = d.y / d.distance
            d["energy_rate"] = d.W_el / d.distance
            channels.update(kWh="W_el", auxiliary="W_aux", difference="difference",
                            soc_per_km="soc_rate", kWh_per_km="energy_rate")
            masks["trip_screen"] = (d.distance.between(10, 15) & d.y.between(0, 20)
                                    & d.W_el.gt(0) & d.W_aux.between(0, 30))
            for phase, v in [("history", d[d.train]), ("cold_history", d[d.train & (d.air < 5)]),
                             ("cold_test", d[~d.train & (d.air < 5)])]:
                checks.append(dict(period=phase, n=len(v), min_kWh=v.W_el.min(),
                                   max_kWh=v.W_el.max(), nonpositive=(v.W_el <= 0).sum(),
                                   negative_diff=(v.difference < 0).sum(),
                                   soc_total_rank_correlation=v.y.corr(v.W_el, method="spearman")))
            # Drop tails using limits estimated solely from each bus's earlier trips.
            q = d[d.train].groupby("bus").W_el.quantile([.01, .99]).unstack()
            masks["inner_98"] = d.W_el.between(d.bus.map(q[.01]), d.bus.map(q[.99]))
        elif city == "Hamburg":
            heat = d.loc[d.panel == "electric", "bus"].unique()
            h = hamburg()[["bus", "h", "jump", "rise"]]
            d = d.merge(h, on=["bus", "h"], how="left", validate="one_to_one")
            stable = d.y.between(0, 12) & d.jump.le(.02+1e-12) & d.rise.le(.02+1e-12)
            masks["stable_test"] = d.train | stable
            masks["stable_both"] = stable
        else:
            f = pd.read_csv(P / "nordic" / "hours.csv", parse_dates=["h"])
            d = d.merge(f[["bus", "h", "first", "continuous", "km"]],
                        on=["bus", "h"], how="left", validate="one_to_one")
            assert d.km.gt(0).all()
            d["energy_rate"] = d.y / d.km
            channels = dict(kWh="y", kWh_per_km="energy_rate")
            masks["omit_first"] = ~d["first"]
            masks["continuous"] = d.continuous
        assert np.isfinite(d[list(channels.values())]).all().all()
        for case, valid in masks.items():
            first = None
            for channel, field in channels.items():
                z = score(d[valid], field)
                if first is None:
                    first = z.set_index("bus")
                else:
                    assert z.bus.tolist() == first.index.tolist()
                    assert z.n.eq(z.bus.map(first.n)).all()
                z["city"], z["case"], z["channel"] = city, case, channel
                z["ref_switch"] = z.bus.map(r.lost-r.gained)
                z["first_switch"] = z.bus.map(first.switch)
                if case == "all" and field == "y":
                    for col in ("n", "A", "C", "Am", "Cm", "reverse"):
                        assert np.allclose(z[col], z.bus.map(r[col]), rtol=0, atol=1e-9)
                frames.append(z)
    detail = pd.concat(frames, ignore_index=True)
    stats = []
    for (city, case, channel), s in detail.groupby(["city", "case", "channel"], sort=False):
        a = dict(city=city, case=case, channel=channel, buses=len(s),
                 equal_q=s.qa.eq(s.qc).sum(), history=s.history.sum(), n=s.n.sum(),
                 groups=s.blocks.sum(), C_to_A=s.lost.sum(), A_to_C=s.gained.sum(),
                 reversals=s.reverse.sum(), heated_reversals=s[s.bus.isin(heat)].reverse.sum()
                 if city == "Hamburg" else np.nan)
        for col in ("A", "C", "Am", "Cm", "raw", "mean"):
            a[col] = np.average(s[col], weights=s.n)
        for col in ("hit_C", "hidden_C"):
            a[col] = s[col].sum()
        for label in ("ref", "first"):
            prod = s.switch*s[label+"_switch"]
            a["same_direction_"+label] = (prod > 0).sum()
            a["opposite_direction_"+label] = (prod < 0).sum()
        stats.append(a)
    results = pd.DataFrame(stats)
    # Matched directions for total electricity and SOC (per trip and per km).
    overlap = []
    go = detail.loc[detail.city == "Goettingen"]
    for case, s in go.groupby("case"):
        z = s.pivot(index="bus", columns="channel", values="switch")
        for a, b in [("soc", "kWh"), ("soc_per_km", "kWh_per_km"),
                     ("kWh", "auxiliary"), ("kWh", "difference")]:
            assert z[[a, b]].notna().all().all()
            prod = z[a] * z[b]
            overlap.append(dict(case=case, left=a, right=b, buses=len(z),
                                left_switch=z[a].abs().sum(), right_switch=z[b].abs().sum(),
                                same_direction=(prod > 0).sum(), opposite_direction=(prod < 0).sum()))
    for name, table in [("measurement_buses", detail), ("measurement_checks", results),
                        ("go_channel_checks", pd.DataFrame(checks)),
                        ("go_switch_overlap", pd.DataFrame(overlap))]:
        table.to_csv(out / (name+".csv"), index=False, float_format="%.12g")
    print(results.round(5).to_string(index=False))


if __name__ == "__main__":
    run()

