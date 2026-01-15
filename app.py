import io
import re
from typing import List, Optional, Tuple

import pandas as pd
import streamlit as st
from nameparser import HumanName

st.set_page_config(page_title="Mailer Cleaner", layout="wide")
st.title("Mailer Cleaner: Normalize + De-dupe + Alphabetize (US)")

# ---------------------------
# Helpers: cleaning
# ---------------------------
def clean_ws(x) -> str:
    if x is None or (isinstance(x, float) and pd.isna(x)):
        return ""
    s = str(x).replace("\u00A0", " ")
    s = re.sub(r"\s+", " ", s).strip()
    return s

def normalize_zip5(z: str) -> str:
    z = clean_ws(z)
    m = re.search(r"(\d{5})", z)
    return m.group(1) if m else z

def normalize_state(s: str) -> str:
    return clean_ws(s).upper()

def title_case_city(s: str) -> str:
    s = clean_ws(s)
    return s.title()

def title_case_addr(s: str) -> str:
    s = clean_ws(s)
    return s.title()

# ---------------------------
# Helpers: name parsing
# ---------------------------
def parse_name(full: str) -> Tuple[str, str]:
    """
    Handles:
      - 'First Last'
      - 'Last, First'
      - middle names, suffixes (best-effort)
    """
    full = clean_ws(full)
    if not full:
        return "", ""
    if "," in full:
        parts = [p.strip() for p in full.split(",", 1)]
        if len(parts) == 2 and parts[0] and parts[1]:
            full = f"{parts[1]} {parts[0]}"
    hn = HumanName(full)
    first = clean_ws(hn.first)
    last = clean_ws(hn.last)
    if not first and not last:
        toks = full.split()
        if len(toks) == 1:
            return toks[0], ""
        return toks[0], toks[-1]
    return first, last

# ---------------------------
# US address canonicalization for dedupe
# Key requirements:
# - all US addresses
# - one per unit: keep APT/SUITE identifiers in the key
# - treat Dr/Drive, Ave/Avenue, St/Street as same for dedupe
# - ALSO: if suffix missing (1234 MAIN), treat as same as 1234 MAIN ST
#         but keep the more complete record (with suffix) when deduping
# ---------------------------

# Canonical street suffixes: normalize to USPS-style abbreviations for key stability
# Canonical street suffixes: normalize to USPS-style abbreviations for key stability
# This map includes many "spreadsheet common" variants (e.g., CR for CIRCLE, PLC for PLACE, etc.)
SUFFIX_EQUIV = {
    # Street
    "ST": "ST", "ST.": "ST", "STR": "ST", "STRT": "ST", "STREET": "ST",

    # Avenue
    "AVE": "AVE", "AVE.": "AVE", "AV": "AVE", "AV.": "AVE", "AVEN": "AVE", "AVENU": "AVE",
    "AVENUE": "AVE",

    # Road
    "RD": "RD", "RD.": "RD", "ROAD": "RD",

    # Drive
    "DR": "DR", "DR.": "DR", "DRV": "DR", "DRIVE": "DR",

    # Boulevard
    "BLVD": "BLVD", "BLVD.": "BLVD", "BOUL": "BLVD", "BOULEVARD": "BLVD",

    # Lane
    "LN": "LN", "LN.": "LN", "LANE": "LN",

    # Court
    "CT": "CT", "CT.": "CT", "CRT": "CT", "COURT": "CT",

    # Place
    "PL": "PL", "PL.": "PL", "PLC": "PL", "PLACE": "PL",

    # Parkway
    "PKWY": "PKWY", "PKWY.": "PKWY", "PKY": "PKWY", "PKY.": "PKWY", "PARKWAY": "PKWY",

    # Highway
    "HWY": "HWY", "HWY.": "HWY", "HIGHWAY": "HWY",

    # Circle (your case: CR)
    "CIR": "CIR", "CIR.": "CIR", "CIRC": "CIR", "CIRCL": "CIR", "CIRCLE": "CIR",
    "CR": "CIR", "CR.": "CIR",

    # Terrace
    "TER": "TER", "TER.": "TER", "TERR": "TER", "TERRACE": "TER",

    # Trail
    "TRL": "TRL", "TRL.": "TRL", "TR": "TRL", "TR.": "TRL", "TRAIL": "TRL",

    # Way
    "WAY": "WAY",

    # Square
    "SQ": "SQ", "SQ.": "SQ", "SQR": "SQ", "SQUARE": "SQ",

    # Expressway
    "EXPY": "EXPY", "EXPY.": "EXPY", "EXPWY": "EXPY", "EXPRESSWAY": "EXPY",

    # Common additional suffixes people use
    "ALY": "ALY", "ALLEY": "ALY",
    "BND": "BND", "BEND": "BND",
    "BR": "BR", "BRANCH": "BR",
    "CRES": "CRES", "CRES.": "CRES", "CRESCENT": "CRES",
    "CV": "CV", "COVE": "CV",
    "EST": "EST", "ESTATE": "EST", "ESTATES": "EST",
    "EXT": "EXT", "EXTENSION": "EXT",
    "FRK": "FRK", "FORK": "FRK",
    "FWY": "FWY", "FREEWAY": "FWY",
    "GTWY": "GTWY", "GATEWAY": "GTWY",
    "GLN": "GLN", "GLEN": "GLN",
    "GRV": "GRV", "GROVE": "GRV",
    "HILL": "HL", "HLS": "HLS", "HOLLOW": "HOLW",
    "HTS": "HTS", "HEIGHTS": "HTS",
    "JCT": "JCT", "JUNCTION": "JCT",
    "LNDG": "LNDG", "LANDING": "LNDG",
    "LOOP": "LOOP",
    "MDW": "MDW", "MEADOW": "MDW", "MEADOWS": "MDW",
    "MNR": "MNR", "MANOR": "MNR",
    "MT": "MT", "MOUNT": "MT",
    "PASS": "PASS",
    "PATH": "PATH",
    "PIKE": "PIKE",
    "PT": "PT", "POINT": "PT",
    "RAMP": "RAMP",
    "RDG": "RDG", "RIDGE": "RDG",
    "RUN": "RUN",
    "SPUR": "SPUR",
    "STA": "STA", "STATION": "STA",
    "TRCE": "TRCE", "TRACE": "TRCE",
    "VLY": "VLY", "VALLEY": "VLY",
    "VW": "VW", "VIEW": "VW",
    "WALK": "WALK",
}

DIR_EQUIV = {
    "N": "N", "NORTH": "N",
    "S": "S", "SOUTH": "S",
    "E": "E", "EAST": "E",
    "W": "W", "WEST": "W",
    "NE": "NE", "NORTHEAST": "NE",
    "NW": "NW", "NORTHWEST": "NW",
    "SE": "SE", "SOUTHEAST": "SE",
    "SW": "SW", "SOUTHWEST": "SW",
}

SUFFIX_TOKENS = set(SUFFIX_EQUIV.values())

def canonicalize_us_address_for_key(addr1: str) -> str:
    """
    Canonical representation used for dedupe:
    - Uppercase
    - Normalize PO Box variants
    - Remove punctuation (except #)
    - Normalize directionals
    - Normalize suffixes (Street/St -> ST, Avenue -> AVE, etc.)
    - Normalize unit formats while KEEPING them (one per unit)
      '#4' -> 'APT 4', 'Unit 4' -> 'APT 4', 'Ste 210' -> 'SUITE 210'
    """
    if addr1 is None:
        return ""
    s = clean_ws(addr1).upper()

    # PO Box normalization
    s = re.sub(r"\bP\.?\s*O\.?\s*BOX\b", "PO BOX", s)
    s = re.sub(r"\bPOST\s+OFFICE\s+BOX\b", "PO BOX", s)

    # Remove punctuation except '#'
    s = re.sub(r"[.,;:()]", " ", s)
    s = re.sub(r"\s+", " ", s).strip()

    # Tokenize and normalize "#4" -> "#", "4"
    raw_tokens: List[str] = []
    for tok in s.split(" "):
        if tok.startswith("#") and tok != "#":
            raw_tokens.extend(["#", tok[1:]])
        else:
            raw_tokens.append(tok)

    tokens: List[str] = []
    i = 0
    while i < len(raw_tokens):
        t = raw_tokens[i]

        # Unit normalization while KEEPING unit
        if t == "#" and i + 1 < len(raw_tokens):
            tokens.extend(["APT", raw_tokens[i + 1]])
            i += 2
            continue

        if t in {"UNIT", "APARTMENT"}:
            tokens.append("APT")
            i += 1
            continue

        if t == "STE":
            tokens.append("SUITE")
            i += 1
            continue

        # Directional normalization
        if t in DIR_EQUIV:
            tokens.append(DIR_EQUIV[t])
            i += 1
            continue

        # Suffix normalization
        if t in SUFFIX_EQUIV:
            tokens.append(SUFFIX_EQUIV[t])
            i += 1
            continue

        tokens.append(t)
        i += 1

    return " ".join(tokens).strip()

def strip_trailing_suffix_for_loose_match(canon_addr: str) -> str:
    """
    Loose match key:
    - If address ends with a street suffix token (ST/AVE/RD/...), remove it.
    This makes '1234 MAIN' match '1234 MAIN ST' and '1234 MAIN STREET' (-> ST).
    IMPORTANT: Keeps unit info (APT/SUITE) because we want one per unit.
    """
    toks = canon_addr.split()
    if not toks:
        return canon_addr

    # If unit is present, it will appear as "... APT 4" or "... SUITE 210"
    # suffix won't be the last token; leave as-is.
    if "APT" in toks or "SUITE" in toks:
        return canon_addr

    if toks[-1] in SUFFIX_TOKENS:
        toks = toks[:-1]
    return " ".join(toks).strip()

def suffix_present_score(canon_addr: str) -> int:
    """Prefer keeping addresses that contain a suffix token (ST/AVE/RD/...)."""
    toks = canon_addr.split()
    return 1 if any(t in SUFFIX_TOKENS for t in toks) else 0

def make_unit_key_us(addr1, city, state, zip_code) -> Tuple[str, str]:
    canon = canonicalize_us_address_for_key(addr1)
    loose = strip_trailing_suffix_for_loose_match(canon)
    c = clean_ws(city).upper()
    s = normalize_state(state).upper()
    z = normalize_zip5(zip_code)
    return f"{loose}|{c}|{s}|{z}", canon
# ---------------------------
# Near-duplicate / data-issue detection (automatic report)
# Flags cases that look like duplicates but don't match the strict dedupe key due to:
# - suffix mismatch (CIR vs PL)
# - likely city typo (NEWPORT vs NEPORT)
# - conflicting ZIP codes
# ---------------------------
import difflib

UNIT_TOKENS = {"APT", "SUITE"}
# We treat these as "not part of the base street name"
BASE_REMOVE_TOKENS = SUFFIX_TOKENS | UNIT_TOKENS

def extract_house_number(canon_addr: str) -> str:
    toks = canon_addr.split()
    if not toks:
        return ""
    return toks[0] if re.fullmatch(r"\d+[A-Z]?", toks[0]) else ""

def street_base(canon_addr: str) -> str:
    """
    Returns the address without:
    - house number
    - street suffix token (ST/AVE/...)
    - unit tokens and unit numbers (APT 4 / SUITE 210)
    """
    toks = canon_addr.split()
    if not toks:
        return ""

    # Drop house number if present
    if re.fullmatch(r"\d+[A-Z]?", toks[0]):
        toks = toks[1:]

    out = []
    i = 0
    while i < len(toks):
        t = toks[i]
        # Remove suffix tokens anywhere
        if t in SUFFIX_TOKENS:
            i += 1
            continue
        # Remove unit tokens + following unit number (best effort)
        if t in UNIT_TOKENS:
            i += 1
            if i < len(toks) and re.fullmatch(r"[A-Z0-9\-]+", toks[i]):
                i += 1
            continue
        out.append(t)
        i += 1
    return " ".join(out).strip()

def extract_suffix(canon_addr: str) -> str:
    """Return suffix token if present, else empty (ST/AVE/RD/...)."""
    toks = canon_addr.split()
    for t in reversed(toks):
        if t in SUFFIX_TOKENS:
            return t
    return ""

def similarity(a: str, b: str) -> float:
    """0..1 similarity score."""
    return difflib.SequenceMatcher(None, a, b).ratio()

def build_near_duplicate_report(df_work: pd.DataFrame) -> pd.DataFrame:
    """
    Expects df_work to contain:
      - Address Line 1, City, State, ZIP
    Produces a report of "suspicious groups" where:
      - house number + base street match (ignoring suffix/unit)
      - but suffix/city/zip conflicts suggest typos or inconsistencies
    """
    tmp = df_work.copy()

    # Canonicalize for analysis (same canonicalizer as dedupe)
    tmp["_canon_addr2"] = tmp["Address Line 1"].apply(canonicalize_us_address_for_key)
    tmp["_hn"] = tmp["_canon_addr2"].apply(extract_house_number)
    tmp["_base"] = tmp["_canon_addr2"].apply(street_base)
    tmp["_suffix"] = tmp["_canon_addr2"].apply(extract_suffix)

    tmp["_city_u"] = tmp["City"].apply(lambda x: clean_ws(x).upper())
    tmp["_state_u"] = tmp["State"].apply(lambda x: clean_ws(x).upper())
    tmp["_zip5"] = tmp["ZIP"].apply(normalize_zip5)

    # Key that should be stable even with suffix/unit variations
    tmp["_near_key"] = tmp.apply(lambda r: f'{r["_hn"]}|{r["_base"]}|{r["_state_u"]}', axis=1)

    # Only consider rows with a plausible house number + some base street text
    tmp = tmp[(tmp["_hn"] != "") & (tmp["_base"] != "")].copy()

    # Find groups with 2+ entries
    tmp["_near_count"] = tmp.groupby("_near_key")["_near_key"].transform("count")
    cand = tmp[tmp["_near_count"] >= 2].copy()
    if cand.empty:
        return pd.DataFrame()

    # Build group-level flags
    rows = []
    for key, g in cand.groupby("_near_key"):
        suffixes = sorted(set([s for s in g["_suffix"].tolist() if s]))
        cities = sorted(set([c for c in g["_city_u"].tolist() if c]))
        zips = sorted(set([z for z in g["_zip5"].tolist() if z]))
        states = sorted(set([s for s in g["_state_u"].tolist() if s]))

        reasons = []

        # Suffix mismatch (CIR vs PL etc.)
        if len(suffixes) >= 2:
            reasons.append(f"Suffix mismatch: {', '.join(suffixes)}")

        # ZIP conflicts
        if len(zips) >= 2:
            reasons.append(f"ZIP conflict: {', '.join(zips)}")

        # City conflicts / near-typos
        if len(cities) >= 2:
            # If any pair is very similar, call it a likely typo; else call it conflict
            close_pairs = []
            for i in range(len(cities)):
                for j in range(i + 1, len(cities)):
                    sc = similarity(cities[i], cities[j])
                    if sc >= 0.86:  # tuned for typos like NEWPORT vs NEPORT
                        close_pairs.append((cities[i], cities[j]))
            if close_pairs:
                # show up to 2 pairs
                sample = "; ".join([f"{a} vs {b}" for a, b in close_pairs[:2]])
                reasons.append(f"City near-match (possible typo): {sample}")
            else:
                reasons.append(f"City conflict: {', '.join(cities)}")

        # State conflicts are rarer but important
        if len(states) >= 2:
            reasons.append(f"State conflict: {', '.join(states)}")

        # Only include if there is at least one issue worth reviewing
        if reasons:
            # Add each row in the group with the group reasons
            for _, r in g.iterrows():
                rows.append({
                "_row_id": r.get("_row_id", ""),    
		"Review Key (House#|Street Base|State)": key,
                    "Reason(s)": " | ".join(reasons),
                    "Address Line 1": r["Address Line 1"],
                    "City": r["City"],
                    "State": r["State"],
                    "ZIP": r["ZIP"],
                    "First Name": r.get("First Name", ""),
                    "Last Name": r.get("Last Name", ""),
                    "_source_file": r.get("_source_file", ""),
                })

    rep = pd.DataFrame(rows)
    if rep.empty:
        return rep

    # Sort report for readability
    rep = rep.sort_values(
        by=["Review Key (House#|Street Base|State)", "Last Name", "First Name", "Address Line 1"],
        kind="stable"
    ).reset_index(drop=True)
    return rep


# ---------------------------
# File upload: multiple
# ---------------------------
uploaded = st.file_uploader(
    "Upload one or more spreadsheets (Excel .xlsx or CSV)",
    type=["xlsx", "csv"],
    accept_multiple_files=True
)
if not uploaded:
    st.stop()

def read_any(file) -> pd.DataFrame:
    name = file.name.lower()
    if name.endswith(".csv"):
        return pd.read_csv(file)
    return pd.read_excel(file)

dfs = []
for f in uploaded:
    try:
        d = read_any(f)
        d["_source_file"] = f.name
        dfs.append(d)
    except Exception as e:
        st.error(f"Couldn't read {f.name}: {e}")

if not dfs:
    st.stop()

df = pd.concat(dfs, ignore_index=True)
st.caption(f"Loaded {len(uploaded)} file(s): {len(df):,} total rows.")

# ---------------------------
# Column mapping UI
# ---------------------------
st.subheader("1) Map columns")
cols = list(df.columns)

def suggest(keywords: List[str]) -> Optional[str]:
    for c in cols:
        cl = c.lower()
        if any(k in cl for k in keywords):
            return c
    return None

col_full_name = st.selectbox("Full Name column (if some files have full name)", [None] + cols, index=0)
col_first = st.selectbox("First Name column (if present)", [None] + cols, index=0)
col_last  = st.selectbox("Last Name column (if present)", [None] + cols, index=0)

col_addr1 = st.selectbox("Address Line 1", cols, index=cols.index(suggest(["address", "street", "addr", "line 1"]) or cols[0]))
col_addr2 = st.selectbox("Address Line 2 (optional)", [None] + cols, index=0)
col_city  = st.selectbox("City", cols, index=cols.index(suggest(["city"]) or cols[0]))
col_state = st.selectbox("State", cols, index=cols.index(suggest(["state"]) or cols[0]))
col_zip   = st.selectbox("ZIP", cols, index=cols.index(suggest(["zip", "postal"]) or cols[0]))

st.subheader("2) De-dupe + output options")
keep_strategy = st.selectbox(
    "When duplicates exist, keep which record?",
    ["Most complete record (recommended)", "First occurrence"],
    index=0
)
st.caption("De-dupe rule: **one per unit**. Also treats missing street suffix as duplicate of suffixed form (keeps more complete record).")

st.subheader("3) Final sorting")
sort_choice = st.selectbox(
    "Alphabetize final list by:",
    [
        "Last Name, First Name (recommended)",
        "First Name, Last Name",
        "Address (Street, City, ZIP)",
        "No sorting"
    ],
    index=0
)

# Persist "processed" mode so the app doesn't reset when Streamlit reruns (e.g., checkbox clicks)
if "processed" not in st.session_state:
    st.session_state["processed"] = False

col_run, col_reset = st.columns([1, 1])

with col_run:
    if st.button("Clean + De-dupe"):
        st.session_state["processed"] = True

with col_reset:
    if st.button("Reset / Start Over"):
        st.session_state["processed"] = False
        st.session_state.pop("remove_row_ids", None)
        st.session_state.pop("remove_row_ids_pending", None)

# If we haven't processed yet, show preview and stop
if not st.session_state["processed"]:
    st.dataframe(df.head(25))
    st.stop()

# ---------------------------
# Transform to standard columns
# ---------------------------
out = df.copy()
out["_row_id"] = out.index.astype(str)
user_removed = pd.DataFrame()



# Build First/Last
if col_first and col_last:
    out["First Name"] = out[col_first].apply(clean_ws)
    out["Last Name"] = out[col_last].apply(clean_ws)
elif col_full_name:
    parsed = out[col_full_name].apply(parse_name)
    out["First Name"] = parsed.apply(lambda t: t[0])
    out["Last Name"] = parsed.apply(lambda t: t[1])
else:
    guess = suggest(["name"])
    if guess:
        parsed = out[guess].apply(parse_name)
        out["First Name"] = parsed.apply(lambda t: t[0])
        out["Last Name"] = parsed.apply(lambda t: t[1])
    else:
        out["First Name"] = ""
        out["Last Name"] = ""

# Pretty output fields
out["Address Line 1"] = out[col_addr1].apply(title_case_addr)
out["Address Line 2"] = out[col_addr2].apply(title_case_addr) if col_addr2 else ""
out["City"] = out[col_city].apply(title_case_city)
out["State"] = out[col_state].apply(normalize_state)
out["ZIP"] = out[col_zip].apply(normalize_zip5)

# Dedupe keys (loose + canon)
keys = out.apply(lambda r: make_unit_key_us(r["Address Line 1"], r["City"], r["State"], r["ZIP"]), axis=1)
out["_unit_key"] = keys.apply(lambda t: t[0])     # groups MAIN with MAIN ST
out["_canon_addr"] = keys.apply(lambda t: t[1])   # used for scoring

# Completeness score
core_fields = ["First Name", "Last Name", "Address Line 1", "City", "State", "ZIP"]
out["_completeness"] = out[core_fields].apply(
    lambda row: sum(1 for v in row if clean_ws(v) != ""),
    axis=1
)

# Prefer more complete street name
out["_suffix_present"] = out["_canon_addr"].apply(suffix_present_score)
out["_keep_score"] = out["_completeness"] + (out["_suffix_present"] * 0.75)

# Audit snapshot
audit = out.copy()
audit["_dup_count"] = audit.groupby("_unit_key")["_unit_key"].transform("count")
audit["_is_dup"] = audit["_dup_count"] > 1

if keep_strategy == "Most complete record (recommended)":
    out_sorted = out.sort_values(by=["_unit_key", "_keep_score"], ascending=[True, False], kind="stable")
    kept = out_sorted.drop_duplicates(subset=["_unit_key"], keep="first")
else:
    out_sorted = out.sort_values(by=["_unit_key"], kind="stable")
    kept = out_sorted.drop_duplicates(subset=["_unit_key"], keep="first")

# Mark duplicates in the SORTED dataframe so we can audit exactly which rows were dropped
if keep_strategy == "Most complete record (recommended)":
    out_sorted = out.sort_values(by=["_unit_key", "_keep_score"], ascending=[True, False], kind="stable")
else:
    out_sorted = out.sort_values(by=["_unit_key"], kind="stable")

# Keep the first row per key; everything else is removed
kept = out_sorted.drop_duplicates(subset=["_unit_key"], keep="first").copy()
removed = out_sorted[out_sorted.duplicated(subset=["_unit_key"], keep="first")].copy()
# Append user-selected removals to audit
if user_removed is not None and len(user_removed) > 0:
    user_removed = user_removed.copy()
    user_removed["_removal_type"] = "User Selected"
    # Make removed rows comparable
    removed = removed.copy()
    removed["_removal_type"] = "De-duped"

    # Align columns before concatenating
    for c in removed.columns:
        if c not in user_removed.columns:
            user_removed[c] = ""
    for c in user_removed.columns:
        if c not in removed.columns:
            removed[c] = ""

    removed = pd.concat([removed, user_removed[removed.columns]], ignore_index=True)
else:
    removed = removed.copy()
    removed["_removal_type"] = "De-duped"


# Add audit metadata
out_sorted["_dup_count"] = out_sorted.groupby("_unit_key")["_unit_key"].transform("count")
kept["_dup_count"] = kept.groupby("_unit_key")["_unit_key"].transform("count")
removed["_dup_count"] = removed.groupby("_unit_key")["_unit_key"].transform("count")


# Clean helper columns
kept = kept.drop(columns=["_unit_key", "_canon_addr", "_completeness", "_suffix_present", "_keep_score"], errors="ignore")
removed = removed.drop(columns=["_completeness", "_canon_addr", "_suffix_present", "_keep_score"], errors="ignore")

# Column ordering
std_cols = ["First Name", "Last Name", "Address Line 1", "Address Line 2", "City", "State", "ZIP", "_source_file"]
remaining = [c for c in kept.columns if c not in std_cols]
kept = kept[std_cols + remaining]

# ---------------------------
# Final sorting (after dedupe)
# ---------------------------
if sort_choice == "Last Name, First Name (recommended)":
    kept = kept.sort_values(by=["Last Name", "First Name", "Address Line 1"], kind="stable")
elif sort_choice == "First Name, Last Name":
    kept = kept.sort_values(by=["First Name", "Last Name", "Address Line 1"], kind="stable")
elif sort_choice == "Address (Street, City, ZIP)":
    kept = kept.sort_values(by=["Address Line 1", "City", "State", "ZIP"], kind="stable")

kept = kept.reset_index(drop=True)

st.success(f"Done. Rows: {len(df):,} → {len(kept):,} (removed {len(df)-len(kept):,} duplicates).")
# Build flagged list from the full (unfiltered) dataset so it doesn't change while you click checkboxes
near_dupes = build_near_duplicate_report(out)

# Apply user-selected removals (APPLIED set only) before dedupe + output
remove_ids = st.session_state.get("remove_row_ids", set())
user_removed = pd.DataFrame()
if remove_ids:
    user_removed = out[out["_row_id"].astype(str).isin(remove_ids)].copy()
    out = out[~out["_row_id"].astype(str).isin(remove_ids)].copy()



# ---------------------------
# Preview panes
# ---------------------------
tab1, tab2, tab3 = st.tabs(["✅ Cleaned & Alphabetized", "🧾 Removed Duplicates (Audit)", "🧐 Possible Issues / Near Duplicates"])

with tab1:
    st.dataframe(kept.head(200), use_container_width=True)
    st.caption("Showing first 200 rows. Download below for the full cleaned file.")

with tab2:
    if len(removed) == 0:
        st.info("No duplicates were removed (or duplicates were not detected based on the dedupe key).")
    else:
        st.dataframe(removed.head(200), use_container_width=True)
        st.caption("Audit shows first 200 removed rows. Includes dup count for the key group.")

with tab3:
    if near_dupes is None or len(near_dupes) == 0:
        st.info(
            "No near-duplicates or data issues were flagged based on house number + street base + state."
        )
    else:
        st.markdown("### Flagged entries (select specific rows to remove)")
        st.caption(
            "You can check boxes without changing the output. "
            "Click **Apply removals** to save your selections, then click **Clean + De-dupe** again to rebuild outputs."
        )

        # Applied removals = what actually affects output
        if "remove_row_ids" not in st.session_state:
            st.session_state["remove_row_ids"] = set()

        # Pending removals = checkbox UI state (safe to toggle without changing output)
        if "remove_row_ids_pending" not in st.session_state:
            st.session_state["remove_row_ids_pending"] = set(st.session_state["remove_row_ids"])

        edit_df = near_dupes.copy()

        # Use PENDING set to control checkboxes
        edit_df["Remove?"] = edit_df["_row_id"].astype(str).apply(
            lambda x: x in st.session_state["remove_row_ids_pending"]
        )

        # Move Remove? column to the far left
        cols = ["Remove?"] + [c for c in edit_df.columns if c != "Remove?"]
        edit_df = edit_df[cols]

        # Disable all columns except Remove?
        disabled_cols = [c for c in edit_df.columns if c != "Remove?"]

        edited = st.data_editor(
            edit_df,
            use_container_width=True,
            num_rows="fixed",
            disabled=disabled_cols,
            column_config={
                "Remove?": st.column_config.CheckboxColumn("Remove?", default=False),
            },
            key="near_duplicate_editor",
        )

        colA, colB = st.columns([1, 1])
        with colA:
            if st.button("Apply removals (save selections)"):
                selected = set(
                    edited.loc[edited["Remove?"] == True, "_row_id"]
                    .astype(str)
                    .tolist()
                )
                st.session_state["remove_row_ids_pending"] = selected
                st.session_state["remove_row_ids"] = selected
                st.success(
                    f"Saved {len(selected)} selected removals. "
                    "Now click **Clean + De-dupe** again to rebuild outputs."
                )

        with colB:
            if st.button("Reset checkboxes to applied removals"):
                st.session_state["remove_row_ids_pending"] = set(st.session_state["remove_row_ids"])
                st.info("Checkboxes reset to match the currently applied removals.")

# ---------------------------
# Exports: Excel + CSV
# ---------------------------
st.subheader("4) Download")

xlsx_buf = io.BytesIO()
with pd.ExcelWriter(xlsx_buf, engine="openpyxl") as writer:
    kept.to_excel(writer, index=False, sheet_name="Cleaned")
    if len(removed) > 0:
        removed.to_excel(writer, index=False, sheet_name="Removed_Duplicates")
xlsx_buf.seek(0)

st.download_button(
    "Download Excel (.xlsx) with Cleaned + Audit tabs",
    data=xlsx_buf,
    file_name="mailer_cleaned_deduped.xlsx",
    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
)

csv_buf = io.StringIO()
kept.to_csv(csv_buf, index=False)

st.download_button(
    "Download CSV (cleaned only)",
    data=csv_buf.getvalue().encode("utf-8"),
    file_name="mailer_cleaned_deduped.csv",
    mime="text/csv"
)

st.caption(
    "Google Sheets: easiest flow is **Download CSV → Google Sheets → File → Import**. "
    "Direct upload to Google Sheets requires Google OAuth/credentials."
)
