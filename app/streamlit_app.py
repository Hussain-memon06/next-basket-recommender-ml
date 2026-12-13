"""A thin, read-only review UI. Only the API performs model inference."""

import os
from html import escape

import pandas as pd
import requests
import streamlit as st

st.set_page_config(
    page_title="Basket Lab · Retail II",
    page_icon="🛒",
    layout="wide",
    initial_sidebar_state="collapsed",
)
API = os.environ.get("BASKET_API", "http://127.0.0.1:8765")
NAMES = {
    "popular": "Store popularity",
    "frequency": "Personal frequency",
    "decay": "Weighted frequency",
    "last_basket": "Last basket",
    "forest_shallow": "Random forest · shallow",
    "forest_deep": "Random forest · deep",
    "boost_small": "Boosting · small",
    "boost_large": "Boosting · large",
    "logit": "Logistic regression",
    "logit_regularized": "Logistic regression · stronger penalty",
    "popular_fallback": "Popularity fallback",
}


def request_api(path, key, body=None):
    if API not in {"http://127.0.0.1:8765", "http://api:8765"}:
        st.error("Unsupported API address. Check the local service configuration.")
        st.stop()
    with requests.Session() as session:
        session.trust_env = False
        return session.request(
            "POST" if body is not None else "GET",
            API + path,
            headers={"Authorization": f"Bearer {key}"},
            json=body,
            timeout=(3, 20),
            allow_redirects=False,
        )


def login():
    if "access" in st.session_state:
        if st.button("Lock dashboard"):
            st.session_state.clear()
            st.rerun()
        return
    st.title("Private purchase replay")
    st.write(
        "Enter the session key shown in your Basket Lab launch window. The key stays on this computer."
    )
    with st.form("login", clear_on_submit=True):
        key = st.text_input("Session key", type="password", max_chars=256, autocomplete="off")
        submitted = st.form_submit_button("Open dashboard", type="primary")
    if submitted:
        key = key.strip()
        if not key.isascii() or not key.isprintable():
            st.error("Check the session key.")
            st.stop()
        try:
            response = request_api("/monitor", key)
        except requests.RequestException:
            st.error("The prediction service is unavailable. Check the launch window.")
            st.stop()
        if response.status_code == 200:
            st.session_state.access = key
            st.rerun()
        elif response.status_code == 401:
            st.error("Check the session key in the launch window.")
        else:
            st.error("Service unavailable. Check the launch window.")
    st.stop()


def fetch(path, body=None):
    try:
        response = request_api(path, st.session_state.access, body)
        if response.status_code == 401:
            st.session_state.clear()
            st.rerun()
        if response.status_code == 200:
            return response.json()
    except requests.RequestException:
        pass
    st.error("This view is unavailable. Check the service or relaunch Basket Lab.")
    st.stop()


st.markdown(
    """
<style>
.stApp {background:#f6f8fa;color:#152f45;}
[data-testid="stHeader"] {background:transparent;}
.block-container {max-width:1190px;padding:2.1rem 2.2rem 3rem;}
h1,h2,h3 {color:#152f45;letter-spacing:-0.025em;}
[data-testid="stMetric"] {background:white;border:1px solid #dfe7ed;padding:14px 18px;border-radius:12px;}
[data-testid="stMetricValue"] {color:#133751;font-weight:650;font-size:1.64rem;}
.brand {display:flex;align-items:center;justify-content:space-between;border-bottom:1px solid #d7e2e9;
padding-bottom:15px;margin-bottom:6px;color:#50677b;font-size:.85rem}
.brand b {font-size:1.06rem;color:#164663;}
.mark {background:#116d68;color:white;border-radius:8px;padding:6px 10px;margin-right:9px;font-weight:700}
.panel {background:#fff;border:1px solid #dce6ed;border-radius:14px;overflow:hidden;margin:5px 0 16px}
.rec {display:grid;grid-template-columns:34px 1.4fr 1.25fr 100px;gap:14px;align-items:center;
padding:15px 20px;border-bottom:1px solid #e8eef3;font-size:14px;line-height:1.35}
.rec:last-child {border:0}.rec small {display:block;font-size:12px;color:#60758a;margin-top:4px;}
.rec .num {color:#688198;font-variant-numeric:tabular-nums;font-weight:600}
.rec .score {text-align:right;color:#0b6e65;font-weight:700;font-variant-numeric:tabular-nums}
.track {height:5px;background:#e9f1f2;border-radius:4px;margin-top:5px;overflow:hidden;}
.track i {display:block;height:100%;background:#158578;}
.rec.heading {padding:10px 20px;background:#eff4f7;color:#456078;font-size:12px;font-weight:600}
@media(max-width:740px){.rec{grid-template-columns:20px 1fr 65px;padding:12px 9px;gap:8px;}
.detail{display:none}.brand span:last-child{display:none}.block-container{padding:3rem 1rem}}
</style>
<div class="brand"><span><span class="mark">B</span><b>Basket Lab</b> &nbsp; / &nbsp; Online Retail II</span>
<span>Historical replay &nbsp; · &nbsp; 1 October 2011</span></div>
""",
    unsafe_allow_html=True,
)
login()
view = st.radio(
    "View",
    ["Recommendations", "Model comparison", "Service status", "Data & method"],
    horizontal=True,
    label_visibility="collapsed",
)
if view == "Recommendations":
    st.title("Next-basket recommendations")
    st.caption(
        "Five products ranked from purchase history through 30 September 2011. Reveal the next order to check the picks."
    )
    users = fetch("/customers")["customers"]
    control, method, summary = st.columns([1, 1.2, 1.8])
    with control:
        aliases = {f"Shopper {i:04}": u for i, u in enumerate(users, 1)}
        shopper = st.selectbox("Customer", list(aliases), key="customer")
        user = aliases[shopper]
    with method:
        policy = st.selectbox(
            "Ranking method",
            ["learned", "baseline"],
            format_func=lambda v: {"learned": "Best learned model", "baseline": "Best simple rule"}[
                v
            ],
        )
    rec = fetch("/recommendations", {"customer_id": user, "policy": policy})
    hist = fetch(f"/customers/{user}/history")
    with summary:
        st.markdown("**Active method**")
        st.write(NAMES[rec["method"]])
    a, b, c = st.columns(3)
    a.metric("Prior purchase events", len(hist))
    b.metric("Distinct products bought", len({i["code"] for row in hist for i in row["items"]}))
    c.metric("Last purchase", pd.Timestamp(hist[0]["time"]).strftime("%d %b %Y"))
    reveal = st.toggle("Reveal the first October–November purchase", key=f"outcome_{user}")
    outcome = fetch(f"/evaluation/{user}?policy={policy}") if reveal else None
    actual = set(outcome["items"]) if outcome else set()
    content = '<div class="panel"><div class="rec heading"><span>#</span><span>Product</span><span class="detail">Customer history</span><span style="text-align:right">Score</span></div>'
    for j, p in enumerate(rec["items"], 1):
        s = p["score"]
        badge = " · Matched" if p["code"] in actual else ""
        evidence = (
            "1 earlier order"
            if p["appearances"] == 1
            else (f"{p['appearances']} earlier orders" if p["appearances"] else "New to customer")
        )
        last = (
            f"Last seen {p['last_seen']}" if p["last_seen"] else "Selected from the store catalogue"
        )
        score = (
            "Rule"
            if s is None
            else f'{s:.3f}<div class="track"><i style="width:{100 * s:.2f}%"></i></div>'
        )
        content += f'<div class="rec"><span class="num">{j}</span><span><b>{escape(p["name"])}</b><small>{escape(p["code"])}{badge}</small></span><span class="detail">{evidence}<small>{last}</small></span><span class="score">{score}</span></div>'
    st.markdown(content + "</div>", unsafe_allow_html=True)
    if outcome:
        if outcome["returned"]:
            m = outcome["metrics"]
            st.success(
                f"{outcome['time'][:10]} · {len(actual)} distinct products · {round(5 * m['precision'])} of 5 matched · Recall {m['recall']:.1%}"
            )
            with st.expander("All products in the next basket"):
                st.write(", ".join(sorted(actual)))
        else:
            st.info(
                "No purchase observed during this window. This customer is excluded from conditional ranking scores."
            )
    if policy == "learned":
        st.caption(
            "Scores rank candidate products assuming a return. They do not estimate whether this customer will return."
        )
        with st.expander("How much did item history affect each score?"):
            st.write(
                "We reset the seven product-specific purchase-history inputs to their unseen-item values and rescore each pick. This sensitivity check holds the shortlist and other inputs fixed."
            )
            for p in rec["items"]:
                st.write(f"{p['name']} · {p['history_effect']:+.3f} score difference")
    with st.expander("Explore previous baskets"):
        for row in hist:
            st.markdown(f"**{row['time'][:16]}** · {len(row['items'])} products")
            st.text("  ·  ".join(i["name"] for i in row["items"]))
elif view == "Model comparison":
    st.title("Model comparison")
    report = fetch("/models/metrics")
    test = report["test"]
    cov = test["coverage"]
    st.caption(
        "October–November 2011 holdout · Each returning customer contributes one complete target basket."
    )
    a, b, c = st.columns(3)
    a.metric("Eligible customers", f"{cov['eligible']:,}")
    b.metric("Returning customers", f"{cov['returners']:,}")
    c.metric("Mean candidate coverage", f"{cov['candidate_recall']:.1%}")
    ranking = pd.DataFrame(test["ranking"]).T.sort_values("precision", ascending=False)
    ranking.index = ranking.index.map(NAMES)
    cols = {
        "precision": "Precision@5",
        "recall": "Recall@5",
        "ndcg": "NDCG@5",
        "hit_rate": "Hit rate",
        "catalogue_coverage": "Catalogue",
    }
    st.subheader("Five-slot performance")
    st.dataframe(
        ranking[list(cols)].rename(columns=cols).map(lambda v: f"{v:.2%}"), width="stretch"
    )
    delta = test["difference"]
    st.write(
        f"Best learned model versus best rule · {100 * delta['difference']:+.2f} percentage points in precision, with a 95% customer bootstrap interval from {100 * delta['lower']:+.2f} to {100 * delta['upper']:+.2f}."
    )
    st.subheader("Validation across time")
    folds = pd.DataFrame(report["validation"]).pivot(
        index="cutoff", columns="model", values="precision"
    )
    st.line_chart(
        folds[list(dict.fromkeys([test["learned"], test["baseline"], "popular"]))].rename(
            columns=NAMES
        ),
        height=250,
    )
    st.caption(
        "The four validation periods determined which strategies advanced to final evaluation."
    )
elif view == "Service status":
    st.title("Service status")
    status = fetch("/monitor")
    health = fetch("/health")
    st.caption(
        f"Local API · {health['model']} · selection {health['version']} · {status['uptime_seconds']:,} seconds online"
    )
    counters = status["requests"]
    a, b, c = st.columns(3)
    a.metric("Successful rankings", f"{counters.get('predictions', 0):,}")
    b.metric("Server errors", f"{counters.get('5xx', 0):,}")
    p95 = status["prediction_p95_ms"]
    c.metric("95th percentile", f"{p95:.1f} ms" if p95 is not None else "No requests")
    st.write(
        f"Latency covers the latest {status['window_size']} successful ranking requests, up to {status['capacity']}. It excludes browser rendering and network time."
    )
    st.write(
        f"Rejected credentials · {counters.get('unauthorized', 0):,}. Counters reset when the API restarts."
    )
    st.button("Refresh status")
else:
    st.title("Data & method")
    st.markdown("""**What is being predicted?** The first paid product basket in October or November 2011. Each shopper had at least two distinct purchase times before October. Orders sharing a customer and timestamp are combined.

**How does it work?** Each shopper has up to 100 candidates drawn from personal history, co-purchases and historical bestsellers. Every product is scored against the same historical cutoff. A separate endpoint reveals the outcome after scoring.

**How is it measured?** Precision divides correct suggestions by five. Recall divides them by all distinct items in the next purchase, including items missed by retrieval. An absent return has no observed basket. Availability and commercial impact need separate evidence.

**Source** · Daqing Chen, [Online Retail II](https://doi.org/10.24432/C5CG6D), UCI Machine Learning Repository, CC BY 4.0.""")
