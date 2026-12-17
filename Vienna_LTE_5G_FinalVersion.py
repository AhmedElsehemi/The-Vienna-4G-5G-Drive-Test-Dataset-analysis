from pathlib import Path
import csv, subprocess, sys
import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
from streamlit.runtime import exists as running_in_streamlit


REPROCESS = False
FROZEN = getattr(sys, "frozen", False)
SCRIPT = "vienna_csv.py"
ROOT = Path(__file__).resolve().parent
OUT = Path(__file__).resolve().parent / "out"
IMG = OUT / "images"
GRID, WEAK = 50, -110


# data processing
def process_data():
    from pyproj import Transformer
    OUT.mkdir(exist_ok=True)
    TO_AT = Transformer.from_crs(4326, 31287, always_xy=True)

    def find(name, suffixes):
        for suffix in suffixes:
            hits = sorted((p for p in ROOT.rglob(name + suffix) if p.is_file()), key=lambda p: len(p.parts))
            if hits:
                print(f"using {hits[0]}")
                return hits[0]

    def load(name):
        path = find(name, [".csv"])
        if path is None:
            sys.exit(f"{name}.csv not found under {ROOT}")
        with open(path, encoding="utf-8-sig") as f:
            sep = csv.Sniffer().sniff(f.readline(), delimiters=",;\t").delimiter
        df = pd.read_csv(path, sep=sep, encoding="utf-8-sig", low_memory=False)
        df = df.loc[:, ~df.columns.str.match(r"Unnamed|__index|$")].reset_index(drop=True)
        if "operator" in df:
            df["operator"] = df.operator.astype(str)
        for col in ("enb_id", "sector_id", "channel_number", "pci", "latitude", "longitude"):
            if col in df:
                df[col] = pd.to_numeric(df[col], errors="coerce")
        x, y = TO_AT.transform(df.longitude.to_numpy(float), df.latitude.to_numpy(float))
        return df.assign(x=np.where(np.isfinite(x), x, np.nan), y=np.where(np.isfinite(y), y, np.nan))

    def attach_cells(m, cells, keys):
        c = cells[keys + ["x", "y", "height_m", "azimuth_deg"]].rename(columns={"x": "cx", "y": "cy"})
        m = m.reset_index(drop=True).rename_axis("row").reset_index()
        j = m.merge(c, on=keys, how="left")
        j["dist_m"] = np.hypot(j.x - j.cx, j.y - j.cy)
        j = j.sort_values("dist_m").drop_duplicates("row").sort_values("row")
        j.loc[j.dist_m > 5000, ["cx", "cy", "dist_m", "height_m", "azimuth_deg"]] = np.nan
        bearing = np.degrees(np.arctan2(j.x - j.cx, j.y - j.cy))
        j["off_azimuth"] = (bearing - j.azimuth_deg + 180) % 360 - 180
        return j.drop(columns="row")

    def read_raster(tag, extent):
        path = find(f"{tag}_complete_31287", [".tif"])
        if path is None:
            sys.exit(f"{tag}_complete_31287.tif not found under {ROOT}")
        import rasterio
        from rasterio.windows import Window, from_bounds
        with rasterio.open(path) as src:
            win = from_bounds(*extent, transform=src.transform).round_offsets().round_lengths()
            win = win.intersection(Window(0, 0, src.width, src.height))
            step = max(1.0, 5 / abs(src.res[0]))
            shape = (max(1, int(win.height / step)), max(1, int(win.width / step)))
            data = src.read(1, window=win, out_shape=shape, masked=True).astype("float32").filled(np.nan)
            tr = src.window_transform(win) * rasterio.Affine.scale(win.width / shape[1], win.height / shape[0])
            print(f"  {tag}: {src.crs}, res {src.res}, dtype {src.dtypes[0]}, "
                  f"min/max {np.nanmin(data)} / {np.nanmax(data)}")
        if tag == "bkm":
            k = max(1, max(data.shape) // 3000)
            left, top = tr * (0, 0)
            right, bottom = tr * (data.shape[1], data.shape[0])
            np.savez_compressed(OUT / "bkm_background.npz", image=data[::k, ::k] > 0,
                                extent=[left, right, bottom, top])
        return data, ~tr

    def sample(raster, x, y):
        data, inverse = raster
        col, row = inverse * (np.asarray(x, float), np.asarray(y, float))
        ok = (col >= 0) & (row >= 0) & (col < data.shape[1]) & (row < data.shape[0])
        out = np.full(len(col), np.nan, "float32")
        out[ok] = data[row[ok].astype(int), col[ok].astype(int)]
        return out

    def add_rasters(df, rasters):
        for tag, r in rasters.items():
            df[tag] = sample(r, df.x, df.y)
        if "bkm" in rasters and df.cx.notna().any():
            d = df[df.cx.notna()]
            total, count = np.zeros(len(d)), np.zeros(len(d))
            for t in np.linspace(0.05, 0.95, 19):
                v = sample(rasters["bkm"], d.x + t * (d.cx - d.x), d.y + t * (d.cy - d.y))
                total += v > 0
                count += np.isfinite(v)
            df.loc[d.index, "built_share"] = total / np.where(count > 0, count, np.nan)
        return df

    cells = {"LTE": load("cell_info_final_lte"), "5G": load("cell_info_final_5g")}
    for tech, c in cells.items():
        c.to_parquet(OUT / f"cells_{tech}.parquet")

    data = {(src, t): load(f"{src}_data_{t.lower()}") for src in ("phone", "scanner") for t in ("LTE", "5G")}
    pts = pd.concat([d[["x", "y"]] for d in [*data.values(), *cells.values()]])
    extent = (pts.x.min() - 100, pts.y.min() - 100, pts.x.max() + 100, pts.y.max() + 100)
    rasters = {tag: r for tag in ("bkm", "glm") if (r := read_raster(tag, extent)) is not None}

    frames = []
    for (source, tech), m in data.items():
        if "cinr_db" in m:
            m = m.rename(columns={"cinr_db": "sinr_db"})
        keys = ["operator", "enb_id", "sector_id"] if tech == "LTE" else ["operator", "channel_number", "pci"]
        m = attach_cells(m, cells[tech], keys)
        print(f"{source} {tech}: {len(m):,} rows, {m.cx.notna().mean():.0%} matched to a site")
        frames.append(add_rasters(m, rasters).assign(source=source, tech=tech))

    pd.concat(frames, ignore_index=True).to_parquet(OUT / "measurements.parquet")
    print("processing done")


#  images and briefing
def export_results():
    import matplotlib
    matplotlib.use("Agg", force=True)
    import matplotlib.pyplot as plt

    OUT.mkdir(parents=True, exist_ok=True)
    IMG.mkdir(parents=True, exist_ok=True)
    df = pd.read_parquet(OUT / "measurements.parquet")
    cells = {t: pd.read_parquet(OUT / f"cells_{t}.parquet") for t in ("LTE", "5G")}
    missing_op = int(df.operator.isin(["nan", "None", ""]).sum() + df.operator.isna().sum())
    df = df[df.operator.notna() & ~df.operator.isin(["nan", "None", ""])]
    COLORS = {o: f"C{i}" for i, o in enumerate(sorted(df.operator.unique()))}

    def strongest(d):
        return d.sort_values("rsrp_dbm", ascending=False).drop_duplicates(["source", "operator", "measurement_id"])

    def grid(d):
        return (d.assign(gx=d.x // GRID, gy=d.y // GRID)
                 .groupby(["operator", "gx", "gy"], as_index=False)[["x", "y", "rsrp_dbm"]].median())

    def save(fig, folder, name, title):
        fig.axes[0].set_title(title)
        folder.mkdir(parents=True, exist_ok=True)
        fig.savefig(folder / f"{name}.png", dpi=150, bbox_inches="tight")
        plt.close(fig)

    def lines(data, xcol, folder, name, title, xlabel, log=False):
        fig, ax = plt.subplots(figsize=(8, 5))
        for op, g in data.groupby("operator"):
            s = g.groupby(xcol).rsrp_dbm.median()
            ax.plot(s.index, s.values, marker="o", label=op, color=COLORS[op])
        if log:
            ax.set_xscale("log")
        ax.set(xlabel=xlabel, ylabel="median RSRP (dBm)")
        ax.legend(title="operator")
        save(fig, folder, name, title)

    def charts(raw, best, tech, source):
        folder, label = IMG / f"{tech}_{source}", f"{tech} {source}"
        q = "CINR" if (source, tech) == ("scanner", "LTE") else "SINR"

        cell = grid(best).groupby(["gx", "gy"], as_index=False)[["x", "y", "rsrp_dbm"]].max()
        fig, ax = plt.subplots(figsize=(10, 8))
        sc = ax.scatter(cell.x, cell.y, c=cell.rsrp_dbm, s=4, cmap="turbo", vmin=-125, vmax=-65)
        lim = ax.get_xlim(), ax.get_ylim()
        background_path = OUT / "bkm_background.npz"
        if background_path.exists():
            with np.load(background_path) as bg:
                ax.imshow(bg["image"], extent=bg["extent"],
                          cmap="Greys", alpha=0.35, zorder=0)
        ax.scatter(cells[tech].x, cells[tech].y, c="black", marker="^", s=15, label="sites")
        ax.set(xlim=lim[0], ylim=lim[1], xlabel="x (EPSG:31287, m)", ylabel="y (m)", aspect="equal")
        ax.legend()
        fig.colorbar(sc, ax=ax, label="best RSRP (dBm)", shrink=0.7)
        save(fig, folder, "1_coverage_map", f"{label}: coverage, 50 m squares")

        fig, ax = plt.subplots(figsize=(8, 5))
        for op, g in best.dropna(subset=["rsrp_dbm"]).groupby("operator"):
            v = np.sort(g.rsrp_dbm)
            ax.plot(v, np.arange(1, len(v) + 1) / len(v), label=op, color=COLORS[op])
        ax.set(xlabel="RSRP (dBm)", ylabel="share of points at or below")
        ax.legend()
        save(fig, folder, "2_rsrp_cdf", f"{label}: RSRP by operator")

        if source == "phone":
            t = best.dropna(subset=["sinr_db", "dl_throughput_mbps"])
            if len(t):
                fig, ax = plt.subplots(figsize=(8, 5))
                h = ax.hist2d(t.sinr_db, t.dl_throughput_mbps, bins=40, cmin=1)
                ax.set(xlabel=f"{q} (dB)", ylabel="downlink (Mbps)")
                fig.colorbar(h[3], ax=ax, label="points")
                save(fig, folder, "3_throughput_vs_sinr", f"{label}: throughput vs {q}")

        m = raw.dropna(subset=["dist_m", "rsrp_dbm"])
        if len(m):
            edges = np.geomspace(20, 5000, 25)
            mids = np.sqrt(edges[:-1] * edges[1:])
            i = np.digitize(m.dist_m, edges) - 1
            ok = (i >= 0) & (i < len(mids))
            lines(m[ok].assign(d=mids[i[ok]]), "d", folder, "4_distance",
                  f"{label}: RSRP vs distance", "distance to site (m)", log=True)

        m = raw.dropna(subset=["off_azimuth", "rsrp_dbm"])
        if len(m):
            lines(m.assign(a=(m.off_azimuth // 15) * 15 + 7.5), "a", folder, "5_antenna_angle",
                  f"{label}: RSRP vs antenna angle", "degrees off azimuth")

        if tech == "5G" and raw.beam_index.notna().any():
            lines(raw, "beam_index", folder, "7_beams", f"{label}: RSRP per beam", "beam index")
        elif tech == "LTE":
            lines(raw.assign(mhz=(raw.frequency_khz / 1000).round(1).astype(str)), "mhz", folder,
                  "7_frequency", f"{label}: RSRP per frequency", "MHz")

        if "built_share" in raw and raw.built_share.notna().any():
            lines(raw.assign(b=(raw.built_share * 10).round() / 10), "b", folder, "8_buildings",
                  f"{label}: RSRP vs buildings on path", "share of path over buildings")

        if "glm" in raw and raw.glm.nunique() > 1:
            m = raw.dropna(subset=["glm"])
            bins = pd.qcut(m.glm, 10, duplicates="drop")
            lines(m.assign(g=m.groupby(bins, observed=True).glm.transform("median")), "g", folder,
                  "9_glm", f"{label}: RSRP vs GLM", "GLM raster value")

    rows = []
    for tech in ("LTE", "5G"):
        for source in ("phone", "scanner"):
            raw = df[(df.tech == tech) & (df.source == source)]
            if raw.empty:
                continue
            best = strongest(raw)
            print(f"charts for {tech} {source}...")
            charts(raw, best, tech, source)
            for op, g in best.groupby("operator"):
                r = raw[raw.operator == op]
                med = lambda c: round(float(g[c].median()), 1) if c in g and g[c].notna().any() else None
                rows.append({"tech": tech, "source": source, "operator": op, "rows": len(r), "points": len(g),
                             "site_match_%": round(100 * r.cx.notna().mean(), 1),
                             "median_rsrp": med("rsrp_dbm"), "median_rsrq": med("rsrq_db"),
                             "median_sinr": med("sinr_db"),
                             "weak_%": round(100 * (g.rsrp_dbm < WEAK).mean(), 1),
                             "median_dl": med("dl_throughput_mbps") if source == "phone" else None,
                             "median_ul": med("ul_throughput_mbps") if source == "phone" else None})

        p, s = (grid(strongest(df[(df.tech == tech) & (df.source == k)])) for k in ("phone", "scanner"))
        j = p.merge(s, on=["operator", "gx", "gy"], suffixes=("_p", "_s"))
        if len(j):
            fig, ax = plt.subplots(figsize=(8, 5))
            for op, g in j.groupby("operator"):
                ax.hist(g.rsrp_dbm_p - g.rsrp_dbm_s, bins=40, alpha=0.5, label=op, color=COLORS[op])
            ax.set(xlabel="phone minus scanner RSRP (dB)", ylabel="50 m squares")
            ax.legend()
            save(fig, IMG / f"{tech}_comparison", "6_phone_vs_scanner", f"{tech}: phone vs scanner")

    summary = pd.DataFrame(rows)
    summary.to_csv(OUT / "briefing_summary.csv", index=False)
    table = summary.astype(object).where(summary.notna(), "-")
    md = ["# Data briefing", "",
          f"- Rows analysed: {len(df):,}",
          f"- Rows dropped for missing operator: {missing_op:,}",
          f"- Operators: {', '.join(COLORS)}",
          f"- Weak coverage means best RSRP below {WEAK} dBm",
          "- Points are one per measurement ID and operator (strongest cell or beam)",
          "- Scanner LTE reports CINR in the SINR column", "",
          "| " + " | ".join(table.columns) + " |",
          "|" + "---|" * len(table.columns)]
    md += ["| " + " | ".join(map(str, r)) + " |" for r in table.values]
    (OUT / "briefing.md").write_text("\n".join(md), encoding="utf-8")
    print(f"saved {len(list(IMG.rglob('*.png')))} images to {IMG}")
    print(f"briefing: {OUT / 'briefing.md'}")


#  dashboard
def dashboard():
    st.set_page_config(page_title="Vienna 4G/5G", layout="wide")
    st.markdown("<style>.block-container{padding:2.2rem 1rem 0}h3{padding:0}"
                "[data-testid=stMetricValue]{font-size:1.4rem}"
                "[data-testid=stVerticalBlock]{gap:.4rem}</style>", unsafe_allow_html=True)
    H = 300

    @st.cache_data
    def load():
        d = pd.read_parquet(OUT / "measurements.parquet")
        d = d[d.operator.notna() & ~d.operator.isin(["nan", "None", ""])]
        return d, {t: pd.read_parquet(OUT / f"cells_{t}.parquet") for t in ("LTE", "5G")}

    df, cells = load()
    names = sorted(df.operator.unique())
    colors = dict(zip(names, ["#0072B2", "#E69F00", "#009E73", "#CC79A7", "#56B4E9", "#D55E00"]))
    style = dict(color="operator", color_discrete_map=colors, category_orders={"operator": names})

    sb = st.sidebar
    sb.header("Filters")
    tech = sb.radio("Technology", ["LTE", "5G"], horizontal=True)
    source = sb.radio("Source", ["phone", "scanner"], horizontal=True)
    ops = sb.multiselect("Operators", names, names)
    weak = sb.slider("Weak-coverage limit (dBm)", -130, -80, -110)
    metrics = {"Signal strength, RSRP (dBm)": "rsrp_dbm", "Signal quality, SINR/CINR (dB)": "sinr_db"}
    if source == "phone":
        metrics["Download speed (Mbps)"] = "dl_throughput_mbps"
    label = sb.selectbox("Key Performance Indicators (KPIs)", list(metrics))
    sb.caption("Drag to zoom a chart, scroll to zoom the map, double-click to reset. "
               "Click a legend entry to hide it.")

    both = df[(df.tech == tech) & df.operator.isin(ops)]
    raw = both[both.source == source]
    if raw.empty:
        st.warning("No data for this selection.")
        return

    def strongest(d):
        return d.sort_values("rsrp_dbm", ascending=False).drop_duplicates(["source", "operator", "measurement_id"])

    def grid(d, value="rsrp_dbm"):
        return (d.assign(gx=d.x // GRID, gy=d.y // GRID)
                 .groupby(["operator", "gx", "gy"], as_index=False)[["latitude", "longitude", value]].median())

    best = strongest(raw)
    q = "CINR" if (source, tech) == ("scanner", "LTE") else "SINR"

    st.subheader(f"Where is Vienna's {tech} coverage strong, and why?")
    k = st.columns(4)
    k[0].metric("Measurement points", f"{len(best):,}")
    k[1].metric("Median RSRP", f"{best.rsrp_dbm.median():.1f} dBm")
    k[2].metric(f"Median {q}", f"{best.sinr_db.median():.1f} dB")
    k[3].metric(f"Below {weak} dBm", f"{(best.rsrp_dbm < weak).mean():.1%}")

    found = []
    med = best.groupby("operator").rsrp_dbm.median().dropna().sort_values()
    if len(med) > 1:
        found.append(f"**{med.index[-1]}** has the highest median RSRP, "
                     f"{med.iloc[-1] - med.iloc[0]:.1f} dB above **{med.index[0]}**.")
    if source == "phone":
        t = best.dropna(subset=["sinr_db", "dl_throughput_mbps"])
        if len(t) >= 20:
            lo, hi = t.sinr_db.quantile([0.25, 0.75])
            a, b = (t[t.sinr_db <= lo].dl_throughput_mbps.median(),
                    t[t.sinr_db >= hi].dl_throughput_mbps.median())
            found.append(f"Median download is {a:.0f} Mbps in the lowest-{q} quarter "
                         f"and {b:.0f} Mbps in the highest.")
    m = raw.dropna(subset=["dist_m", "rsrp_dbm"])
    near, far = m[m.dist_m < 200].rsrp_dbm, m[m.dist_m > 600].rsrp_dbm
    if len(near) >= 20 and len(far) >= 20:
        d = near.median() - far.median()
        found.append(f"Within 200 m of a site, RSRP is {abs(d):.1f} dB "
                     f"{'higher' if d >= 0 else 'lower'} than beyond 600 m.")
    st.info(" ".join(found) or "Too little data in this selection to state a finding.")

    def show(col, fig, title, **layout):
        fig.update_layout(title=title, height=H, margin=dict(l=10, r=10, t=40, b=10),
                          legend_title_text="", **layout)
        col.plotly_chart(fig, width="stretch", config={"scrollZoom": True})

    def trend(data, x, title, xlabel, log=False):
        g = data.dropna(subset=[x, "rsrp_dbm"]).groupby(["operator", x], as_index=False).rsrp_dbm.median()
        return px.line(g, x=x, y="rsrp_dbm", markers=True, log_x=log,
                       labels={x: xlabel, "rsrp_dbm": "median RSRP (dBm)"}, **style), title

    def band_chart():
        if tech == "5G":
            return trend(raw, "beam_index", "Which 5G beams are strongest?", "beam index")
        d = raw.sample(min(20000, len(raw)), random_state=0)
        d = d.assign(mhz=(d.frequency_khz / 1000).round().astype("Int64").astype(str))
        return px.box(d, x="mhz", y="rsrp_dbm", labels={"mhz": "frequency (MHz)",
                      "rsrp_dbm": "RSRP (dBm)"}, **style), "Signal strength by frequency"

    tab1, tab2 = st.tabs(["Overview", "What influences the signal?"])
    with tab1:
        left, right = st.columns(2)
        value = metrics[label]
        data = best if value != "rsrp_dbm" else raw.pipe(strongest)
        cell = (grid(data.dropna(subset=[value]), value)
                .groupby(["gx", "gy"], as_index=False)[["latitude", "longitude", value]].max())
        fig = px.scatter_map(cell, lat="latitude", lon="longitude", color=value, zoom=11.5,
                             color_continuous_scale="Viridis", map_style="carto-positron",
                             range_color=list(cell[value].quantile([0.02, 0.98])),
                             labels={value: ""})
        s = cells[tech][cells[tech].operator.isin(ops)].drop_duplicates(["latitude", "longitude"])
        fig.add_trace(go.Scattermap(lat=s.latitude, lon=s.longitude, mode="markers", name="sites",
                                    marker=dict(size=6, color="#D55E00"), showlegend=False))
        show(left, fig, f"{label}, 50 m squares (orange: sites)", uirevision=tech)

        show(right, px.ecdf(best.sample(min(20000, len(best)), random_state=0), x="rsrp_dbm",
                            labels={"rsrp_dbm": "RSRP (dBm)"}, **style)
             .add_vline(x=weak, line_dash="dash"), "Operator comparison (further right is better)")

        left, right = st.columns(2)
        t = best.dropna(subset=["sinr_db", "dl_throughput_mbps"]) if source == "phone" else best.iloc[:0]
        if len(t):
            show(left, px.density_heatmap(t, x="sinr_db", y="dl_throughput_mbps", nbinsx=40, nbinsy=30,
                 color_continuous_scale="Viridis", labels={"sinr_db": f"{q} (dB)",
                 "dl_throughput_mbps": "download (Mbps)"}), "Cleaner signal and download speed")
        else:
            show(left, px.histogram(best, x="sinr_db", histnorm="percent", barmode="overlay",
                 opacity=0.6, labels={"sinr_db": f"{q} (dB)"}, **style), f"Signal quality ({q})")
        if len(m):
            bins = np.geomspace(20, 5000, 25)
            i = np.clip(np.digitize(m.dist_m, bins) - 1, 0, len(bins) - 2)
            show(right, *trend(m.assign(d=np.sqrt(bins[:-1] * bins[1:])[i].round()), "d",
                               "Signal and distance to the site", "distance (m, log)", log=True))
        else:
            show(right, *band_chart())

    with tab2:
        row1, row2 = st.columns(3), st.columns(3)
        slots = iter([*row1, *row2])
        a = raw.dropna(subset=["off_azimuth"])
        if len(a):
            show(next(slots), *trend(a.assign(deg=(a.off_azimuth // 15) * 15 + 7.5), "deg",
                                     "Antenna direction", "degrees off azimuth"))
        if len(m):
            show(next(slots), *band_chart())
        if "built_share" in raw and raw.built_share.notna().any():
            show(next(slots), *trend(raw.assign(b=(raw.built_share * 10).round() * 10), "b",
                                     "Buildings on the path", "% of path over buildings"))
        if "glm" in raw and raw.glm.nunique() > 1:
            g = raw.dropna(subset=["glm"])
            level = g.groupby(pd.qcut(g.glm, 10, duplicates="drop"), observed=True).glm.transform("median")
            show(next(slots), *trend(g.assign(g=level), "g", "GLM raster value", "GLM value"))
        p, sc = (grid(strongest(both[both.source == s_])) for s_ in ("phone", "scanner"))
        j = p.merge(sc, on=["operator", "gx", "gy"], suffixes=("_p", "_s"))
        if len(j):
            j["diff"] = j.rsrp_dbm_p - j.rsrp_dbm_s
            show(next(slots), px.histogram(j, x="diff", barmode="overlay", opacity=0.6,
                 labels={"diff": "phone minus scanner (dB)"}, **style), "Phone vs scanner, same square")


# EXE
def build_exe():
    import os, PyInstaller.__main__
    me = Path(__file__).resolve()
    args = [str(me), "--onefile", "--noconfirm", "--clean", "--name", me.stem,
            "--collect-all", "streamlit", "--collect-all", "plotly", "--collect-all", "pyarrow",
            "--add-data", f"{me}{os.pathsep}."]
    for f in ("measurements.parquet", "cells_LTE.parquet", "cells_5G.parquet"):
        args += ["--add-data", f"{OUT / f}{os.pathsep}out"]
    for mod in ("rasterio", "pyproj", "matplotlib"):
        args += ["--exclude-module", mod]
    PyInstaller.__main__.run(args)


# start
if running_in_streamlit():
    dashboard()
elif __name__ == "__main__":
    if FROZEN:
        from streamlit.web import cli
        sys.argv = ["streamlit", "run", str(Path(sys._MEIPASS) / SCRIPT),
                    "--global.developmentMode=false", "--server.headless=false",
                    "--server.showEmailPrompt=false", "--browser.gatherUsageStats=false"]
        sys.exit(cli.main())
    fresh = REPROCESS or not (OUT / "measurements.parquet").exists()
    if fresh:
        process_data()

    briefing_missing = not (OUT / "briefing.md").exists()
    summary_missing = not (OUT / "briefing_summary.csv").exists()
    images_missing = not IMG.exists() or not any(IMG.rglob("*.png"))
    if fresh or briefing_missing or summary_missing or images_missing:
        print("Generating local PNG charts and briefing...")
        export_results()
    else:
        print(f"Existing charts found in: {IMG}")

    if "--build" in sys.argv:
        build_exe()
    else:
        subprocess.run([sys.executable, "-m", "streamlit", "run", str(Path(__file__).resolve())])