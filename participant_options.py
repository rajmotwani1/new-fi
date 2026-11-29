import re
import pandas as pd

PARTICIPANTS = ["FII", "DII", "PRO", "CLIENT"]

def _norm(value):
    return re.sub(r"[^a-z0-9]+", " ", str(value).strip().lower()).strip()

def _find_col(columns, must_have, any_of=None):
    any_of = any_of or []
    for col in columns:
        n = _norm(col)
        if all(term in n for term in must_have) and (not any_of or any(term in n for term in any_of)):
            return col
    return None

def parse_participant_report(raw):
    if raw.empty:
        raise ValueError("CSV is empty.")
    raw = raw.copy()
    raw.columns = [str(c).strip() for c in raw.columns]
    cols = list(raw.columns)

    participant_col = None
    for c in cols:
        n = _norm(c)
        if n in ("client type", "participant", "participant type", "client category"):
            participant_col = c
            break
    if participant_col is None:
        participant_col = next((c for c in cols if "client" in _norm(c) and "type" in _norm(c)), None)
    if participant_col is None:
        raise ValueError("Could not identify the participant/category column (expected Client Type).")

    # NSE participant-wise OI reports commonly label these as Option Index Call Long etc.
    aliases = {
        "Long Call": (["option", "index", "call", "long"],),
        "Short Call": (["option", "index", "call", "short"],),
        "Long Put": (["option", "index", "put", "long"],),
        "Short Put": (["option", "index", "put", "short"],),
    }
    found = {}
    for label, (terms,) in aliases.items():
        found[label] = _find_col(cols, terms)
    missing = [k for k, v in found.items() if v is None]
    if missing:
        # Some downloads include multi-row headers. Fail clearly rather than silently guessing.
        raise ValueError("Missing expected Index Options columns: " + ", ".join(missing) + ". Check that this is the Participant-wise OI report with flattened column headers.")

    data = pd.DataFrame()
    data["Participant"] = raw[participant_col].astype(str).str.upper().str.strip()
    data["Participant"] = data["Participant"].replace({
        "FOREIGN INSTITUTIONAL INVESTORS": "FII",
        "FOREIGN INSTITUTIONAL INVESTOR": "FII",
        "DOMESTIC INSTITUTIONAL INVESTORS": "DII",
        "DOMESTIC INSTITUTIONAL INVESTOR": "DII",
        "PROPRIETARY": "PRO",
        "PROPRIETARY TRADERS": "PRO",
        "CLIENTS": "CLIENT",
    })
    for label, col in found.items():
        data[label] = pd.to_numeric(
            data[col].astype(str).str.replace(",", "", regex=False).str.replace("-", "0", regex=False),
            errors="coerce"
        ).fillna(0)
    data = data[data["Participant"].isin(PARTICIPANTS)]
    if data.empty:
        raise ValueError("No FII, DII, PRO or CLIENT rows found in this report.")
    # Aggregate in case report contains repeated rows per participant.
    data = data.groupby("Participant", as_index=False)[list(found.keys())].sum()
    data["Net Call (Long − Short)"] = data["Long Call"] - data["Short Call"]
    data["Net Put (Long − Short)"] = data["Long Put"] - data["Short Put"]
    return data

def build_position_table(parsed):
    cols = [
        "Participant", "Long Call", "Short Call", "Long Put", "Short Put",
        "Net Call (Long − Short)", "Net Put (Long − Short)"
    ]
    return parsed[cols].sort_values("Participant").reset_index(drop=True)

def classify_bias(row):
    # Simple aggregate exposure heuristic; deliberately not a trading recommendation.
    call_net = float(row["Net Call (Long − Short)"])
    put_net = float(row["Net Put (Long − Short)"])
    if call_net > 0 and put_net < 0:
        return "Bullish tilt", "Net long calls and net short puts in aggregate; check futures, spreads and underlying trend."
    if call_net < 0 and put_net > 0:
        return "Bearish / hedged tilt", "Net short calls and net long puts; may include hedges or multi-leg strategies."
    if call_net > 0 and put_net > 0:
        return "Two-sided / volatility exposure", "Net long both calls and puts can indicate a long-volatility or hedged structure."
    if call_net < 0 and put_net < 0:
        return "Two-sided short option exposure", "Net short both calls and puts can indicate premium-selling structures; risk may be non-directional."
    return "Mixed / near-neutral", "Net exposures are mixed or close to zero. Compare daily changes and futures positions."
