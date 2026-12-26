"""Calendar and coverage diagnostics for monthly allowances.

Run after compare_distance.py and eligibility.py. Set CROSS_RAW as in README.md.
To reconstruct the additional historical donor from the Hamburg raw files only:
python -B code/monthly_screen_checks.py --rebuild-donors
Set HAMBURG_RAW to the parent of Hamburg_all. The derived file contains only
historical data from the CC BY 4.0 sources credited in Hamburg.md.
"""
import argparse
import os
from pathlib import Path
import numpy as np
import pandas as pd
from eligibility import evaluate
from hamburg_months import vehicle
from monthly import OUT, P, pl, hu
from primary import hamburg

CUT = "2022-10"
DONOR = "hamburg_history_only.csv"


def supported():
    # Use historical windows only. No later outcome or attendance enters the gate.
    h = hamburg()
    n = h.loc[(h.h < CUT+"-01") & (h.air < 5)].groupby("bus").y.count()
    return set(n[n >= 30].index)


def rebuild(raw, folder):
    x = pd.read_csv(P / "datasets" / "hamburg_months.csv")
    extra = supported() - set(x.vehicle)
    roster = pd.read_csv(P / "ingest" / "roster.csv")
    frames = []
    for rec in roster[roster.bus.isin(extra)].to_dict("records"):
        m = vehicle((rec, raw))
        frames.append(m[m.month < CUT][["vehicle", "month", "days", "km", "energy", "records"]])
    d = pd.concat(frames, ignore_index=True)
    assert set(d.vehicle) == extra
    d.to_csv(folder / DONOR, index=False, float_format="%.10f")


def with_history(x, folder):
    ext = pd.read_csv(folder / DONOR)
    assert ext.month.lt(CUT).all() and not set(ext.vehicle) & set(x.vehicle)
    ext["temp"] = ext.month.map(x.groupby("month").temp.first())
    ext["y"] = ext.energy / ext.km
    z = pd.concat([x, ext], ignore_index=True)
    assert set(z.vehicle) == supported() and z.temp.notna().all()
    return z


def matched_result(d, label):
    values = []
    for _, v in d.groupby("vehicle"):
        a = np.average(v.C_month-v.A_month, weights=v.km)
        b = np.average(v.C_segment-v.A_segment, weights=v.km)
        values.append([a, b])
    p, q = np.asarray(values).T
    return dict(case=label, vehicles=len(p), months=len(d), km=d.km.sum(),
                quarters=d.records.sum(), C_better_segments=(q < -1e-10).sum(),
                reversals=(((p > 1e-10) & (q < -1e-10)) | ((p < -1e-10) & (q > 1e-10))).sum())


def distance_checks(x, donor_results):
    """Fixed allowances on retained records, plus the revised historical fit.

    For the historical fit only the smaller allowance changes. A lower bound on
    its loss increment relative to the larger allowance follows from the mass
    above the larger value. This proves the sign without imputing a score.
    """
    t = pd.read_csv(OUT / "distance_months.csv").query("spec == 'main'").copy()
    t = t.merge(x[["vehicle", "month", "reversals", "span_fraction"]],
                on=["vehicle", "month"], validate="one_to_one", how="left")
    assert t.reversals.notna().all()
    out = [matched_result(t, "original")]
    for limit in [0, .25, .50]:
        d = t[t.reversals.eq(0)]
        if limit:
            d = d[d.span_fraction.between(limit, 1)]
        out.append(matched_result(d, "fixed_coverage_"+str(limit)))
    # Refit on every historical donor, retaining identical test kilometres.
    u = t.copy()
    assert len(u) == donor_results["test"]
    assert np.allclose(u.C_mult, donor_results["C_multi"], atol=1e-10, rtol=0)
    assert (u.A_mult > donor_results["A_multi"]).all()
    assert (u.C_mult > u.A_mult).all()
    u["A_q"] = u.scale*donor_results["A_multi"]
    residual = u.energy/u.km-u.A_q
    u["A_month"] = residual.clip(lower=0)-.1*residual
    # More than 10% of each vehicle's km exceed C. For any lower A this
    # implies C has strictly lower interval loss. Use only its sign here.
    g = u.groupby("vehicle")[["km", "C_km_above"]].sum()
    assert (g.C_km_above/g.km > .1).all()
    assert ((u.C_segment-u.A_segment)*u.km).groupby(u.vehicle).sum().lt(0).all()
    out.append(matched_result(u, "history_roster_sign_only"))
    return pd.DataFrame(out)


def run(folder=P / "datasets", out=OUT):
    summary = []
    x = pd.read_csv(P / "datasets" / "hamburg_months.csv")
    x["y"] = x.energy / x.km
    reference = pd.read_csv(OUT / "eligibility_support.csv").query("case=='main'").set_index("city")
    for city, cut, d in [("Hamburg", CUT, x), ("GZM", "2025-01", pl()), ("Budapest", "2023-05", hu())]:
        if city != "Hamburg":
            d = d.rename(columns={"bus": "vehicle", "active": "days"})
            d["month"] = pd.to_datetime(d.m, format="%Y%m").dt.strftime("%Y-%m")
            if city == "GZM":
                d["y"] = d.elec
        def add(data, name, omitted=""):
            # Recompute eligibility, historical medians and both percentiles
            # after every deletion. Omitting a test month leaves the fit intact.
            r = evaluate(city, cut, data, "main")
            r.update(case=name, omitted=omitted)
            summary.append(r)
            return r
        base = add(d, "original")
        for field in ("A_multi", "C_multi", "test", "vehicles", "reduction"):
            assert np.isclose(base[field], reference.loc[city, field], rtol=1e-9)
        for month in sorted(d.loc[d.temp < 5, "month"].unique()):
            stage = "history" if month < cut else "test"
            r = add(d[d.month != month], "omit_"+stage, month)
            if stage == "test":
                for k in ("A_multi", "C_multi"):
                    assert r[k] == base[k]
        if city == "Hamburg":
            for limit in [0, .25, .50]:
                m = d[d.reversals.eq(0)]
                if limit:
                    m = m[m.span_fraction.between(limit, 1)]
                add(m, "refit_coverage_"+str(limit))
            donor = add(with_history(d, folder), "history_roster")
            dist = distance_checks(d, donor)
            dist.to_csv(out / "distance_screen.csv", index=False, float_format="%.12g")
            print(dist.to_string(index=False))
    z = pd.DataFrame(summary)
    z.to_csv(out / "monthly_screen.csv", index=False, float_format="%.12g")
    print(z[["city", "case", "omitted", "vehicles", "test", "A_multi", "C_multi", "reduction"]]
          .round(5).to_string(index=False))
    calendar = pd.read_csv(OUT / "eligibility_calendar.csv")
    rows = []
    # Only the month cutoff varies. The interval definition stays below 5 C.
    for cut in [4, 4.9, 5, 5.1, 6, 8]:
        for site in [*calendar.city.unique(), "all"]:
            d = calendar if site == "all" else calendar[calendar.city == site]
            outside = d.loc[d.station >= cut, "n"].sum()
            rows.append(dict(city=site, cutoff=cut, observations=d.n.sum(),
                             outside=outside, share=outside/d.n.sum()))
    pd.DataFrame(rows).to_csv(out / "calendar_screen.csv", index=False, float_format="%.12g")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--rebuild-donors", action="store_true")
    args = parser.parse_args()
    if args.rebuild_donors:
        rebuild(Path(os.environ.get("HAMBURG_RAW", "raw")), P / "datasets")
    else:
        run()

