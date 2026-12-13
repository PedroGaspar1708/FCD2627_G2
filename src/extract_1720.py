import functools
import os
import io
import pandas as pd
import requests

CYCLE = "2017"      # starting year of the cycle (folder on the CDC server)
PREFIX = "P_"       # P_ = 2017-March 2020 (pre-pandemic); in this cycle the code goes at the START of the name
BASE = f"https://wwwn.cdc.gov/Nchs/Data/Nhanes/Public/{CYCLE}/DataFiles/"
RAW_PATH = os.path.join("data", "raw")
os.makedirs(RAW_PATH, exist_ok=True)


def fix_zeros(df: pd.DataFrame) -> pd.DataFrame:
    """In the NHANES .xpt files, some zeros are encoded as ~5.397605e-79; convert them to 0."""
    num = df.select_dtypes("number").columns
    df[num] = df[num].mask(df[num].abs() < 1e-50, 0)
    return df


def load(name: str, required: bool = True) -> pd.DataFrame:
    """Downloads and reads an NHANES .xpt file directly into memory (nothing is saved to disk)."""
    file = f"{PREFIX}{name}.xpt"
    try:
        r = requests.get(BASE + file, headers={"User-Agent": "Mozilla/5.0"}, timeout=60)
        r.raise_for_status()
    except requests.RequestException as e:
        if required:
            raise
        print(f"[warning] {file} not available ({e}); skipped.")
        return None
    df = pd.read_sas(io.BytesIO(r.content), format="xport")
    return fix_zeros(df)


def select_columns(df: pd.DataFrame, columns: list) -> pd.DataFrame:
    """Keeps SEQN + the requested columns that exist in the DataFrame."""
    if df is None:
        return None
    missing = [c for c in columns if c not in df.columns]
    if missing:
        print(f"[warning] missing columns: {missing}")
    return df[["SEQN"] + [c for c in columns if c in df.columns]]


def export_as_excel_table(df: pd.DataFrame, file_name: str, sheet_name: str = "Data") -> None:
    """Exports a DataFrame formatted as an interactive Excel Table."""
    full_path = os.path.join(RAW_PATH, file_name)

    with pd.ExcelWriter(full_path, engine="xlsxwriter") as writer:
        df.to_excel(
            writer, sheet_name=sheet_name, startrow=1, header=False, index=False, na_rep="NA"
        )
        worksheet = writer.sheets[sheet_name]
        (max_row, max_col) = df.shape

        column_settings = [{"header": column} for column in df.columns]

        worksheet.add_table(
            0,
            0,
            max_row,
            max_col - 1,
            {
                "columns": column_settings,
                "style": "Table Style Medium 9",
                "name": "NHANESTable_RAW_2017_2020",
            },
        )

        for i, col in enumerate(df.columns):
            max_width = max(df[col].astype(str).map(len).max(), len(str(col))) + 3
            max_width = min(max_width, 50)
            worksheet.set_column(i, i, max_width)

    print(f"File '{full_path}' generated successfully!")


def main(export: bool = True) -> pd.DataFrame:
    print("Starting 100% RAW NHANES data extraction (2017-March 2020)...")

    # --- 1. Column selection per module ---
    NUTRIENTS = ["CAFF", "SUGR", "FIBE", "CARB", "KCAL", "MFAT", "PFAT", "SFAT", "SODI",
                 "POTA", "VC", "ATOC", "PROT", "VB12", "CALC", "VB6"]

    dr1 = select_columns(load("DR1TOT"), [f"DR1T{n}" for n in NUTRIENTS])
    dr2 = select_columns(load("DR2TOT"), [f"DR2T{n}" for n in NUTRIENTS])
    demo = select_columns(load("DEMO"), ["DMDEDUC2", "RIAGENDR", "RIDAGEYR", "INDFMPIR"])

    bmx = select_columns(load("BMX"), ["BMXBMI"])
    hiq = select_columns(load("HIQ"), ["HIQ011"])
    paq = select_columns(load("PAQ"), ["PAD680","PAQ670"])
    bpq = select_columns(load("BPQ"), ["BPQ020","BPQ030"])
    alq = select_columns(load("ALQ"), ["ALQ121"])
    smq = select_columns(load("SMQ"), ["SMQ040", "SMQ020"])
    slq = select_columns(load("SLQ"), ["SLD012", "SLD013"])
    ocq = select_columns(load("OCQ"), ["OCD150","OCQ180"])

    bio = select_columns(load("BIOPRO"), ["LBXSAL", "LBXSCR", "LBXSGL", "LBXSAPSI"])
    crp = select_columns(load("HSCRP"), ["LBXHSCRP"])
    cbc = select_columns(load("CBC"), ["LBXLYPCT", "LBXMCVSI", "LBXRDW", "LBXWBCSI"])
    tchol = select_columns(load("TCHOL"), ["LBDTCSI"])

    dfs = [demo, dr1, dr2, bmx, bpq, hiq, paq, alq, smq, slq, ocq, bio, crp, cbc, tchol]
    valid_dfs = [d for d in dfs if d is not None]

    # --- 2. Full Outer Join ---
    df_raw_merged = functools.reduce(
        lambda left, right: pd.merge(left, right, on="SEQN", how="outer"),
        valid_dfs
    )

    # Identifies the source cycle (useful after combining the two cycles)
    df_raw_merged["CICLO"] = "2017-2020"

    print(f"Total unique records (SEQN) extracted: {len(df_raw_merged)}")
    print(f"Total columns extracted: {len(df_raw_merged.columns)}")

    # --- 3. Export to Excel in the data/raw folder ---
    if export:
        export_as_excel_table(df_raw_merged, "nhanes_raw_merged_2017_2020.xlsx", sheet_name="NHANES_RAW")

    return df_raw_merged


if __name__ == "__main__":
    main()
