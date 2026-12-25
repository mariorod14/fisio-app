import streamlit as st
from streamlit_gsheets import GSheetsConnection
import pandas as pd
import altair as alt
import datetime
import secrets
import hmac
import uuid
import json
from copy import deepcopy
from urllib.parse import urlparse, parse_qs
import streamlit.components.v1 as components
from html import escape

# Configuración básica
st.set_page_config(page_title="FisioSesión", layout="wide", initial_sidebar_state="expanded")

# =============================================================
# CONEXIÓN Y SEGURIDAD ANTI-BORRADO
# =============================================================
@st.cache_resource
def get_conn():
    return st.connection("gsheets", type=GSheetsConnection)

conn = get_conn()

# Bandera de seguridad: se reinicia al iniciar una nueva carga completa.
# Cualquier fallo de lectura bloquea los guardados de esa carga para evitar
# sobrescribir una hoja con datos incompletos.
if 'gsheets_read_error' not in st.session_state:
    st.session_state.gsheets_read_error = False
st.session_state.gsheets_read_error = False

# VARIABLES GLOBALES
APP_URL = "https://xj2xjmcpyuweucfq3b7axg.streamlit.app"  
CATEGORIAS_EJ = ["CORE", "EEII", "EEII (3FE)", "EEII (H-H)", "EESS", "EESS (empuje)", "EESS (traccion)", "Estiramientos y movilidad", "Propiocepción"]
MACRO_CATEGORIAS = ["CORE", "EEII", "EESS", "Estiramientos y movilidad", "Propiocepción"]
ACCESS_CODE_LENGTH = 10
ACCESS_CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
MAX_LOGIN_ATTEMPTS = 5
LOGIN_LOCKOUT_MINUTES = 10

# =============================================================
# INYECCIÓN DE CSS
# =============================================================
estilo_css = """
<style>
    :root {
        --ink: #17352e; --muted: #64756e; --green: #13765d;
        --dark: #103d33; --mint: #e9f6f0; --line: #dce7e2;
        --bg: #f6f8f6; --danger: #aa3838;
    }
    .stApp { background-color: var(--bg); color: var(--ink); font-family: 'Inter', system-ui, sans-serif; }
    h1, h2, h3, h4, p, span, label { color: var(--ink) !important; }
    button[data-testid="baseButton-primary"], button[data-testid="stBaseButton-primary"], .stButton > button[kind="primary"] { background-color: var(--green) !important; color: white !important; border-color: var(--green) !important; border-radius: 9px !important; }
    div[class*="st-key-v_ses_"] button { padding: 0.35rem 0.9rem !important; font-size: 13px !important; width: auto !important; max-width: 115px !important; white-space: nowrap !important; }
    div[class*="st-key-v_ses_"].stButton { width: auto !important; display: inline-flex !important; }
    /* Botones de subir / bajar / quitar ejercicio (solo al CREAR sesiones y programas de AF: keys up_, dn_, rm_).
       Más pequeños y sin relleno lateral para que quepan enteros aunque la pantalla no sea muy ancha. */
    div[class*="st-key-up_"], div[class*="st-key-dn_"], div[class*="st-key-rm_"],
    div[class*="st-key-up_"] [data-testid="stButton"], div[class*="st-key-dn_"] [data-testid="stButton"], div[class*="st-key-rm_"] [data-testid="stButton"] { width: 100% !important; }
    div[class*="st-key-up_"] button, div[class*="st-key-dn_"] button, div[class*="st-key-rm_"] button {
        padding: 0 !important; width: 100% !important; min-width: 0 !important; min-height: 2rem !important; line-height: 1 !important;
    }
    div[class*="st-key-up_"] button p, div[class*="st-key-dn_"] button p, div[class*="st-key-rm_"] button p { font-size: 11px !important; margin: 0 !important; line-height: 1 !important; }
    /* Acerca entre sí los tres botones (la columna de "bajar" y la de "quitar" se acercan a la anterior). */
    div[data-testid="stColumn"]:has(> div[data-testid="stVerticalBlock"] > div[class*="st-key-dn_"]),
    div[data-testid="stColumn"]:has(> div[data-testid="stVerticalBlock"] > div[class*="st-key-rm_"]),
    div[data-testid="stColumn"]:has(> div[data-testid="stVerticalBlock"] > div > div[class*="st-key-dn_"]),
    div[data-testid="stColumn"]:has(> div[data-testid="stVerticalBlock"] > div > div[class*="st-key-rm_"]) { margin-left: -0.6rem !important; }
    @media (max-width: 640px) {
        div[data-testid="stHorizontalBlock"]:has(div[class*="st-key-v_ses_"]) { flex-wrap: nowrap !important; align-items: center !important; width: 100% !important; }
        div[data-testid="stHorizontalBlock"]:has(div[class*="st-key-v_ses_"]) > div { min-width: 0 !important; }
        div[data-testid="stHorizontalBlock"]:has(div[class*="st-key-v_ses_"]) > div:first-child { flex: 1 1 auto !important; width: auto !important; }
        div[data-testid="stHorizontalBlock"]:has(div[class*="st-key-v_ses_"]) > div:last-child { flex: 0 0 auto !important; width: auto !important; }
    }
    div[class*="st-key-default_note_"] textarea {
        border: 2px solid #13765d !important;
        border-radius: 18px 18px 18px 5px !important;
        background: #fffef7 !important;
        padding: 14px 16px !important;
        box-shadow: 0 4px 12px rgba(16, 61, 51, 0.10) !important;
        min-height: 110px !important;
        position: relative !important;
    }
    div[class*="st-key-default_note_"] textarea:focus {
        border-color: #103d33 !important;
        box-shadow: 0 0 0 2px rgba(19, 118, 93, 0.12), 0 5px 14px rgba(16, 61, 51, 0.12) !important;
    }
    div[class*="st-key-default_note_"] {
        position: relative !important;
    }
    .stTextInput input, .stTextArea textarea, .stMultiSelect div[data-baseweb="select"], .stSelectbox div[data-baseweb="select"] { border: 1px solid var(--line) !important; border-radius: 9px !important; }
    [data-testid="stExpander"] { background: #fff !important; border: 1px solid var(--line) !important; border-radius: 15px !important; }
    [data-testid="stForm"] { border: 1px solid var(--line); border-radius: 12px; padding: 20px; background: white;}
    section[data-testid="stSidebar"] { background-color: white; border-right: 1px solid var(--line); }
    .stRadio p { font-size: 16px !important; font-weight: 500 !important; }
</style>
"""
st.markdown(estilo_css, unsafe_allow_html=True)

# Estado de sesión de usuario
if 'admin_mode' not in st.session_state:
    st.session_state.admin_mode = False
if 'logged_pin' not in st.session_state:
    st.session_state.logged_pin = None
if 'editing_sesion_id' not in st.session_state:
    st.session_state.editing_sesion_id = None
if 'editing_program_id' not in st.session_state:
    st.session_state.editing_program_id = None
if 'failed_login_attempts' not in st.session_state:
    st.session_state.failed_login_attempts = 0
if 'login_locked_until' not in st.session_state:
    st.session_state.login_locked_until = None
if 'confirm_delete_patient_id' not in st.session_state:
    st.session_state.confirm_delete_patient_id = None
if 'confirm_delete_session_id' not in st.session_state:
    st.session_state.confirm_delete_session_id = None
if 'confirm_delete_program_id' not in st.session_state:
    st.session_state.confirm_delete_program_id = None

SHEET_URL = "https://docs.google.com/spreadsheets/d/1aoQuXwdTdY-AdcI6zetr5p2BbgN5gwxhBXbVQLhU0GI/edit"

# =============================================================
# FUNCIONES DE LECTURA Y ESCRITURA
# =============================================================
def clean_str(val):
    if pd.isna(val): return ""
    s = str(val).strip()
    if s.endswith(".0"): s = s[:-2]
    if s.lower() == "nan": return ""
    return s

ORDINALES_ES = ["Primera", "Segunda", "Tercera", "Cuarta", "Quinta", "Sexta", "Séptima", "Octava", "Novena", "Décima"]
def ordinal_revision(n):
    if 1 <= n <= len(ORDINALES_ES):
        return f"{ORDINALES_ES[n-1]} revisión"
    return f"Revisión {n}"

def tiene_video_valido(url):
    u = str(url).strip()
    return u.lower().startswith("http")

# =============================================================
# GUARDADO ATÓMICO
# =============================================================
def _col_letter(n):
    letters = ""
    while n > 0:
        n, rem = divmod(n - 1, 26)
        letters = chr(65 + rem) + letters
    return letters

def _buscar_cliente_gspread():
    """
    Localiza el cliente de gspread que hay dentro de la conexión de Streamlit. Según la versión de la
    librería, ese cliente puede estar envuelto en otro objeto (por ejemplo GSheetsServiceAccountClient),
    así que se busca el objeto que tenga el método open_by_url. Si no aparece, se crea uno nuevo con
    las mismas credenciales que ya usa la app (secrets). Devuelve None si no es posible.
    """
    instancia = getattr(conn, "_instance", None)
    if instancia is not None:
        if hasattr(instancia, "open_by_url"):
            return instancia
        for nombre in ("client", "_client", "gc", "_gc", "gspread_client", "_gspread_client"):
            candidato = getattr(instancia, nombre, None)
            if candidato is not None and hasattr(candidato, "open_by_url"):
                return candidato
        try:
            for candidato in vars(instancia).values():
                if hasattr(candidato, "open_by_url"):
                    return candidato
        except Exception:
            pass
    try:
        import gspread
        info = dict(st.secrets["connections"]["gsheets"])
        info.pop("spreadsheet", None)
        return gspread.service_account_from_dict(info)
    except Exception:
        return None

@st.cache_resource
def get_gspread_client():
    cliente = _buscar_cliente_gspread()
    if cliente is None:
        raise RuntimeError("No se pudo acceder al cliente de Google Sheets.")
    return cliente

def gspread_disponible():
    try:
        get_gspread_client()
        return True
    except Exception:
        return False

@st.cache_resource
def get_ws(worksheet_name):
    sh = get_gspread_client().open_by_url(SHEET_URL)
    return sh.worksheet(worksheet_name)

@st.cache_data(ttl=300)
def get_ws_headers(worksheet_name, default_columns_tuple):
    try:
        ws = get_ws(worksheet_name)
        headers = ws.row_values(1)
        return headers if headers else list(default_columns_tuple)
    except Exception:
        return list(default_columns_tuple)

@st.cache_data(ttl=120, show_spinner=False)
def read_worksheet_cached(worksheet_name):
    """Lee una hoja una sola vez por ventana de caché.

    La conexión de Streamlit también puede aplicar su propio caché; se desactiva
    aquí para que esta sea la única capa que controlamos e invalidamos después
    de cada escritura correcta.
    """
    return conn.read(spreadsheet=SHEET_URL, worksheet=worksheet_name, ttl=0)

def clear_data_cache():
    """Invalida las lecturas locales después de guardar en Google Sheets."""
    read_worksheet_cached.clear()
    get_ws_headers.clear()

# Si una hoja antigua usa otro nombre de columna, se escribe igualmente en la columna correcta.
_ALIAS_CABECERAS = {"indicacion": "text", "indicación": "text"}

def _values_for_headers(row_dict, headers):
    valores = []
    for header in headers:
        if header in row_dict:
            valores.append(str(row_dict.get(header, "")))
        else:
            valores.append(str(row_dict.get(_ALIAS_CABECERAS.get(str(header).strip().lower(), header), "")))
    return valores

def _sync_rows_plan_b(worksheet_name, rows, columns, deleted_ids=None, id_column="id"):
    """Plan B (si no hay acceso directo a gspread): lee la hoja con la conexión y la reescribe
    conservando las filas y columnas que ya existían."""
    df = conn.read(spreadsheet=SHEET_URL, worksheet=worksheet_name, ttl=0)
    df = df.dropna(how="all") if df is not None else pd.DataFrame()
    cols = [str(col) for col in df.columns if not str(col).startswith("Unnamed")]
    if not cols:
        cols = list(columns)
    if id_column not in cols:
        raise ValueError(f"La hoja '{worksheet_name}' no tiene una columna '{id_column}' en la primera fila.")

    por_id, orden = {}, []
    for _, r in df.iterrows():
        fila = {col: clean_str(r.get(col, "")) for col in cols}
        if fila.get(id_column):
            if fila[id_column] not in por_id:
                orden.append(fila[id_column])
            por_id[fila[id_column]] = fila

    for row in rows:
        row_id = str(row.get(id_column, ""))
        if not row_id:
            raise ValueError(f"Falta el campo obligatorio '{id_column}' en {worksheet_name}.")
        fila = dict(por_id.get(row_id, {col: "" for col in cols}))
        for col, valor in zip(cols, _values_for_headers(row, cols)):
            if col in row or _ALIAS_CABECERAS.get(col.strip().lower(), col) in row:
                fila[col] = valor
        if row_id not in por_id:
            orden.append(row_id)
        por_id[row_id] = fila

    for borrado in {str(v) for v in (deleted_ids or set())}:
        por_id.pop(borrado, None)

    final = [por_id[i] for i in orden if i in por_id]
    conn.update(spreadsheet=SHEET_URL, worksheet=worksheet_name, data=pd.DataFrame(final, columns=cols))
    clear_data_cache()
    return True

def sync_rows_by_id(worksheet_name, rows, columns, deleted_ids=None, id_column="id"):
    """Sincroniza únicamente filas modificadas, nuevas o borradas explícitamente.

    No borra filas que no estén en la vista actual salvo que su ID se haya
    indicado de forma expresa en ``deleted_ids``. Así se reducen tanto las
    escrituras como el riesgo de perder cambios hechos desde otro navegador.
    """
    if st.session_state.gsheets_read_error:
        st.error("❌ Guardado bloqueado por seguridad: no se pudieron cargar todos los datos de Google Sheets.")
        return False
    try:
        if not gspread_disponible():
            return _sync_rows_plan_b(worksheet_name, rows, columns, deleted_ids, id_column)

        ws = get_ws(worksheet_name)
        values = ws.get_all_values()

        # Cabeceras reales de la hoja (leídas ahora mismo, sin caché). Se quitan solo las
        # vacías del final, para no desplazar columnas.
        headers = list(values[0]) if values else []
        while headers and not str(headers[-1]).strip():
            headers.pop()

        if not headers:
            # Hoja completamente vacía: hay que escribir primero la fila de cabeceras.
            # Si no, la primera fila de datos se leería como cabecera y la lista saldría siempre vacía.
            headers = list(columns)
            ws.batch_update([{"range": f"A1:{_col_letter(len(headers))}1", "values": [headers]}], value_input_option="USER_ENTERED")
            values = [headers]

        if id_column not in headers:
            raise ValueError(f"La hoja '{worksheet_name}' no tiene una columna '{id_column}' en la primera fila.")

        current_rows = values[1:]
        current_by_id = {}
        for row_number, values_row in enumerate(current_rows, start=2):
            normalized = list(values_row) + [""] * max(0, len(headers) - len(values_row))
            current_by_id[str(normalized[headers.index(id_column)])] = (row_number, normalized[:len(headers)])

        updates = []
        appends = []
        for row in rows:
            row_id = str(row.get(id_column, ""))
            if not row_id:
                raise ValueError(f"Falta el campo obligatorio '{id_column}' en {worksheet_name}.")
            new_values = _values_for_headers(row, headers)
            previous = current_by_id.get(row_id)
            if previous is None:
                appends.append(new_values)
            elif previous[1] != new_values:
                row_number = previous[0]
                updates.append({"range": f"A{row_number}:{_col_letter(len(headers))}{row_number}", "values": [new_values]})

        if updates:
            ws.batch_update(updates, value_input_option="USER_ENTERED")
        if appends:
            ws.append_rows(appends, value_input_option="USER_ENTERED")

        ids_to_delete = {str(value) for value in (deleted_ids or set())}
        rows_to_delete = [current_by_id[row_id][0] for row_id in ids_to_delete if row_id in current_by_id]
        for row_number in sorted(rows_to_delete, reverse=True):
            ws.delete_rows(row_number)
        clear_data_cache()
        return True
    except Exception as error:
        # Un fallo al ESCRIBIR no impide seguir trabajando (no se marca como error de lectura).
        mensaje = f"❌ No se han podido guardar los cambios en '{worksheet_name}'. Comprueba la conexión e inténtalo de nuevo."
        if st.session_state.get("admin_mode"):
            mensaje += f" (Detalle técnico: {type(error).__name__}: {error})"
        st.error(mensaje)
        return False

def atomic_append_row_by_dict(worksheet_name, row_dict, default_columns):
    try:
        headers = get_ws_headers(worksheet_name, tuple(default_columns))
        values = [str(row_dict.get(h, "")) for h in headers]
        ws = get_ws(worksheet_name)
        ws.append_row(values, value_input_option="USER_ENTERED")
        return True
    except Exception:
        return False

def atomic_upsert_row_by_dict(worksheet_name, key_column, key_value, row_dict, default_columns):
    try:
        headers = get_ws_headers(worksheet_name, tuple(default_columns))
        values = [str(row_dict.get(h, "")) for h in headers]
        ws = get_ws(worksheet_name)
        fila_encontrada = None
        try:
            df_actual = conn.read(spreadsheet=SHEET_URL, worksheet=worksheet_name, ttl=2)
            if not df_actual.empty and key_column in df_actual.columns:
                coincidencias = df_actual.index[df_actual[key_column].astype(str) == str(key_value)].tolist()
                if coincidencias:
                    fila_encontrada = coincidencias[0] + 2 
        except Exception:
            fila_encontrada = None

        if fila_encontrada:
            rango = f"A{fila_encontrada}:{_col_letter(len(headers))}{fila_encontrada}"
            ws.batch_update([{"range": rango, "values": [values]}], value_input_option="USER_ENTERED")
        else:
            ws.append_row(values, value_input_option="USER_ENTERED")
        return True
    except Exception:
        return False

def normalize_access_code(value):
    return "".join(ch for ch in str(value).upper() if ch.isalnum())

def extract_pin_from_input(raw_value):
    raw = str(raw_value).strip()
    if "pin=" in raw.lower():
        idx_pin = raw.lower().rfind("pin=")
        raw = raw[idx_pin + 4:]
    return raw

def access_code_matches(attempt, stored_code):
    normalized_attempt = normalize_access_code(attempt)
    normalized_stored_code = normalize_access_code(stored_code)
    return bool(normalized_attempt and normalized_stored_code) and hmac.compare_digest(normalized_attempt, normalized_stored_code)

def get_admin_access_code():
    try:
        return normalize_access_code(st.secrets["FISIO_ADMIN_PIN"])
    except Exception:
        return ""

def get_existing_access_codes():
    used_codes = set()
    for plan in plans:
        code = normalize_access_code(plan.get("pin", ""))
        if code:
            used_codes.add(code)
    for program in programs_af:
        code = normalize_access_code(program.get("pin", ""))
        if code:
            used_codes.add(code)
    return used_codes

def generate_unique_access_code():
    used_codes = get_existing_access_codes()
    for _ in range(100):
        code = "".join(secrets.choice(ACCESS_CODE_ALPHABET) for _ in range(ACCESS_CODE_LENGTH))
        if code not in used_codes:
            return code
    raise RuntimeError("No se pudo generar un código de acceso único. Inténtalo de nuevo.")

def login_is_temporarily_locked():
    locked_until = st.session_state.login_locked_until
    if not locked_until:
        return False
    if datetime.datetime.now() >= locked_until:
        st.session_state.failed_login_attempts = 0
        st.session_state.login_locked_until = None
        return False
    return True

def register_failed_login():
    st.session_state.failed_login_attempts += 1
    if st.session_state.failed_login_attempts >= MAX_LOGIN_ATTEMPTS:
        st.session_state.login_locked_until = datetime.datetime.now() + datetime.timedelta(minutes=LOGIN_LOCKOUT_MINUTES)

def reset_login_attempts():
    st.session_state.failed_login_attempts = 0
    st.session_state.login_locked_until = None

def get_patients():
    try:
        df = read_worksheet_cached("pacientes")
        if df.empty: return []
        df = df.dropna(how="all")
        records = []
        for _, r in df.iterrows():
            revisions_raw = r.get("revisions", "[]")
            revisions = []
            if isinstance(revisions_raw, str) and revisions_raw.strip().startswith("["):
                try:
                    revisions = json.loads(revisions_raw)
                except Exception:
                    revisions = []

            if not revisions:
                old_ana = clean_str(r.get("anamnesis", ""))
                old_ins = clean_str(r.get("inspeccion", ""))
                old_mov = clean_str(r.get("movilidad", ""))
                old_fue = clean_str(r.get("fuerza", ""))
                if old_ana or old_ins or old_mov or old_fue:
                    revisions = [{
                        "date": "",
                        "anamnesis": old_ana, "inspeccion": old_ins,
                        "movilidad": old_mov, "fuerza": old_fue
                    }]

            records.append({
                "id": clean_str(r.get("id", "")), 
                "name": clean_str(r.get("name", "")), 
                "phone": clean_str(r.get("phone", "")),
                "lesion": clean_str(r.get("lesion", "")),
                "review_date": clean_str(r.get("review_date", "")),
                "revisions": revisions
            })
        return records
    except Exception:
        st.session_state.gsheets_read_error = True
        return []

def save_patients(patients_list, deleted_ids=None):
    formatted = []
    for p in patients_list:
        formatted.append({
            "id": p["id"], "name": p["name"], "phone": p.get("phone", ""),
            "lesion": p.get("lesion", ""),
            "review_date": p.get("review_date", ""),
            "revisions": json.dumps(p.get("revisions", []))
        })
    patient_columns = ["id", "name", "phone", "lesion", "review_date", "revisions"]
    return sync_rows_by_id("pacientes", formatted, patient_columns, deleted_ids)

def get_exercises():
    try:
        df = read_worksheet_cached("ejercicios")
        if df.empty: return []
        df = df.dropna(how="all")
        records = []
        for _, r in df.iterrows():
            records.append({
                "id": clean_str(r.get("id", "")), 
                "name": clean_str(r.get("name", "")), 
                "patientName": clean_str(r.get("patientName", "")),
                "videoUrl": clean_str(r.get("videoUrl", "")), 
                "category": clean_str(r.get("category", "")),
                "defaultNote": clean_str(r.get("defaultNote", ""))
            })
        return records
    except Exception:
        st.session_state.gsheets_read_error = True
        return []

def save_exercises(exercises_list, deleted_ids=None):
    exercise_columns = ["id", "name", "patientName", "videoUrl", "category", "defaultNote"]
    return sync_rows_by_id("ejercicios", exercises_list, exercise_columns, deleted_ids)

def multiselect_ejercicios(label, options, **kwargs):
    """
    multiselect para elegir ejercicios SIN la opción "Select all" del desplegable.
    El parámetro select_all existe solo en Streamlit 1.63 o superior; si la versión
    instalada es anterior, se usa el multiselect normal sin ese parámetro.
    """
    try:
        return st.multiselect(label, options, select_all=False, **kwargs)
    except TypeError:
        return st.multiselect(label, options, **kwargs)

def sync_ejercicios_desde_selector(sel_key, map_key, orden_key):
    """
    Se ejecuta SOLO cuando el usuario añade o quita ejercicios en el desplegable.
    Traslada esa selección a la lista ordenada de ejercicios (orden_key), respetando
    el orden que ya tenían y añadiendo los nuevos al final.
    """
    nombres = st.session_state.get(sel_key, [])
    mapa = st.session_state.get(map_key, {})
    ids_widget = [mapa[n] for n in nombres if n in mapa]
    orden = st.session_state.get(orden_key, [])
    st.session_state[orden_key] = [e for e in orden if e in ids_widget] + [e for e in ids_widget if e not in orden]

def preparar_selector_ejercicios(ej_options, orden, sel_key, map_key):
    """
    Deja el estado del desplegable coherente con la lista ordenada ANTES de dibujarlo.
    Así el desplegable mantiene siempre la misma identidad (clave fija) y no se
    reinicia ni se cierra cada vez que se añade un ejercicio.
    """
    st.session_state[map_key] = dict(ej_options)
    id_a_nombre = {v: k for k, v in ej_options.items()}
    esperados = [id_a_nombre[e] for e in orden if e in id_a_nombre]
    if st.session_state.get(sel_key) != esperados:
        st.session_state[sel_key] = esperados

def get_filtered_exercises(filtro, selected_ids):
    """Devuelve un diccionario de ejercicios { 'Nombre  ·  Categoría': id } filtrado.
       Asegura que los ejercicios ya seleccionados siempre aparezcan en la lista
       para que el multiselect de Streamlit no los desmarque al cambiar de filtro."""
    options = {}

    # En EEII y EESS se muestran juntas la categoría principal y sus subcategorías
    # y se ordenan únicamente por nombre para que queden intercaladas alfabéticamente.
    if filtro in ("EEII", "EESS"):
        ejercicios_ordenados = sorted(
            exercises,
            key=lambda x: x.get("name", "").lower()
        )
    else:
        ejercicios_ordenados = sorted(
            exercises,
            key=lambda x: (x.get("category", ""), x.get("name", "").lower())
        )

    for e in ejercicios_ordenados:
        cat = e.get("category", "")
        match = False
        if filtro == "Todas": match = True
        elif filtro == "EEII": match = cat.startswith("EEII")
        elif filtro == "EESS": match = cat.startswith("EESS")
        elif cat == filtro: match = True

        # Si coincide con el filtro O ya estaba seleccionado, se incluye
        if match or str(e['id']) in selected_ids:
            # El nombre del ejercicio va primero y la categoría al final, así los
            # nombres quedan siempre alineados en el borde izquierdo aunque la
            # categoría (o su subcategoría entre paréntesis) tenga distinta longitud.
            options[f"{e['name']}  ·  {cat}"] = e['id']
    return options

def nombre_para_paciente(ex_data):
    if not ex_data:
        return ""
    alternativo = ex_data.get("patientName", "").strip()
    return alternativo if alternativo else ex_data.get("name", "")

def get_general_instructions():
    try:
        df = read_worksheet_cached("indicaciones_generales")
        if df.empty: return []
        df = df.dropna(how="all")
        records = []
        for _, r in df.iterrows():
            text = clean_str(r.get("text", r.get("indicacion", "")))
            if text:
                records.append({"id": clean_str(r.get("id", "")), "text": text})
        return records
    except Exception:
        st.session_state.gsheets_read_error = True
        return []

def save_general_instructions(instructions_list, deleted_ids=None):
    return sync_rows_by_id("indicaciones_generales", instructions_list, ["id", "text"], deleted_ids)

def get_plans():
    try:
        df = read_worksheet_cached("sesiones")
        if df.empty: return []
        plans = []
        for _, r in df.iterrows():
            ex_ids_raw = r.get("exerciseIds", "[]")
            if isinstance(ex_ids_raw, str) and ex_ids_raw.startswith("["):
                try: ex_ids = [clean_str(x) for x in json.loads(ex_ids_raw)]
                except: ex_ids = []
            else: ex_ids = []

            inst_raw = r.get("exerciseInstructions", "{}")
            if isinstance(inst_raw, str) and inst_raw.startswith("{"):
                try: cleaned_insts = {clean_str(k): v for k, v in json.loads(inst_raw).items()}
                except: cleaned_insts = {}
            else: cleaned_insts = {}

            plans.append({
                "id": clean_str(r.get("id", "")), 
                "patientId": clean_str(r.get("patientId", "")), 
                "title": clean_str(r.get("title", "")),
                "exerciseIds": ex_ids, 
                "exerciseInstructions": cleaned_insts,
                "generalInstructionIds": json.loads(r.get("generalInstructionIds", "[]")) if isinstance(r.get("generalInstructionIds", "[]"), str) and r.get("generalInstructionIds", "[]").startswith("[") else [],
                "pin": clean_str(r.get("pin", "")),
                "startDate": clean_str(r.get("startDate", "")),
                "isActive": (clean_str(r.get("isActive", "")).lower() in ("true", "1", "si", "sí")) if clean_str(r.get("isActive", "")) else None
            })
        return plans
    except Exception:
        st.session_state.gsheets_read_error = True
        return []

def save_plans(plans_list, deleted_ids=None):
    formatted = []
    for p in plans_list:
        formatted.append({
            "id": p["id"], "patientId": p["patientId"], "title": p["title"],
            "exerciseIds": json.dumps(p["exerciseIds"]), 
            "exerciseInstructions": json.dumps(p["exerciseInstructions"]),
            "generalInstructionIds": json.dumps(p.get("generalInstructionIds", [])),
            "pin": p["pin"],
            "startDate": p.get("startDate", ""),
            "isActive": bool(p.get("isActive", True))
        })
    plan_columns = ["id", "patientId", "title", "exerciseIds", "exerciseInstructions", "generalInstructionIds", "pin", "startDate", "isActive"]
    return sync_rows_by_id("sesiones", formatted, plan_columns, deleted_ids)

def get_programs_af():
    try:
        df = read_worksheet_cached("programas_af")
        if df.empty: return []
        df = df.dropna(how="all")
        programs = []
        for _, r in df.iterrows():
            days_raw = r.get("daysData", "[]")
            if isinstance(days_raw, str) and days_raw.startswith("["):
                try: days_data = json.loads(days_raw)
                except: days_data = []
            else: days_data = []

            programs.append({
                "id": clean_str(r.get("id", "")),
                "patientId": clean_str(r.get("patientId", "")),
                "title": clean_str(r.get("title", "")),
                "frequency": clean_str(r.get("frequency", "")),
                "duration": clean_str(r.get("duration", "")),
                "generalInstructionIds": json.loads(r.get("generalInstructionIds", "[]")) if isinstance(r.get("generalInstructionIds", "[]"), str) and r.get("generalInstructionIds", "[]").startswith("[") else [],
                "generalNote": clean_str(r.get("generalNote", "")),
                "pin": clean_str(r.get("pin", "")),
                "startDate": clean_str(r.get("startDate", "")),
                "daysData": days_data
            })
        return programs
    except Exception:
        st.session_state.gsheets_read_error = True
        return []

def save_programs_af(programs_list, deleted_ids=None):
    formatted = []
    for p in programs_list:
        formatted.append({
            "id": p["id"], "patientId": p["patientId"], "title": p["title"],
            "frequency": p["frequency"], "duration": p["duration"],
            "generalInstructionIds": json.dumps(p.get("generalInstructionIds", [])),
            "generalNote": p["generalNote"], "pin": p["pin"],
            "startDate": p.get("startDate", ""),
            "daysData": json.dumps(p["daysData"])
        })
    program_columns = ["id", "patientId", "title", "frequency", "duration", "generalInstructionIds", "generalNote", "pin", "startDate", "daysData"]
    return sync_rows_by_id("programas_af", formatted, program_columns, deleted_ids)

CHECKIN_COLUMNS = ["id", "planId", "date", "eva", "borg", "comment", "duration_min"]

def get_checkins():
    try:
        df = read_worksheet_cached("checkins")
        if df.empty: return []
        df = df.dropna(how="all")
        records = []
        for _, r in df.iterrows():
            records.append({
                "id": clean_str(r.get("id", "")), 
                "planId": clean_str(r.get("planId", "")), 
                "date": clean_str(r.get("date", "")), 
                "eva": clean_str(r.get("eva", "")), 
                "borg": clean_str(r.get("borg", "")), 
                "comment": clean_str(r.get("comment", "")),
                "duration_min": clean_str(r.get("duration_min", ""))
            })
        return records
    except Exception:
        st.session_state.gsheets_read_error = True
        return []

def save_checkins(checkins_list, deleted_ids=None):
    return sync_rows_by_id("checkins", checkins_list, CHECKIN_COLUMNS, deleted_ids)

def save_checkin_item(plan_id, date, eva, borg, comment, duration_min=None):
    if st.session_state.gsheets_read_error:
        st.error("❌ Error de conexión temporal. Inténtalo de nuevo en unos segundos.")
        return
    row_dict = {
        "id": str(uuid.uuid4()), "planId": str(plan_id), "date": str(date),
        "eva": str(eva), "borg": str(borg), "comment": str(comment),
        "duration_min": "" if duration_min is None else str(duration_min)
    }
    ok = atomic_append_row_by_dict("checkins", row_dict, CHECKIN_COLUMNS)
    if ok:
        st.cache_data.clear()
    else:
        checkins_data = get_checkins()
        checkins_data.append(row_dict)
        save_checkins(checkins_data)

# =============================================================
# PROGRESO EN VIVO DE LA SESIÓN CLÍNICA
# =============================================================
PROGRESO_COLUMNS = ["planId", "opened_at", "checked_exercises"]
LIMITE_INACTIVIDAD_HORAS = 3

def get_progreso_sesion(plan_id):
    vacio = {"planId": str(plan_id), "opened_at": "", "checked_exercises": []}
    try:
        df = conn.read(spreadsheet=SHEET_URL, worksheet="progreso_sesion", ttl=2)
        if df.empty: return vacio
        df = df.dropna(how="all")
        for _, r in df.iterrows():
            if clean_str(r.get("planId", "")) == str(plan_id):
                raw_checks = clean_str(r.get("checked_exercises", "[]"))
                try:
                    checks = json.loads(raw_checks) if raw_checks.strip().startswith("[") else []
                except Exception:
                    checks = []
                return {"planId": str(plan_id), "opened_at": clean_str(r.get("opened_at", "")), "checked_exercises": checks}
        return vacio
    except Exception:
        return vacio

def guardar_progreso_sesion(plan_id, opened_at, checked_exercises):
    row_dict = {"planId": str(plan_id), "opened_at": opened_at, "checked_exercises": json.dumps(checked_exercises)}
    ok = atomic_upsert_row_by_dict("progreso_sesion", "planId", str(plan_id), row_dict, PROGRESO_COLUMNS)
    if not ok:
        try:
            df = conn.read(spreadsheet=SHEET_URL, worksheet="progreso_sesion", ttl=0)
            rows = [] if df.empty else df.to_dict("records")
            rows = [r for r in rows if clean_str(r.get("planId", "")) != str(plan_id)]
            rows.append(row_dict)
            conn.update(spreadsheet=SHEET_URL, worksheet="progreso_sesion", data=pd.DataFrame(rows, columns=PROGRESO_COLUMNS))
        except Exception:
            pass

# =============================================================
# CARGA DE DATOS
# =============================================================
patients = get_patients()
exercises = get_exercises()
for _exercise in exercises:
    _exercise.setdefault("defaultNote", "")
general_instructions = get_general_instructions()
plans = get_plans()
programs_af = get_programs_af()
checkins = get_checkins()

latest_plan_index = {}
for idx, plan in enumerate(plans):
    latest_plan_index[plan["patientId"]] = idx
for idx, plan in enumerate(plans):
    if plan.get("isActive") is None:
        plan["isActive"] = latest_plan_index.get(plan["patientId"]) == idx

# Índices para evitar recorrer listas completas cada vez que se muestra un
# paciente, ejercicio o reporte. La diferencia se nota especialmente al
# crecer la biblioteca y el historial de seguimiento.
patients_by_id = {str(patient["id"]): patient for patient in patients}
exercises_by_id = {str(exercise["id"]): exercise for exercise in exercises}
checkins_by_plan = {}
for checkin in checkins:
    checkins_by_plan.setdefault(str(checkin.get("planId", "")), []).append(checkin)

def get_patient_name(p_id):
    patient = patients_by_id.get(str(p_id))
    return patient["name"] if patient else "Paciente Eliminado"

def calcular_semaforo_paciente(paciente, todos_los_planes, todos_los_checkins):
    p_id = str(paciente["id"])
    planes_paciente = [str(p["id"]) for p in todos_los_planes if str(p["patientId"]) == p_id]
    checkins_pac = [c for c in todos_los_checkins if str(c.get("planId")) in planes_paciente]

    def parse_date(c):
        try: return datetime.datetime.strptime(c["date"], "%Y-%m-%d %H:%M")
        except Exception: return datetime.datetime.min

    iconos = {"ROJO": "🔴", "AMARILLO": "🟡", "VERDE": "🟢"}
    colores_bg = {"ROJO": "#fdecec", "AMARILLO": "#fff8e1", "VERDE": "#e9f6f0"}
    colores_txt = {"ROJO": "#aa3838", "AMARILLO": "#f57f17", "VERDE": "#13765d"}

    def resultado(estado, motivos):
        return {"estado": estado, "icono": iconos[estado], "motivos": motivos,
                "bg_color": colores_bg[estado], "text_color": colores_txt[estado]}

    if len(checkins_pac) < 3:
        if planes_paciente:
            return resultado("AMARILLO", [f"Necesita al menos 3 reportes para calcular su adherencia (lleva {len(checkins_pac)})"])
        return resultado("VERDE", [])

    checkins_ordenados = sorted(checkins_pac, key=parse_date, reverse=True)
    ahora = datetime.datetime.now()
    checkins_7d = [c for c in checkins_ordenados if (ahora - parse_date(c)).days <= 7]

    motivos = []
    puntos_ponderados = 0.0
    peso_total = 0.0

    def registrar(score, peso, motivo_si_no_verde=None):
        nonlocal puntos_ponderados, peso_total
        puntos_ponderados += score * peso
        peso_total += peso
        if score < 2 and motivo_si_no_verde:
            motivos.append(motivo_si_no_verde)

    duraciones_7d = []
    for c in checkins_7d:
        try:
            if str(c.get("duration_min", "")).strip() != "":
                duraciones_7d.append(float(c["duration_min"]))
        except: pass
    if duraciones_7d:
        if any(d < 30 for d in duraciones_7d):
            registrar(0, 2, "Alguna sesión de esta semana duró menos de 30 min")
        elif any(d <= 45 for d in duraciones_7d):
            registrar(1, 2, "Alguna sesión de esta semana duró entre 30 y 45 min")
        else:
            registrar(2, 2)

    evas_7d = []
    for c in checkins_7d:
        try: evas_7d.append(float(c.get("eva", 0)))
        except: pass
    if evas_7d:
        peor_eva = max(evas_7d)
        if peor_eva >= 7:
            registrar(0, 2, f"Dolor alto en alguna sesión de esta semana (EVA {int(peor_eva)}/10)")
        elif peor_eva >= 4:
            registrar(1, 2, f"Dolor moderado en alguna sesión de esta semana (EVA {int(peor_eva)}/10)")
        else:
            registrar(2, 2)

    try:
        eva_ultima = float(checkins_ordenados[0].get("eva", 0))
        eva_penultima = float(checkins_ordenados[1].get("eva", 0))
        delta_eva = eva_ultima - eva_penultima
        if delta_eva >= 2:
            registrar(0, 1, f"Subida de dolor entre las dos últimas sesiones (+{int(delta_eva)} puntos de EVA)")
        else:
            registrar(2, 1)
    except: pass

    try:
        ultimas_3 = checkins_ordenados[:3]
        borgs_ultimas_3 = [float(c.get("borg", 0)) for c in ultimas_3]
        if len(borgs_ultimas_3) == 3 and all(b >= 8 for b in borgs_ultimas_3):
            registrar(0, 1, "Fatiga muy alta (Borg ≥8) en las últimas 3 sesiones seguidas")
        else:
            registrar(2, 1)
    except: pass

    n_checkins_7d = len(checkins_7d)
    if n_checkins_7d < 2:
        registrar(0, 1, f"Menos de 2 sesiones esta semana ({n_checkins_7d})")
    elif n_checkins_7d == 2:
        registrar(1, 1, "Solo 2 sesiones esta semana")
    else:
        registrar(2, 1)

    if peso_total == 0:
        return resultado("AMARILLO", ["No hay datos suficientes de esta semana para calcular la adherencia"])

    media = puntos_ponderados / peso_total
    if media >= 1.5: estado = "VERDE"
    elif media >= 0.75: estado = "AMARILLO"
    else: estado = "ROJO"

    return resultado(estado, motivos)

def get_exercise(e_id):
    return exercises_by_id.get(str(e_id))

def render_general_instructions_box(ids):
    texts = []
    for i_id in ids or []:
        for item in general_instructions:
            if str(item["id"]) == str(i_id):
                texts.append(item["text"])
                break
    if not texts: return
    lis = "".join(f"<li style='margin-bottom:8px;'>{text}</li>" for text in texts)
    st.markdown(f"""<div style='background:#fff; border:1px solid #dce7e2; border-left:5px solid #13765d; border-radius:14px; padding:18px 22px; margin:0 0 25px 0;'>
<div style='color:#13765d; font-size:14px; font-weight:800; text-transform:uppercase; letter-spacing:.8px; margin-bottom:10px;'>📌 Indicaciones generales</div>
<ul style='color:#17352e; margin:0; padding-left:22px; font-size:15px; line-height:1.55;'>{lis}</ul>
</div>""", unsafe_allow_html=True)

# =============================================================
# MÓDULO 1: ÁREA CLÍNICA
# =============================================================
if st.session_state.admin_mode:

    @st.dialog("✏️ Editar Sesión Clínica", width="large")
    def modal_editar_sesion(pl):
        pl_id = pl["id"]
        original_session_exercise_ids = set(pl.get("exerciseIds", []))
        
        pac_idx = 0
        patient_ids = [p["id"] for p in patients]
        if pl["patientId"] in patient_ids:
            pac_idx = patient_ids.index(pl["patientId"])
            
        paciente_sel = st.selectbox("1. Cambiar Paciente:", options=patient_ids, format_func=get_patient_name, index=pac_idx)
        titulo_sesion = st.text_input("2. Título de la Sesión:", value=pl["title"])
        
        st.markdown("**3. Selecciona los ejercicios:**")
        
        if f"edit_ses_{pl_id}_ejs" not in st.session_state:
            st.session_state[f"edit_ses_{pl_id}_ejs"] = pl["exerciseIds"].copy()

        # Filtro por categoría (igual que en programas de AF): primero las categorías grandes
        # categorías, y si es EEII o EESS, un segundo filtro a la derecha con sus subcategorías.
        filt_macro_key = f"filt_macro_es_{pl_id}"
        if filt_macro_key not in st.session_state or st.session_state[filt_macro_key] not in MACRO_CATEGORIAS:
            st.session_state[filt_macro_key] = MACRO_CATEGORIAS[0]

        if st.session_state.get(filt_macro_key, MACRO_CATEGORIAS[0]) in ("EEII", "EESS"):
            col_fmacro, col_fsub = st.columns([1, 1])
            filtro_macro = col_fmacro.selectbox("Filtrar por categoría:", MACRO_CATEGORIAS, key=filt_macro_key)
            filt_sub_key = f"filt_sub_es_{pl_id}"
            if filtro_macro == "EEII":
                sub_options = ["EEII", "EEII (3FE)", "EEII (H-H)"]
                sub_labels = {"EEII": "EEII", "EEII (3FE)": "EEII (3FE)", "EEII (H-H)": "EEII (H-H)"}
            else:
                sub_options = ["EESS", "EESS (empuje)", "EESS (traccion)"]
                sub_labels = {"EESS": "EESS", "EESS (empuje)": "EESS (empuje)", "EESS (traccion)": "EESS (traccion)"}
            if filt_sub_key not in st.session_state or st.session_state[filt_sub_key] not in sub_options:
                st.session_state[filt_sub_key] = sub_options[0]
            filtro_cat = col_fsub.selectbox("Filtro de ejercicios:", sub_options, format_func=lambda x: sub_labels.get(x, x), key=filt_sub_key)
        else:
            filtro_cat = st.selectbox("Filtrar por categoría:", MACRO_CATEGORIAS, key=filt_macro_key)

        ej_options_all = get_filtered_exercises(filtro_cat, st.session_state[f"edit_ses_{pl_id}_ejs"])
        preparar_selector_ejercicios(ej_options_all, st.session_state[f"edit_ses_{pl_id}_ejs"], f"edit_ses_{pl_id}_ejs_sel", f"edit_ses_{pl_id}_ejs_map")
        multiselect_ejercicios(
            "Buscador de ejercicios", options=list(ej_options_all.keys()), key=f"edit_ses_{pl_id}_ejs_sel",
            on_change=sync_ejercicios_desde_selector, args=(f"edit_ses_{pl_id}_ejs_sel", f"edit_ses_{pl_id}_ejs_map", f"edit_ses_{pl_id}_ejs"),
            label_visibility="collapsed"
        )

        opciones_ind = {item["text"]: item["id"] for item in general_instructions}
        default_ind = [item["text"] for item in general_instructions if item["id"] in pl.get("generalInstructionIds", [])]
        selected_ind = st.multiselect("**4. Indicaciones generales:**", options=list(opciones_ind.keys()), default=default_ind, key=f"edit_ses_ind_{pl_id}", placeholder="Selecciona las indicaciones para esta sesión...")
        selected_general_instruction_ids = [opciones_ind[x] for x in selected_ind]

        instrucciones_dict = {}
        if st.session_state[f"edit_ses_{pl_id}_ejs"]:
            st.markdown("**5. Configuración y Orden:**")
            for idx, e_id in enumerate(st.session_state[f"edit_ses_{pl_id}_ejs"]):
                ej_obj = get_exercise(e_id)
                ej_name = ej_obj['name'] if ej_obj else "Ejercicio"
                prev_inst = pl["exerciseInstructions"].get(e_id, {})
                
                c_t, c_s, c_r, c_n, c_up, c_dn = st.columns([4, 1.5, 1.5, 2.5, 0.6, 0.6])
                with c_t: 
                    st.markdown(f"<div style='margin-top:8px; font-size:14px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;'>{idx+1}. {ej_name}</div>", unsafe_allow_html=True)
                with c_s: 
                    s = st.text_input("S", value=prev_inst.get("series", ""), key=f"es_{pl_id}_{e_id}", label_visibility="collapsed", placeholder="Series")
                with c_r: 
                    r = st.text_input("R", value=prev_inst.get("reps", ""), key=f"er_{pl_id}_{e_id}", label_visibility="collapsed", placeholder="Reps")
                with c_n:
                    existing_note = prev_inst.get("notes", "")
                    if not existing_note and e_id not in original_session_exercise_ids:
                        existing_note = ej_obj.get("defaultNote", "") if ej_obj else ""
                    n = st.text_input("N", value=existing_note, key=f"en_{pl_id}_{e_id}", label_visibility="collapsed", placeholder="Notas")
                with c_up:
                    if st.button("⬆️", key=f"eup_{pl_id}_{e_id}") and idx > 0:
                        st.session_state[f"edit_ses_{pl_id}_ejs"][idx-1], st.session_state[f"edit_ses_{pl_id}_ejs"][idx] = st.session_state[f"edit_ses_{pl_id}_ejs"][idx], st.session_state[f"edit_ses_{pl_id}_ejs"][idx-1]
                        st.rerun()
                with c_dn:
                    if st.button("⬇️", key=f"edn_{pl_id}_{e_id}") and idx < len(st.session_state[f"edit_ses_{pl_id}_ejs"]) - 1:
                        st.session_state[f"edit_ses_{pl_id}_ejs"][idx+1], st.session_state[f"edit_ses_{pl_id}_ejs"][idx] = st.session_state[f"edit_ses_{pl_id}_ejs"][idx], st.session_state[f"edit_ses_{pl_id}_ejs"][idx+1]
                        st.rerun()
                        
                instrucciones_dict[e_id] = {"series": s, "reps": r, "notes": n}
                
        st.write("")
        c_save, c_cancel = st.columns([2, 1])
        if c_save.button("💾 Guardar Todos los Cambios", type="primary", use_container_width=True):
            pl["patientId"] = paciente_sel
            pl["title"] = titulo_sesion
            pl["exerciseIds"] = st.session_state[f"edit_ses_{pl_id}_ejs"]
            pl["exerciseInstructions"] = instrucciones_dict
            pl["generalInstructionIds"] = selected_general_instruction_ids
            save_plans(plans)
            st.session_state.editing_sesion_id = None
            st.rerun()
        if c_cancel.button("❌ Cancelar", use_container_width=True):
            st.session_state.editing_sesion_id = None
            st.rerun()

    @st.dialog("✏️ Editar Programa de AF", width="large")
    def modal_editar_programa(pr):
        pr_id = pr["id"]
        
        pac_idx = [p["id"] for p in patients].index(pr["patientId"]) if pr["patientId"] in [p["id"] for p in patients] else 0
        
        c1, c2 = st.columns([1, 2])
        af_paciente = c1.selectbox("1. Paciente:", options=[p["id"] for p in patients], format_func=get_patient_name, index=pac_idx)
        af_titulo = c2.text_input("2. Título del programa:", value=pr["title"])
        
        c3, c4 = st.columns(2)
        af_frecuencia = c3.text_input("3. Frecuencia semanal:", value=pr["frequency"])
        af_duracion = c4.text_input("4. Duración por sesión:", value=pr["duration"])
        opciones_ind_af = {item["text"]: item["id"] for item in general_instructions}
        default_ind_af = [item["text"] for item in general_instructions if item["id"] in pr.get("generalInstructionIds", [])]
        selected_ind_af = st.multiselect("**5. Indicaciones generales:**", options=list(opciones_ind_af.keys()), default=default_ind_af, key=f"edit_af_ind_{pr_id}", placeholder="Selecciona las indicaciones para este programa...")
        selected_general_instruction_ids_af = [opciones_ind_af[x] for x in selected_ind_af]
        af_nota = st.text_input("6. Nota general:", value=pr["generalNote"])
        
        st.divider()
        st.markdown("### 📅 Días y Bloques")
        
        if f"edit_af_{pr_id}_dias" not in st.session_state:
            st.session_state[f"edit_af_{pr_id}_dias"] = max(1, len(pr["daysData"]))

        cb1, cb2 = st.columns(2)
        if cb1.button("➕ Añadir Día al Plan"):
            st.session_state[f"edit_af_{pr_id}_dias"] += 1
            st.rerun()
        if cb2.button("➖ Quitar Último Día") and st.session_state[f"edit_af_{pr_id}_dias"] > 1:
            st.session_state[f"edit_af_{pr_id}_dias"] -= 1
            st.rerun()
            
        dias_construidos = []
        for d_idx in range(st.session_state[f"edit_af_{pr_id}_dias"]):
            st.markdown(f"<div style='background:#f6f8f6; padding:15px; border-radius:12px; border:1px solid #dce7e2; margin-top:15px;'><h4 style='color:#13765d !important; margin:0;'>DÍA {d_idx + 1}</h4></div>", unsafe_allow_html=True)
            
            def_d_title = pr["daysData"][d_idx]["dayTitle"] if d_idx < len(pr["daysData"]) else f"Día {d_idx+1}"
            d_titulo = st.text_input(f"Título del Día {d_idx+1}:", value=def_d_title, key=f"edit_dtit_{pr_id}_{d_idx}")
            
            if f"edit_af_{pr_id}_b_{d_idx}" not in st.session_state:
                st.session_state[f"edit_af_{pr_id}_b_{d_idx}"] = max(1, len(pr["daysData"][d_idx].get("blocks", []))) if d_idx < len(pr["daysData"]) else 1
                
            cc1, cc2 = st.columns(2)
            if cc1.button(f"➕ Añadir Bloque al Día {d_idx+1}", key=f"eaddB_{pr_id}_{d_idx}"):
                st.session_state[f"edit_af_{pr_id}_b_{d_idx}"] += 1
                st.rerun()
            if cc2.button(f"➖ Quitar Bloque al Día {d_idx+1}", key=f"esubB_{pr_id}_{d_idx}") and st.session_state[f"edit_af_{pr_id}_b_{d_idx}"] > 1:
                st.session_state[f"edit_af_{pr_id}_b_{d_idx}"] -= 1
                st.rerun()
                
            bloques_dia = []
            for b_idx in range(st.session_state[f"edit_af_{pr_id}_b_{d_idx}"]):
                with st.container(border=True):
                    old_block = None
                    if d_idx < len(pr["daysData"]) and b_idx < len(pr["daysData"][d_idx].get("blocks", [])):
                        old_block = pr["daysData"][d_idx]["blocks"][b_idx]
                        
                    old_block_cat = old_block.get("blockCategory") if old_block else MACRO_CATEGORIAS[0]
                    if old_block_cat not in MACRO_CATEGORIAS and (str(old_block_cat).startswith("EEII") or str(old_block_cat).startswith("EESS")):
                        old_block_cat = "EEII" if str(old_block_cat).startswith("EEII") else "EESS"
                        
                    def_cat_idx = MACRO_CATEGORIAS.index(old_block_cat) if old_block_cat in MACRO_CATEGORIAS else 0
                    def_rule = old_block.get("blockRule", "") if old_block else ""
                    
                    if st.session_state.get(f"ebcat_{pr_id}_{d_idx}_{b_idx}", old_block_cat) in ("EEII", "EESS"):
                        col_bcat, col_bsub, col_breg = st.columns([1, 1, 1.5])
                        b_cat = col_bcat.selectbox("Categoría:", MACRO_CATEGORIAS, index=def_cat_idx, key=f"ebcat_{pr_id}_{d_idx}_{b_idx}")
                        if b_cat == "EEII":
                            sub_options = ["EEII", "EEII (3FE)", "EEII (H-H)"]
                            sub_labels = {"EEII": "EEII", "EEII (3FE)": "EEII (3FE)", "EEII (H-H)": "EEII (H-H)"}
                            sub_key = f"ebsub_{pr_id}_{d_idx}_{b_idx}"
                            if sub_key in st.session_state and st.session_state[sub_key] not in sub_options:
                                st.session_state[sub_key] = "EEII"
                            b_sub = col_bsub.selectbox("Filtro de ejercicios (EEII):", sub_options, format_func=lambda x: sub_labels.get(x, x), key=sub_key)
                        else:
                            sub_options = ["EESS", "EESS (empuje)", "EESS (traccion)"]
                            sub_labels = {"EESS": "EESS", "EESS (empuje)": "EESS (empuje)", "EESS (traccion)": "EESS (traccion)"}
                            sub_key = f"ebsub_{pr_id}_{d_idx}_{b_idx}"
                            if sub_key in st.session_state and st.session_state[sub_key] not in sub_options:
                                st.session_state[sub_key] = "EESS"
                            b_sub = col_bsub.selectbox("Filtro de ejercicios (EESS):", sub_options, format_func=lambda x: sub_labels.get(x, x), key=sub_key)
                        b_regla = col_breg.text_input("Regla / Indicación:", value=def_rule, key=f"ebreg_{pr_id}_{d_idx}_{b_idx}")
                    else:
                        col_bcat, col_breg = st.columns([1, 2])
                        b_cat = col_bcat.selectbox("Categoría:", MACRO_CATEGORIAS, index=def_cat_idx, key=f"ebcat_{pr_id}_{d_idx}_{b_idx}")
                        b_sub = b_cat
                        b_regla = col_breg.text_input("Regla / Indicación:", value=def_rule, key=f"ebreg_{pr_id}_{d_idx}_{b_idx}")
                    
                    if f"edit_af_{pr_id}_ejs_{d_idx}_{b_idx}" not in st.session_state:
                        default_ids = []
                        if old_block:
                            default_ids = [ex["exerciseId"] for ex in old_block.get("exercises", [])]
                        st.session_state[f"edit_af_{pr_id}_ejs_{d_idx}_{b_idx}"] = default_ids
                        
                    current_block_ids = st.session_state[f"edit_af_{pr_id}_ejs_{d_idx}_{b_idx}"]
                    ej_options_block = get_filtered_exercises(b_sub, current_block_ids)
                    default_nombres = [k for k, v in ej_options_block.items() if v in current_block_ids]
                    
                    b_selected_names = multiselect_ejercicios("Ejercicios:", options=list(ej_options_block.keys()), default=default_nombres, key=f"ebsel_{pr_id}_{d_idx}_{b_idx}", label_visibility="collapsed")
                    
                    new_ids = [ej_options_block[n] for n in b_selected_names if n in ej_options_block]
                    st.session_state[f"edit_af_{pr_id}_ejs_{d_idx}_{b_idx}"] = [e for e in st.session_state[f"edit_af_{pr_id}_ejs_{d_idx}_{b_idx}"] if e in new_ids]
                    for e in new_ids:
                        if e not in st.session_state[f"edit_af_{pr_id}_ejs_{d_idx}_{b_idx}"]:
                            st.session_state[f"edit_af_{pr_id}_ejs_{d_idx}_{b_idx}"].append(e)
                            
                    ejs_bloque_info = []
                    for idx_e, eid in enumerate(st.session_state[f"edit_af_{pr_id}_ejs_{d_idx}_{b_idx}"]):
                        ej_obj = get_exercise(eid)
                        ename = ej_obj['name'] if ej_obj else "Ejercicio"
                        
                        def_prio = False
                        def_s = ""
                        def_r = ""
                        def_n = ej_obj.get("defaultNote", "") if ej_obj else ""
                        if old_block:
                            for ex_old in old_block.get("exercises", []):
                                if ex_old.get("exerciseId") == eid:
                                    def_prio = ex_old.get("isPriority", False)
                                    def_s = ex_old.get("series", "")
                                    def_r = ex_old.get("reps", "")
                                    def_n = ex_old.get("notes", "")
                                    break
                                    
                        prio_key = f"eprio_{pr_id}_{d_idx}_{b_idx}_{eid}"
                        if prio_key not in st.session_state:
                            st.session_state[prio_key] = def_prio
                            
                        ce1, ce2, ce3, ce4, ce5, ce6, ce7 = st.columns([3, 1, 1, 2, 1.5, 0.6, 0.6])
                        with ce1:
                            st.markdown(f"<div style='margin-top:6px; font-weight:bold; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;'>{idx_e+1}. {ename}</div>", unsafe_allow_html=True)
                        with ce2:
                            s = st.text_input("S", value=def_s, key=f"es_af_{pr_id}_{d_idx}_{b_idx}_{eid}", placeholder="Ser", label_visibility="collapsed")
                        with ce3:
                            r = st.text_input("R", value=def_r, key=f"er_af_{pr_id}_{d_idx}_{b_idx}_{eid}", placeholder="Rep", label_visibility="collapsed")
                        with ce4:
                            n = st.text_input("N", value=def_n, key=f"en_af_{pr_id}_{d_idx}_{b_idx}_{eid}", placeholder="Nota", label_visibility="collapsed")
                        with ce5:
                            es_prio = st.checkbox("⭐ Prio", key=prio_key)
                        with ce6:
                            if st.button("⬆️", key=f"eup_{pr_id}_{d_idx}_{b_idx}_{eid}") and idx_e > 0:
                                st.session_state[f"edit_af_{pr_id}_ejs_{d_idx}_{b_idx}"][idx_e-1], st.session_state[f"edit_af_{pr_id}_ejs_{d_idx}_{b_idx}"][idx_e] = st.session_state[f"edit_af_{pr_id}_ejs_{d_idx}_{b_idx}"][idx_e], st.session_state[f"edit_af_{pr_id}_ejs_{d_idx}_{b_idx}"][idx_e-1]
                                st.rerun()
                        with ce7:
                            if st.button("⬇️", key=f"edn_{pr_id}_{d_idx}_{b_idx}_{eid}") and idx_e < len(st.session_state[f"edit_af_{pr_id}_ejs_{d_idx}_{b_idx}"])-1:
                                st.session_state[f"edit_af_{pr_id}_ejs_{d_idx}_{b_idx}"][idx_e+1], st.session_state[f"edit_af_{pr_id}_ejs_{d_idx}_{b_idx}"][idx_e] = st.session_state[f"edit_af_{pr_id}_ejs_{d_idx}_{b_idx}"][idx_e], st.session_state[f"edit_af_{pr_id}_ejs_{d_idx}_{b_idx}"][idx_e+1]
                                st.rerun()
                            
                        ejs_bloque_info.append({"exerciseId": eid, "isPriority": es_prio, "series": s, "reps": r, "notes": n})
                        
                    bloques_dia.append({
                        "blockTitle": f"{b_cat} {b_regla}".strip(),
                        "blockCategory": b_cat,
                        "blockRule": b_regla,
                        "exercises": ejs_bloque_info
                    })
            dias_construidos.append({
                "dayTitle": d_titulo,
                "blocks": bloques_dia
            })
            
        st.write("")
        c_save, c_cancel = st.columns([2, 1])
        if c_save.button("💾 Guardar Todos los Cambios", type="primary", use_container_width=True):
            pr["patientId"] = af_paciente
            pr["title"] = af_titulo
            pr["frequency"] = af_frecuencia
            pr["duration"] = af_duracion
            pr["generalInstructionIds"] = selected_general_instruction_ids_af
            pr["generalNote"] = af_nota
            pr["daysData"] = dias_construidos
            save_programs_af(programs_af)
            st.session_state.editing_program_id = None
            st.rerun()
        if c_cancel.button("❌ Cancelar", use_container_width=True):
            st.session_state.editing_program_id = None
            st.rerun()

    st.sidebar.markdown("<h2 style='color:#13765d !important;'>🩺 FisioSesión</h2>", unsafe_allow_html=True)
    
    menu_seleccion = st.sidebar.radio(
        "Panel de Control:",
        ["📁 Archivo", "🩺 Sesiones", "🏋️ Programas de AF"]
    )
    
    st.sidebar.divider()
    if st.sidebar.button("🔒 Cerrar Sesión Segura", type="primary"):
        st.session_state.admin_mode = False
        st.session_state.logged_pin = None
        st.rerun()

    st.sidebar.divider()
    
    backup_data = {
        "pacientes": patients,
        "ejercicios": exercises,
        "indicaciones_generales": general_instructions,
        "sesiones": plans,
        "programas_af": programs_af,
        "checkins": checkins
    }
    
    backup_json = json.dumps(backup_data, ensure_ascii=False, indent=2)
    
    st.sidebar.download_button(
        label="📥 Descargar Copia de Seguridad",
        data=backup_json,
        file_name=f"backup_fisiosesion_{datetime.datetime.now().strftime('%Y%m%d_%H%M')}.json",
        mime="application/json",
        use_container_width=True
    )
    st.sidebar.caption("Pulsa aquí regularmente para guardar una copia de todos tus pacientes y ejercicios en tu ordenador.")

    if st.session_state.gsheets_read_error:
        st.error("⚠️ Atención: Ha habido un fallo de conexión con Google Sheets. Las funciones de guardado y borrado están bloqueadas temporalmente para proteger tus datos. Recarga la página en unos segundos.")

    if menu_seleccion == "📁 Archivo":
        st.markdown("<h1>📁 Base de Datos y Archivo</h1>", unsafe_allow_html=True)
        tab_pac, tab_ej, tab_ind = st.tabs(["👥 Pacientes", "🎥 Ejercicios", "📌 Indicaciones generales"])
        
        with tab_pac:
            with st.expander("➕ Añadir Nuevo Paciente", expanded=False):
                with st.form("nuevo_paciente_form", clear_on_submit=True):
                    c_np1, c_np2, c_np3, c_np4 = st.columns([2.2, 1.3, 1.8, 1.5])
                    new_p_name = c_np1.text_input("Nombre completo:")
                    new_p_phone = c_np2.text_input("Teléfono:")
                    new_p_lesion = c_np3.text_input("Lesión:", placeholder="Ej: Esguince tobillo")
                    new_p_review_input = c_np4.text_input("Próxima revisión (DD/MM/AAAA):", value="", placeholder="Ej: 15/03/2026")
                    
                    st.caption("Podrás añadir la anamnesis, inspección física, movilidad y fuerza de la primera revisión justo después de crear el paciente, desde su ficha.")
                    
                    if st.form_submit_button("Guardar Paciente Nuevo", type="primary"):
                        if new_p_name:
                            review_str = ""
                            fecha_valida = True
                            if new_p_review_input.strip():
                                try:
                                    review_str = datetime.datetime.strptime(new_p_review_input.strip(), "%d/%m/%Y").strftime("%Y-%m-%d")
                                except ValueError:
                                    fecha_valida = False
                            if not fecha_valida:
                                st.error("⚠️ La fecha de revisión no es válida. Usa el formato DD/MM/AAAA (ej: 15/03/2026).")
                            else:
                                patients.append({
                                    "id": str(uuid.uuid4()), "name": new_p_name, "phone": new_p_phone,
                                    "lesion": new_p_lesion,
                                    "review_date": review_str,
                                    "revisions": []
                                })
                                save_patients(patients)
                                st.success("¡Paciente añadido y sincronizado!")
                                st.rerun()

            total_pacs = len(patients)
            st.markdown(f"<h3 style='margin-top:20px;'>Directorio y Perfiles ({total_pacs})</h3>", unsafe_allow_html=True)
            search_pac = st.text_input("🔍 Buscar paciente por nombre o teléfono:")
            
            pacs_filtrados = patients
            if search_pac:
                q_pac = search_pac.lower()
                pacs_filtrados = [p for p in pacs_filtrados if q_pac in p["name"].lower() or q_pac in p.get("phone", "").lower()]

            if not pacs_filtrados:
                st.info("No se han encontrado pacientes.")
                
            for p in pacs_filtrados:
                titulo_exp = f"👤 {p['name']} - 📞 {p.get('phone', 'Sin teléfono')}" if p.get('phone') else f"👤 {p['name']}"
                with st.expander(titulo_exp):
                    st.markdown("#### 📋 Sesiones / Programas Asignados")
                    sesiones_del_paciente = [pl for pl in plans if str(pl["patientId"]) == str(p["id"])]
                    progs_del_paciente = [pr for pr in programs_af if str(pr["patientId"]) == str(p["id"])]
                    
                    if sesiones_del_paciente:
                        st.markdown("**Sesiones Clínicas:**")
                        for pi in reversed(sesiones_del_paciente):
                            st.write(f"- {pi['title']} (PIN: {pi['pin']})")
                    
                    if progs_del_paciente:
                        st.markdown("**Programas de AF:**")
                        for pr in reversed(progs_del_paciente):
                            st.write(f"- {pr['title']} (PIN: {pr['pin']})")

                    if not sesiones_del_paciente and not progs_del_paciente:
                        st.write("No tiene planes ni programas asignados todavía.")

                    st.divider()
                    st.markdown("#### ⚙️ Datos del Paciente")
                    
                    ce1, ce2, ce3, ce4 = st.columns([2.2, 1.3, 1.8, 1.5])
                    edit_name = ce1.text_input("Nombre del paciente", value=p["name"], key=f"name_{p['id']}")
                    edit_phone = ce2.text_input("Teléfono", value=p.get("phone", ""), key=f"phone_{p['id']}")
                    edit_lesion = ce3.text_input("Lesión", value=p.get("lesion", ""), key=f"lesion_{p['id']}", placeholder="Ej: Esguince tobillo")
                    
                    try:
                        curr_rev_display = datetime.datetime.strptime(p.get("review_date", ""), "%Y-%m-%d").strftime("%d/%m/%Y")
                    except:
                        curr_rev_display = ""
                    edit_review_input = ce4.text_input("Próxima revisión (DD/MM/AAAA)", value=curr_rev_display, key=f"rev_{p['id']}", placeholder="Ej: 15/03/2026")
                    
                    if st.button("💾 Actualizar Datos", key=f"upd_{p['id']}", type="primary"):
                        nueva_review_str = ""
                        fecha_valida = True
                        if edit_review_input.strip():
                            try:
                                nueva_review_str = datetime.datetime.strptime(edit_review_input.strip(), "%d/%m/%Y").strftime("%Y-%m-%d")
                            except ValueError:
                                fecha_valida = False
                        if not fecha_valida:
                            st.error("⚠️ La fecha de revisión no es válida. Usa el formato DD/MM/AAAA (ej: 15/03/2026).")
                        else:
                            p["name"] = edit_name; p["phone"] = edit_phone
                            p["lesion"] = edit_lesion
                            p["review_date"] = nueva_review_str
                            save_patients(patients); st.rerun()

                    st.markdown("<h4 style='margin-top:6px; margin-bottom:8px;'>📖 Historial de Revisiones</h4>", unsafe_allow_html=True)

                    p.setdefault("revisions", [])

                    if not p["revisions"]:
                        st.caption("Este paciente todavía no tiene ninguna revisión registrada.")

                    for r_idx, rev in enumerate(p["revisions"]):
                        fecha_rev_disp = ""
                        if rev.get("date"):
                            try:
                                fecha_rev_disp = datetime.datetime.strptime(rev["date"], "%Y-%m-%d").strftime("%d/%m/%Y")
                            except:
                                fecha_rev_disp = ""

                        col_exp, col_fecha_rev = st.columns([8, 1.3])
                        with col_fecha_rev:
                            rev_fecha_input = st.text_input("Fecha", value=fecha_rev_disp, key=f"rev_fecha_{p['id']}_{r_idx}", placeholder="DD/MM/AAAA", label_visibility="collapsed")
                        with col_exp:
                            with st.expander(f"📋 {ordinal_revision(r_idx + 1)}"):
                                rev_ana = st.text_area("**Anamnesis** (entrevista, historia clínica...):", value=rev.get("anamnesis", ""), key=f"rev_ana_{p['id']}_{r_idx}")
                                rev_ins = st.text_area("**Inspección física** (temperatura, coloración, medidas...):", value=rev.get("inspeccion", ""), key=f"rev_ins_{p['id']}_{r_idx}")
                                rev_mov = st.text_area("**Movilidad activa y pasiva** (ROM activo y pasivo...):", value=rev.get("movilidad", ""), key=f"rev_mov_{p['id']}_{r_idx}")
                                rev_fue = st.text_area("**Fuerza** (dinamometría...):", value=rev.get("fuerza", ""), key=f"rev_fue_{p['id']}_{r_idx}")

                                col_save_rev, col_del_rev = st.columns(2)
                                if col_save_rev.button("💾 Guardar revisión", key=f"save_rev_{p['id']}_{r_idx}", type="primary", use_container_width=True):
                                    fecha_rev_valida = True
                                    nueva_fecha_rev = ""
                                    if rev_fecha_input.strip():
                                        try:
                                            nueva_fecha_rev = datetime.datetime.strptime(rev_fecha_input.strip(), "%d/%m/%Y").strftime("%Y-%m-%d")
                                        except ValueError:
                                            fecha_rev_valida = False
                                    if not fecha_rev_valida:
                                        st.error("⚠️ La fecha no es válida. Usa el formato DD/MM/AAAA.")
                                    else:
                                        p["revisions"][r_idx] = {
                                            "date": nueva_fecha_rev, "anamnesis": rev_ana,
                                            "inspeccion": rev_ins, "movilidad": rev_mov, "fuerza": rev_fue
                                        }
                                        save_patients(patients)
                                        st.success("Revisión guardada.")
                                        st.rerun()
                                if col_del_rev.button("🗑️ Eliminar revisión", key=f"del_rev_{p['id']}_{r_idx}", use_container_width=True):
                                    p["revisions"].pop(r_idx)
                                    save_patients(patients)
                                    st.rerun()

                    if st.button("➕ Añadir Revisión", key=f"add_rev_{p['id']}"):
                        p["revisions"].append({"date": "", "anamnesis": "", "inspeccion": "", "movilidad": "", "fuerza": ""})
                        save_patients(patients)
                        st.rerun()

                    st.divider()
                    if st.session_state.confirm_delete_patient_id == p["id"]:
                        st.warning("Vas a borrar definitivamente este paciente, todas sus sesiones, programas y reportes. Esta acción no se puede deshacer desde la aplicación.")
                        confirm_col, cancel_col = st.columns(2)
                        if confirm_col.button("Sí, borrar todos sus datos", key=f"confirm_del_patient_{p['id']}", type="primary", use_container_width=True):
                            patient_id = str(p["id"])
                            deleted_plan_ids = {str(pl["id"]) for pl in plans if str(pl["patientId"]) == patient_id}
                            deleted_program_ids = {str(pr["id"]) for pr in programs_af if str(pr["patientId"]) == patient_id}
                            deleted_checkin_ids = {str(ch["id"]) for ch in checkins if str(ch["planId"]) in deleted_plan_ids}
                            patients = [x for x in patients if str(x["id"]) != patient_id]
                            plans = [pl for pl in plans if str(pl["patientId"]) != patient_id]
                            programs_af = [pr for pr in programs_af if str(pr["patientId"]) != patient_id]
                            checkins = [ch for ch in checkins if str(ch["planId"]) not in deleted_plan_ids]
                            save_checkins(checkins, deleted_checkin_ids)
                            save_plans(plans, deleted_plan_ids)
                            save_programs_af(programs_af, deleted_program_ids)
                            save_patients(patients, {patient_id})
                            st.session_state.confirm_delete_patient_id = None
                            st.rerun()
                        if cancel_col.button("Cancelar", key=f"cancel_del_patient_{p['id']}", use_container_width=True):
                            st.session_state.confirm_delete_patient_id = None
                            st.rerun()
                    elif st.button("🗑️ Borrar Paciente", key=f"del_{p['id']}"):
                        st.session_state.confirm_delete_patient_id = p["id"]
                        st.rerun()

        with tab_ej:
            total_ej = len(exercises)
            st.markdown(f"<h3 style='margin-top:10px;'>🎥 Base de Datos de Ejercicios (Total: {total_ej})</h3>", unsafe_allow_html=True)
            
            with st.form("form_añadir_ejercicio", clear_on_submit=True):
                st.markdown("<div style='color:var(--green); font-weight:bold; font-size:16px; margin: 0 0 10px 0;'>➕ AÑADIR NUEVO EJERCICIO</div>", unsafe_allow_html=True)
                
                # Mismo orden que en el listado de abajo: nombre, comentario, nombre para el paciente, enlace,
                # categoría y botón. El enlace se estrecha (3 → 2) para dejar sitio al comentario, que ocupa lo justo para su botón.
                cn1, cn_comment, cn_alt, cn2, cn3, cn4 = st.columns([3, 0.65, 2.9, 2.0, 1.55, 1])
                with cn1:
                    new_n = st.text_input("new_n", placeholder="Nombre del ejercicio...", label_visibility="collapsed")
                with cn_comment:
                    with st.popover("📝", help="Añadir un comentario asociado a este ejercicio"):
                        st.markdown("".join(linea.strip() for linea in """
                            <div style="position:relative; background:#fffef7; border:2px solid #13765d; border-radius:20px 20px 20px 7px; padding:14px 17px 15px 17px; margin:0 0 12px 0; color:#103d33; font-size:13px; line-height:1.5; box-shadow:0 5px 15px rgba(16,61,51,.12);">
                            <div style="font-size:15px; font-weight:800; color:#13765d; margin-bottom:5px;">📝 Comentario del ejercicio</div>
                            <div>Este texto aparecerá automáticamente en <strong>Notas</strong> al añadir este ejercicio a una sesión clínica o a un programa de AF.</div>
                            </div>
                            <div style="width:0; height:0; border-top:12px solid #13765d; border-right:12px solid transparent; margin:-12px 0 10px 18px;"></div>
                        """.splitlines()), unsafe_allow_html=True)
                        new_default_note = st.text_area(
                            "Comentario", key="new_default_note", height=130,
                            placeholder="Ej: Mantén la rodilla alineada...", label_visibility="collapsed"
                        )
                with cn_alt:
                    new_pn = st.text_input("new_pn", placeholder="Nombre para el paciente (opcional)...", label_visibility="collapsed")
                with cn2:
                    new_u = st.text_input("new_u", placeholder="Enlace de YouTube...", label_visibility="collapsed")
                with cn3:
                    new_c = st.selectbox("new_c", CATEGORIAS_EJ, label_visibility="collapsed")
                with cn4:
                    btn_add = st.form_submit_button("➕ Añadir", type="primary", use_container_width=True)
                
                if btn_add:
                    if new_n.strip():
                        exercises.append({
                            "id": str(uuid.uuid4()),
                            "name": new_n.strip(),
                            "patientName": new_pn.strip(),
                            "videoUrl": new_u.strip(),
                            "category": new_c,
                            "defaultNote": new_default_note.strip()
                        })
                        save_exercises(exercises)
                        st.success("¡Ejercicio añadido a la base de datos!")
                        st.rerun()
                    else:
                        st.warning("⚠️ El nombre del ejercicio es obligatorio.")
            
            st.write("")

            # Buscador y filtro de categoría. En el filtro, "EEII" y "EESS" muestran todos los
            # ejercicios de esa categoría, y justo debajo van sus dos subcategorías por separado.
            col_search_ej, col_cat_ej = st.columns([3, 2])
            search_exercise_library = col_search_ej.text_input(
                "🔍 Buscar ejercicio", key="library_exercise_search",
                placeholder="Escribe parte del nombre..."
            )
            opciones_filtro_biblioteca = ["Todas", "CORE", "EEII", "EEII (3FE)", "EEII (H-H)", "EESS", "EESS (empuje)", "EESS (traccion)", "Estiramientos y movilidad", "Propiocepción"]
            subcategorias_biblioteca = ("EEII (3FE)", "EEII (H-H)", "EESS (empuje)", "EESS (traccion)")
            category_filter_library = col_cat_ej.selectbox(
                "Categoría", opciones_filtro_biblioteca,
                format_func=lambda x: f"↳ {x}" if x in subcategorias_biblioteca else x,
                key="library_category_filter"
            )

            def belongs_to_macro(category, macro):
                if macro == "EEII":
                    return category in ["EEII", "EEII (3FE)", "EEII (H-H)"]
                if macro == "EESS":
                    return category in ["EESS", "EESS (empuje)", "EESS (traccion)"]
                return category == macro

            normalized_search = search_exercise_library.strip().lower()
            filtered_library_exercises = [
                exercise for exercise in exercises
                if (not normalized_search or normalized_search in exercise.get("name", "").lower()
                    or normalized_search in exercise.get("patientName", "").lower())
                and (category_filter_library == "Todas" or belongs_to_macro(exercise.get("category", ""), category_filter_library))
            ]
            # Se muestran todos los ejercicios que cumplan la búsqueda y el filtro, sin dividir en páginas.
            visible_library_exercises = filtered_library_exercises
            st.caption(f"Mostrando {len(visible_library_exercises)} de {total_ej} ejercicio(s).")
            
            with st.container():
                btn_save = st.button("💾 Guardar Todos los Cambios", type="primary", use_container_width=True, key="save_all_exercises")
                st.markdown("<hr style='margin: 10px 0 20px 0;'>", unsafe_allow_html=True)
                
                nuevos_datos = {}
                ids_borrar = []
                
                c_h1, c_h_comment, c_h_alt, c_h2, c_h3, c_h4 = st.columns([2.7, 1.0, 2.0, 2.5, 1.3, 1.0])
                c_h1.caption("NOMBRE")
                c_h_alt.caption("NOMBRE PARA EL PACIENTE")
                c_h2.caption("ENLACE YOUTUBE")
                c_h3.caption("CATEGORÍA")
                c_h4.caption("ACCIÓN")
                
                # Agrupamos por las categorías principales para que se vea limpio
                for macro in MACRO_CATEGORIAS:
                    def in_macro(cat, mac):
                        if mac == "EEII": return cat in ["EEII", "EEII (3FE)", "EEII (H-H)"]
                        if mac == "EESS": return cat in ["EESS", "EESS (empuje)", "EESS (traccion)"]
                        return cat == mac
                        
                    ej_macro = [e for e in visible_library_exercises if in_macro(e.get("category"), macro)]
                    ej_macro = sorted(ej_macro, key=lambda x: x["name"].lower() if macro in ("EEII", "EESS") else (x.get("category", ""), x["name"].lower()))
                    
                    if ej_macro:
                        st.markdown(f"<div style='color:var(--dark); font-weight:bold; font-size:16px; margin: 15px 0 5px 0; border-bottom: 1px solid var(--line);'>{macro} (Total: {len(ej_macro)})</div>", unsafe_allow_html=True)
                        for e in ej_macro:
                            eid = e["id"]
                            c1, c_comment, c_alt, c2, c3, c4 = st.columns([2.7, 1.0, 2.0, 2.5, 1.3, 1.0])
                            with c1:
                                n = st.text_input("n", value=e["name"], key=f"n_{eid}", label_visibility="collapsed")
                            with c_alt:
                                pn = st.text_input("pn", value=e.get("patientName", ""), key=f"pn_{eid}", label_visibility="collapsed", placeholder="(igual que el nombre)")
                            with c2:
                                u = st.text_input("u", value=e["videoUrl"], key=f"u_{eid}", label_visibility="collapsed")
                            with c3:
                                idx = CATEGORIAS_EJ.index(e["category"]) if e["category"] in CATEGORIAS_EJ else 0
                                c = st.selectbox("c", CATEGORIAS_EJ, index=idx, key=f"c_{eid}", label_visibility="collapsed")
                            with c_comment:
                                comentario_ejercicio_actual = e.get("defaultNote", "").strip()
                                icono_estado = "✅" if comentario_ejercicio_actual else "❌"
                                with st.popover(f"📝 {icono_estado}", help="Abrir comentario asociado a este ejercicio"):
                                    st.markdown("""
                                    <div style="
                                        position:relative; background:#fffef7; border:2px solid #13765d;
                                        border-radius:20px 20px 20px 7px; padding:14px 17px 15px 17px; margin:0 0 12px 0;
                                        color:#103d33; font-size:13px; line-height:1.5; box-shadow:0 5px 15px rgba(16,61,51,.12);
                                    ">
                                        <div style="font-size:15px; font-weight:800; color:#13765d; margin-bottom:5px;">📝 Comentario del ejercicio</div>
                                        <div>Este texto aparecerá automáticamente en <strong>Notas</strong> al añadir este ejercicio a una sesión clínica o a un programa de AF.</div>
                                    </div>
                                    <div style="width:0; height:0; border-top:12px solid #13765d; border-right:12px solid transparent; margin:-12px 0 10px 18px;"></div>
                                    """, unsafe_allow_html=True)
                                    st.text_area(
                                        "Comentario", value=e.get("defaultNote", ""), key=f"default_note_{eid}",
                                        height=130, placeholder="Ej: Mantén la rodilla alineada...", label_visibility="collapsed"
                                    )
                            with c4:
                                b = st.checkbox("🗑️ Borrar", key=f"del_{eid}")
                                
                            comentario_ejercicio = st.session_state.get(f"default_note_{eid}", e.get("defaultNote", "")).strip()
                            nuevos_datos[eid] = {
                                "id": eid, "name": n, "patientName": pn,
                                "videoUrl": u, "category": c, "defaultNote": comentario_ejercicio
                            }
                            if b:
                                ids_borrar.append(eid)
                            
                st.markdown("<br>", unsafe_allow_html=True)
                
                if btn_save:
                    exercise_ids_to_delete = set(ids_borrar)
                    references = []
                    if exercise_ids_to_delete:
                        for plan in plans:
                            if any(str(eid) in exercise_ids_to_delete for eid in plan.get("exerciseIds", [])):
                                references.append(f"Sesión: {plan['title']} ({get_patient_name(plan['patientId'])})")
                        for program in programs_af:
                            used_in_program = any(
                                str(item.get("exerciseId", "")) in exercise_ids_to_delete
                                for day in program.get("daysData", [])
                                for block in day.get("blocks", [])
                                for item in block.get("exercises", [])
                            )
                            if used_in_program:
                                references.append(f"Programa AF: {program['title']} ({get_patient_name(program['patientId'])})")

                    if references:
                        st.error("No se han guardado los cambios porque uno o más ejercicios marcados para borrar siguen prescritos. Primero elimínalos de estos planes: " + "; ".join(references))
                    else:
                        lista_final = []
                        for e in exercises:
                            eid = e["id"]
                            if eid not in exercise_ids_to_delete:
                                lista_final.append(nuevos_datos.get(eid, e))
                        
                        save_exercises(lista_final, exercise_ids_to_delete)
                        st.success("¡Base de datos de ejercicios actualizada!")
                        st.rerun()

        with tab_ind:
            st.markdown(f"<h3 style='margin-top:10px;'>📌 Banco de Indicaciones Generales (Total: {len(general_instructions)})</h3>", unsafe_allow_html=True)
            st.caption("Crea aquí las indicaciones reutilizables que después podrás seleccionar en cada sesión clínica o programa de AF.")
            mensaje_flash_ind = st.session_state.pop("indicaciones_flash", None)
            if mensaje_flash_ind:
                st.success(mensaje_flash_ind)
            with st.form("form_añadir_indicacion", clear_on_submit=True):
                texto_ind = st.text_area("Nueva indicación", placeholder="Ej: Realiza los ejercicios con una técnica controlada y evita movimientos bruscos...", height=90, label_visibility="collapsed")
                if st.form_submit_button("➕ Añadir indicación", type="primary", use_container_width=True):
                    txt = texto_ind.strip()
                    if not txt:
                        st.warning("⚠️ La indicación no puede estar vacía.")
                    elif any(x["text"].strip().lower() == txt.lower() for x in general_instructions):
                        st.warning("⚠️ Esa indicación ya existe.")
                    else:
                        lista_con_nueva = general_instructions + [{"id": str(uuid.uuid4()), "text": txt}]
                        if save_general_instructions(lista_con_nueva):
                            st.session_state["indicaciones_flash"] = "¡Indicación añadida!"
                            st.rerun()
            st.write("")
            if not general_instructions:
                st.info("Todavía no has creado ninguna indicación general.")
            else:
                for idx_ind, item in enumerate(general_instructions, 1):
                    with st.container(border=True):
                        st.text_area(f"Indicación {idx_ind}", value=item["text"], key=f"ind_text_{item['id']}", height=90)
                if st.button("💾 Guardar cambios del listado", type="primary", use_container_width=True):
                    updated = []
                    seen = set()
                    valid = True
                    for item in general_instructions:
                        txt = st.session_state.get(f"ind_text_{item['id']}", item["text"]).strip()
                        if not txt or txt.lower() in seen:
                            valid = False
                            break
                        seen.add(txt.lower())
                        updated.append({"id": item["id"], "text": txt})
                    if valid:
                        if save_general_instructions(updated):
                            st.session_state["indicaciones_flash"] = "¡Listado actualizado!"
                            st.rerun()
                    else:
                        st.warning("⚠️ Hay indicaciones vacías o repetidas. Corrígelas antes de guardar.")

    elif menu_seleccion == "🩺 Sesiones":
        st.markdown("<h1>🩺 Sesiones Clínicas</h1>", unsafe_allow_html=True)
        tab_ses_act, tab_crear_ses, tab_checkins, tab_seguimiento = st.tabs(["⚙️ Sesiones Activas", "📝 Crear Nueva Sesión", "📊 Check-ins", "📈 Seguimiento Pacientes"])
        
        with tab_ses_act:
            if st.session_state.get("editing_sesion_id"):
                target_ses = next((pl for pl in plans if str(pl["id"]) == str(st.session_state.editing_sesion_id)), None)
                if target_ses:
                    modal_editar_sesion(target_ses)
                else:
                    st.session_state.editing_sesion_id = None

            search_query = st.text_input("🔍 Buscar sesión por título o nombre del paciente:")
            
            sesiones_actuales = {}
            for pl in plans:
                if pl.get("isActive", True):
                    sesiones_actuales[pl["patientId"]] = pl
            planes_filtrados = list(reversed(sesiones_actuales.values()))
            
            if search_query:
                q = search_query.lower()
                planes_filtrados = [pl for pl in planes_filtrados if q in pl["title"].lower() or q in get_patient_name(pl["patientId"]).lower()]
            
            if not planes_filtrados:
                st.info("No se encontraron sesiones.")
            else:
                for pl in planes_filtrados:
                    with st.container(border=True):
                        c_title, c_pin = st.columns([7, 3])
                        c_title.markdown(f"#### {pl['title']}")
                        c_pin.markdown(f"<div style='text-align:right;'><span style='background:#e9f6f0; color:#13765d; padding:7px 10px; border-radius:7px; font-size:12px; font-weight:bold;'>PIN: {pl['pin']}</span></div>", unsafe_allow_html=True)
                        
                        st.write(f"👤 **Paciente:** {get_patient_name(pl['patientId'])}")

                        c_date, c_edit, c_copy, c_del = st.columns([5.5, 1.2, 1.4, 1.2])
                        c_date.write(f"📅 **Inicio:** {pl.get('startDate', 'No registrada')}")
                        with c_edit:
                            if st.button("✏️ Editar", key=f"edit_btn_{pl['id']}", use_container_width=True):
                                st.session_state.editing_sesion_id = pl["id"]
                                st.session_state[f"edit_ses_{pl['id']}_ejs"] = pl["exerciseIds"].copy()
                                st.rerun()
                        with c_copy:
                            with st.popover("📋 Copiar", use_container_width=True):
                                st.caption("Copia el mensaje usando el icono de la esquina superior derecha:")
                                mensaje_wa = f"¡Hola {get_patient_name(pl['patientId'])}! 👋\n\nAquí tienes tu sesión de fisioterapia: *{pl['title']}*.\n\n📱 Pulsa en el enlace para entrar directamente:\n{APP_URL}/?pin={pl['pin']}\n\n¡A por ello!"
                                st.code(mensaje_wa, language="markdown")
                        with c_del:
                            if st.session_state.confirm_delete_session_id == pl["id"]:
                                st.warning("Se borrará la sesión y todos los reportes EVA/Borg asociados. El código de acceso dejará de funcionar.")
                                confirm_col, cancel_col = st.columns(2)
                                if confirm_col.button("Sí, borrar sesión", key=f"confirm_del_session_{pl['id']}", type="primary", use_container_width=True):
                                    plan_id = str(pl["id"])
                                    deleted_checkin_ids = {str(ch["id"]) for ch in checkins if str(ch["planId"]) == plan_id}
                                    plans = [x for x in plans if str(x["id"]) != plan_id]
                                    checkins = [ch for ch in checkins if str(ch["planId"]) != plan_id]
                                    save_checkins(checkins, deleted_checkin_ids)
                                    save_plans(plans, {plan_id})
                                    st.session_state.confirm_delete_session_id = None
                                    st.rerun()
                                if cancel_col.button("Cancelar", key=f"cancel_del_session_{pl['id']}", use_container_width=True):
                                    st.session_state.confirm_delete_session_id = None
                                    st.rerun()
                            elif st.button("🗑️ Eliminar", key=f"del_{pl['id']}", use_container_width=True):
                                st.session_state.confirm_delete_session_id = pl["id"]
                                st.rerun()

        with tab_crear_ses:
            if not patients:
                st.warning("Añade pacientes en el apartado 'Archivo' primero.")
            else:
                col_izq, col_der = st.columns([1, 1.45])

                with col_izq:
                    paciente_sel = st.selectbox("1. Paciente:", options=[p["id"] for p in patients], format_func=get_patient_name)
                    titulo_sesion = st.text_input("2. Título de la Sesión:", placeholder="Ej: Rehabilitación Rodilla...")
                
                    st.markdown("**3. Selecciona los ejercicios:**")
                
                    filt_macro_key = "filtro_macro_crear_sesion"
                    if filt_macro_key not in st.session_state or st.session_state[filt_macro_key] not in MACRO_CATEGORIAS:
                        st.session_state[filt_macro_key] = MACRO_CATEGORIAS[0]

                    if st.session_state.get(filt_macro_key, MACRO_CATEGORIAS[0]) in ("EEII", "EESS"):
                        col_fmacro, col_fsub = st.columns([1, 1])
                        filtro_macro = col_fmacro.selectbox("Filtrar por categoría:", MACRO_CATEGORIAS, key=filt_macro_key)
                        filt_sub_key = "filtro_sub_crear_sesion"
                        if filtro_macro == "EEII":
                            sub_options = ["EEII", "EEII (3FE)", "EEII (H-H)"]
                            sub_labels = {"EEII": "EEII", "EEII (3FE)": "EEII (3FE)", "EEII (H-H)": "EEII (H-H)"}
                        else:
                            sub_options = ["EESS", "EESS (empuje)", "EESS (traccion)"]
                            sub_labels = {"EESS": "EESS", "EESS (empuje)": "EESS (empuje)", "EESS (traccion)": "EESS (traccion)"}
                        if filt_sub_key not in st.session_state or st.session_state[filt_sub_key] not in sub_options:
                            st.session_state[filt_sub_key] = sub_options[0]
                        filtro_cat = col_fsub.selectbox("Filtro de ejercicios:", sub_options, format_func=lambda x: sub_labels.get(x, x), key=filt_sub_key)
                    else:
                        filtro_cat = st.selectbox("Filtrar por categoría:", MACRO_CATEGORIAS, key=filt_macro_key)
                
                    if 'orden_ejs' not in st.session_state:
                        st.session_state.orden_ejs = []
                
                    ej_options = get_filtered_exercises(filtro_cat, st.session_state.orden_ejs)
                    preparar_selector_ejercicios(ej_options, st.session_state.orden_ejs, "crear_ses_ejs_sel", "crear_ses_ejs_map")
                    multiselect_ejercicios(
                        "Buscador de ejercicios", options=list(ej_options.keys()), key="crear_ses_ejs_sel",
                        on_change=sync_ejercicios_desde_selector, args=("crear_ses_ejs_sel", "crear_ses_ejs_map", "orden_ejs"),
                        label_visibility="collapsed", placeholder="Escribe o despliega para buscar..."
                    )
                
                    opciones_ind_crear = {item["text"]: item["id"] for item in general_instructions}
                    selected_ind_crear = st.multiselect("**4. Indicaciones generales:**", options=list(opciones_ind_crear.keys()), key="crear_sesion_indicaciones", placeholder="Selecciona las indicaciones para esta sesión...")
                    selected_general_instruction_ids_crear = [opciones_ind_crear[x] for x in selected_ind_crear]

                instrucciones_dict = {}
                has_missing_videos = False

                with col_der:
                    with st.container(border=True):
                        st.markdown("**5. Configuración y Orden:**")

                        if not st.session_state.orden_ejs:
                            st.caption("Aún no has seleccionado ningún ejercicio. Los que elijas a la izquierda aparecerán aquí para configurarlos y ordenarlos.")
                        else:
                            c_th, c_sh, c_rh, c_nh, c_x1, c_x2, c_x3 = st.columns([3.0, 1.2, 1.2, 2.2, 0.7, 0.7, 0.7])
                            c_th.caption("EJERCICIO")
                            c_sh.caption("SERIES")
                            c_rh.caption("REPS")
                            c_nh.caption("NOTAS EXTRA")

                            for idx, e_id in enumerate(st.session_state.orden_ejs):
                                ej_obj = get_exercise(e_id)
                                ej_name = ej_obj['name'] if ej_obj else "Ejercicio"
                                sin_video = False

                                if ej_obj and not tiene_video_valido(ej_obj.get("videoUrl", "")):
                                    sin_video = True
                                    has_missing_videos = True
                                    ej_name += " ⚠️ (SIN VÍDEO)"

                                col_t, col_s, col_r, col_n, col_up, col_dn, col_rm = st.columns([3.0, 1.2, 1.2, 2.2, 0.7, 0.7, 0.7])

                                with col_t:
                                    color_texto = "#aa3838" if sin_video else "inherit"
                                    st.markdown(f"<div style='margin-top:4px; font-weight:bold; font-size:13px; line-height:1.25; color:{color_texto};'>{idx + 1}. {ej_name}</div>", unsafe_allow_html=True)
                                with col_s:
                                    s = st.text_input("S", key=f"ser_{e_id}", placeholder="Series", label_visibility="collapsed")
                                with col_r:
                                    r = st.text_input("R", key=f"rep_{e_id}", placeholder="Reps", label_visibility="collapsed")
                                with col_n:
                                    note_key = f"not_{e_id}"
                                    if note_key not in st.session_state:
                                        st.session_state[note_key] = (ej_obj.get("defaultNote", "") if ej_obj else "")
                                    n = st.text_input("N", key=note_key, placeholder="Notas...", label_visibility="collapsed")
                                with col_up:
                                    if st.button("⬆️", key=f"up_{e_id}"):
                                        if idx > 0:
                                            st.session_state.orden_ejs[idx-1], st.session_state.orden_ejs[idx] = st.session_state.orden_ejs[idx], st.session_state.orden_ejs[idx-1]
                                            st.rerun()
                                with col_dn:
                                    if st.button("⬇️", key=f"dn_{e_id}"):
                                        if idx < len(st.session_state.orden_ejs) - 1:
                                            st.session_state.orden_ejs[idx+1], st.session_state.orden_ejs[idx] = st.session_state.orden_ejs[idx], st.session_state.orden_ejs[idx+1]
                                            st.rerun()
                                with col_rm:
                                    if st.button("❌", key=f"rm_{e_id}", help="Quitar este ejercicio de la sesión"):
                                        st.session_state.orden_ejs = [x for x in st.session_state.orden_ejs if x != e_id]
                                        st.rerun()

                                instrucciones_dict[e_id] = {"series": s, "reps": r, "notes": n}

                st.write("")
                if has_missing_videos:
                    st.warning("⚠️ Atención: Hay ejercicios en la lista marcados en rojo que no tienen vídeo asignado en la base de datos. El paciente no tendrá enlace al vídeo para estos ejercicios.")

                if st.button("💾 Generar Sesión", type="primary"):
                    if not titulo_sesion.strip():
                        st.warning("⚠️ Faltan campos por rellenar: Por favor, introduce un título para la sesión.")
                    elif not st.session_state.orden_ejs:
                        st.warning("⚠️ Faltan campos por rellenar: Debes seleccionar al menos un ejercicio.")
                    else:
                        nuevo_pin = generate_unique_access_code()
                        for existing_plan in plans:
                            if str(existing_plan["patientId"]) == str(paciente_sel):
                                existing_plan["isActive"] = False
                        plans.append({
                            "id": str(uuid.uuid4()), "patientId": paciente_sel, "title": titulo_sesion,
                            "exerciseIds": st.session_state.orden_ejs, "exerciseInstructions": instrucciones_dict,
                            "generalInstructionIds": selected_general_instruction_ids_crear,
                            "pin": nuevo_pin, "startDate": datetime.date.today().strftime("%d/%m/%Y"), "isActive": True
                        })
                        save_plans(plans)
                        st.session_state.orden_ejs = []
                        st.success("¡Sesión guardada!")
                        
                        nombre_paciente = get_patient_name(paciente_sel)
                        mensaje_whatsapp = f"¡Hola {nombre_paciente}! 👋\n\nAquí tienes tu nueva sesión de fisioterapia: *{titulo_sesion}*.\n\n📱 Pulsa en el enlace para entrar directamente:\n{APP_URL}/?pin={nuevo_pin}\n\n¡A por ello!"
                        st.info("Copia el mensaje a continuación para enviarlo por WhatsApp:")
                        st.code(mensaje_whatsapp, language="markdown")

        with tab_checkins:
            st.markdown("<h3 style='margin-top:10px;'>Reportes de Carga de Pacientes</h3>", unsafe_allow_html=True)
            if not checkins:
                st.info("Aún no hay reportes registrados por pacientes para sus sesiones.")
            else:
                for plan in reversed(plans):
                    c_plan = checkins_by_plan.get(str(plan["id"]), [])
                    if c_plan:
                        with st.expander(f"📁 {get_patient_name(plan['patientId'])} - {plan['title']}"):
                            for ch in reversed(c_plan):
                                st.markdown(f"**📅 {ch['date']}**")
                                st.markdown(f"**EVA:** {ch['eva']} / 10 | **Borg:** {ch['borg']} / 10")
                                st.markdown(f"*{ch['comment']}*")
                                st.divider()
                                
        with tab_seguimiento:
            st.markdown("<h3 style='margin-top:10px;'>📈 Evolución Clínica del Paciente</h3>", unsafe_allow_html=True)
            if not patients:
                st.warning("Añade pacientes en el apartado 'Archivo' primero.")
            else:
                paciente_sel_seg = st.selectbox(
                    "🔍 Buscar Paciente:", 
                    options=[p["id"] for p in patients], 
                    format_func=get_patient_name, 
                    key="search_pac_seg"
                )
                
                paciente_obj_seg = next((pp for pp in patients if str(pp["id"]) == str(paciente_sel_seg)), None)
                tiene_sesiones_clinicas_seg = any(str(pl["patientId"]) == str(paciente_sel_seg) for pl in plans)

                if paciente_obj_seg and tiene_sesiones_clinicas_seg:
                    res_semaforo = calcular_semaforo_paciente(paciente_obj_seg, plans, checkins)
                    motivos_str = " · ".join(res_semaforo["motivos"]) if res_semaforo["motivos"] else "Sin incidencias detectadas."
                    st.markdown(f"""
                    <div style='background:{res_semaforo["bg_color"]}; border:1px solid {res_semaforo["text_color"]}; border-radius:12px; padding:16px 20px; margin:12px 0 22px 0;'>
                        <div style='font-size:17px; font-weight:800; color:{res_semaforo["text_color"]};'>{res_semaforo["icono"]} Adherencia: {res_semaforo["estado"].capitalize()}</div>
                        <div style='font-size:13px; color:{res_semaforo["text_color"]}; margin-top:6px;'>{motivos_str}</div>
                    </div>
                    """, unsafe_allow_html=True)
                
                planes_paciente = [p["id"] for p in plans if str(p["patientId"]) == str(paciente_sel_seg)]
                checkins_paciente = [c for c in checkins if str(c["planId"]) in planes_paciente]
                
                if not checkins_paciente:
                    st.info("Este paciente aún no ha registrado ningún reporte en sus sesiones.")
                else:
                    df_checkins = pd.DataFrame(checkins_paciente)
                    df_checkins['date_obj'] = pd.to_datetime(df_checkins['date'], format="%Y-%m-%d %H:%M", errors='coerce')
                    df_checkins = df_checkins.sort_values(by='date_obj')
                    
                    df_checkins['eva'] = pd.to_numeric(df_checkins['eva'], errors='coerce').fillna(0)
                    df_checkins['borg'] = pd.to_numeric(df_checkins['borg'], errors='coerce').fillna(0)
                    
                    df_checkins['Fecha_Corta'] = df_checkins['date_obj'].dt.strftime('%d/%m/%Y')
                    df_checkins['Fecha_Larga'] = df_checkins['date_obj'].dt.strftime('%d/%m/%Y %H:%M')
                    
                    st.markdown("#### 📊 Gráfica de Dolor y Fatiga")
                    
                    df_melted = df_checkins[['Fecha_Corta', 'eva', 'borg']].copy()
                    df_melted = df_melted.rename(columns={'eva': 'Dolor (EVA)', 'borg': 'Fatiga (Borg)'})
                    df_melted = df_melted.melt('Fecha_Corta', var_name='Métrica', value_name='Puntuación')
                    
                    grafica = alt.Chart(df_melted).mark_line(point=True).encode(
                        x=alt.X('Fecha_Corta:N', title='Fecha', sort=None, axis=alt.Axis(labelAngle=0)),
                        y=alt.Y('Puntuación:Q', scale=alt.Scale(domain=[0, 10]), title='Escala (0-10)'),
                        color=alt.Color('Métrica:N', scale=alt.Scale(
                            domain=['Dolor (EVA)', 'Fatiga (Borg)'], 
                            range=["#aa3838", "#13765d"]
                        ))
                    ).properties(height=350)
                    
                    st.altair_chart(grafica, use_container_width=True)
                    
                    st.markdown("#### 💬 Historial de Comentarios")
                    df_comments = df_checkins[['Fecha_Larga', 'eva', 'borg', 'comment']].copy()
                    df_comments = df_comments.rename(columns={'Fecha_Larga': 'Fecha', 'eva': 'EVA', 'borg': 'Borg', 'comment': 'Comentario'})
                    st.dataframe(df_comments, use_container_width=True, hide_index=True)

    elif menu_seleccion == "🏋️ Programas de AF":
        st.markdown("<h1>🏋️ Programas de Actividad Física</h1>", unsafe_allow_html=True)
        tab_gest_af, tab_crear_af = tabs = st.tabs(["⚙️ Programas Activos", "📝 Crear Nuevo Programa AF"])
        
        with tab_gest_af:
            if st.session_state.get("editing_program_id"):
                target_pr = next((pr for pr in programs_af if str(pr["id"]) == str(st.session_state.editing_program_id)), None)
                if target_pr:
                    modal_editar_programa(target_pr)
                else:
                    st.session_state.editing_program_id = None

            search_query_af = st.text_input("🔍 Buscar programa por título o nombre del paciente:")
            progs_filtrados = list(reversed(programs_af))
            
            if search_query_af:
                q_af = search_query_af.lower()
                progs_filtrados = [pr for pr in progs_filtrados if q_af in pr["title"].lower() or q_af in get_patient_name(pr["patientId"]).lower()]

            if not progs_filtrados:
                st.info("No hay programas de AF que coincidan con la búsqueda.")
            else:
                for pr in progs_filtrados:
                    with st.container(border=True):
                        c_title, c_pin = st.columns([7, 3])
                        c_title.markdown(f"#### {pr['title']}")
                        c_pin.markdown(f"<div style='text-align:right;'><span style='background:#e9f6f0; color:#13765d; padding:7px 10px; border-radius:7px; font-size:12px; font-weight:bold;'>PIN: {pr['pin']}</span></div>", unsafe_allow_html=True)
                        
                        c_pac, c_freq = st.columns([1, 1])
                        c_pac.write(f"👤 **Paciente:** {get_patient_name(pr['patientId'])}")
                        c_freq.markdown(f"<div style='text-align:right;'>⏱️ **{pr['frequency']} | {pr['duration']}**</div>", unsafe_allow_html=True)
                        
                        c_date, c_edit, c_copy, c_del = st.columns([5.5, 1.2, 1.4, 1.2])
                        c_date.write(f"📅 **Inicio:** {pr.get('startDate', 'No registrada')}")
                        with c_edit:
                            if st.button("✏️ Editar", key=f"edit_btn_af_{pr['id']}", use_container_width=True):
                                pr_id = pr["id"]
                                st.session_state.editing_program_id = pr_id
                                st.session_state[f"edit_af_{pr_id}_dias"] = max(1, len(pr["daysData"]))
                                for d_idx, day in enumerate(pr["daysData"]):
                                    st.session_state[f"edit_af_{pr_id}_b_{d_idx}"] = max(1, len(day.get("blocks", [])))
                                    for b_idx, block in enumerate(day.get("blocks", [])):
                                        st.session_state[f"edit_af_{pr_id}_ejs_{d_idx}_{b_idx}"] = [e["exerciseId"] for e in block.get("exercises", [])]
                                st.rerun()
                        with c_copy:
                            with st.popover("📋 Copiar", use_container_width=True):
                                st.caption("Copia el mensaje usando el icono de la esquina superior derecha:")
                                mensaje_wa_gen = f"¡Hola {get_patient_name(pr['patientId'])}! 👋\n\nAquí tienes tu programa de entrenamiento: *{pr['title']}*.\n\n📱 Pulsa en el enlace para entrar directamente:\n{APP_URL}/?pin={pr['pin']}\n\n¡A entrenar!"
                                st.code(mensaje_wa_gen, language="markdown")
                        with c_del:
                            if st.session_state.confirm_delete_program_id == pr["id"]:
                                st.warning("Se borrará definitivamente este programa y su código de acceso dejará de funcionar.")
                                confirm_col, cancel_col = st.columns(2)
                                if confirm_col.button("Sí, borrar programa", key=f"confirm_del_program_{pr['id']}", type="primary", use_container_width=True):
                                    program_id = str(pr["id"])
                                    programs_af = [x for x in programs_af if str(x["id"]) != program_id]
                                    save_programs_af(programs_af, {program_id})
                                    st.session_state.confirm_delete_program_id = None
                                    st.rerun()
                                if cancel_col.button("Cancelar", key=f"cancel_del_program_{pr['id']}", use_container_width=True):
                                    st.session_state.confirm_delete_program_id = None
                                    st.rerun()
                            elif st.button("🗑️ Eliminar", key=f"del_af_{pr['id']}", use_container_width=True):
                                st.session_state.confirm_delete_program_id = pr["id"]
                                st.rerun()

        with tab_crear_af:
            if not patients:
                st.warning("Añade pacientes en el apartado 'Archivo' primero.")
            else:
                if "prio_dict" not in st.session_state:
                    st.session_state.prio_dict = {}
                    
                def _save_prio(k):
                    st.session_state.prio_dict[k] = st.session_state[k]

                st.markdown("### 📝 Diseñador de Programa Semanal de AF")
                
                col_p, col_t = st.columns([1, 2])
                af_paciente = col_p.selectbox("1. Paciente:", options=[p["id"] for p in patients], format_func=get_patient_name, key="af_pac")
                af_titulo = col_t.text_input("2. Título del programa:", placeholder="Ej: Trabajo de fuerza ANA")
                
                col_f, col_d = st.columns(2)
                
                c_f1, c_f2 = col_f.columns([0.75, 0.25])
                af_frecuencia = c_f1.text_input("3. Frecuencia semanal:", placeholder="Ej: 3 o 3-4")
                c_f2.markdown("<div style='margin-top: 35px; color: #64756e; font-size: 15px;'>días/semana</div>", unsafe_allow_html=True)
                
                c_d1, c_d2 = col_d.columns([0.75, 0.25])
                af_duracion = c_d1.text_input("4. Duración por sesión:", placeholder="Ej: 20-30")
                c_d2.markdown("<div style='margin-top: 35px; color: #64756e; font-size: 15px;'>minutos/día</div>", unsafe_allow_html=True)
                
                opciones_ind_af_crear = {item["text"]: item["id"] for item in general_instructions}
                selected_ind_af_crear = st.multiselect("**5. Indicaciones generales:**", options=list(opciones_ind_af_crear.keys()), key="crear_af_indicaciones", placeholder="Selecciona las indicaciones para este programa...")
                selected_general_instruction_ids_af_crear = [opciones_ind_af_crear[x] for x in selected_ind_af_crear]

                af_nota_gen = st.text_input("6. Nota general explicativa:", value="*Los ejercicios con estrella ⭐ son los más recomendados para ti de cada bloque.")
                
                st.divider()
                st.markdown("### 📅 Días y Bloques de Ejercicios")
                
                if 'num_dias' not in st.session_state:
                    st.session_state.num_dias = 1
                
                col_btn_d1, col_btn_d2 = st.columns(2)
                if col_btn_d1.button("➕ Añadir Día al Plan"):
                    st.session_state.num_dias += 1
                    st.rerun()
                if col_btn_d2.button("➖ Quitar Último Día") and st.session_state.num_dias > 1:
                    st.session_state.num_dias -= 1
                    st.rerun()

                dias_construidos = []
                falta_algun_video_af = False

                if "af_block_clipboard" not in st.session_state:
                    st.session_state.af_block_clipboard = None

                for d_idx in range(st.session_state.num_dias):
                    st.markdown(f"<div style='background:#f6f8f6; padding:15px; border-radius:12px; border:1px solid #dce7e2; margin-top:15px;'><h4 style='color:#13765d !important; margin:0;'>DÍA {d_idx + 1}</h4></div>", unsafe_allow_html=True)
                    
                    d_titulo = st.text_input(f"Título del Día {d_idx + 1}:", placeholder=f"Ej: Día {d_idx + 1}: extremidad superior", key=f"dtit_{d_idx}")
                    
                    key_num_bloques = f"num_bloques_d_{d_idx}"
                    if key_num_bloques not in st.session_state:
                        st.session_state[key_num_bloques] = 1

                    cb1, cb2, cb3 = st.columns(3)
                    if cb1.button(f"➕ Añadir Bloque al Día {d_idx + 1}", key=f"addb_{d_idx}"):
                        st.session_state[key_num_bloques] += 1
                        st.rerun()
                    if cb2.button(f"➖ Quitar Bloque al Día {d_idx + 1}", key=f"delb_{d_idx}") and st.session_state[key_num_bloques] > 1:
                        st.session_state[key_num_bloques] -= 1
                        st.rerun()

                    pegar_bloque = cb3.button(
                        "📥 Pegar bloque copiado",
                        key=f"pasteb_{d_idx}",
                        disabled=st.session_state.af_block_clipboard is None,
                        help="Añade al final de este día una copia exacta del último bloque que hayas copiado."
                    )
                    if pegar_bloque and st.session_state.af_block_clipboard is not None:
                        nuevo_b_idx = st.session_state[key_num_bloques]
                        cb = st.session_state.af_block_clipboard
                        
                        st.session_state[f"bcat_{d_idx}_{nuevo_b_idx}"] = cb.get("bcat", MACRO_CATEGORIAS[0])
                        pasted_bsub = cb.get("bsub", "")
                        if cb.get("bcat", MACRO_CATEGORIAS[0]) == "EEII" and pasted_bsub not in ("EEII", "EEII (3FE)", "EEII (H-H)"):
                            pasted_bsub = "EEII"
                        elif cb.get("bcat", MACRO_CATEGORIAS[0]) == "EESS" and pasted_bsub not in ("EESS", "EESS (empuje)", "EESS (traccion)"):
                            pasted_bsub = "EESS"
                        st.session_state[f"bsub_{d_idx}_{nuevo_b_idx}"] = pasted_bsub
                        st.session_state[f"breg_{d_idx}_{nuevo_b_idx}"] = cb.get("breg", "")
                        st.session_state[f"bejs_{d_idx}_{nuevo_b_idx}"] = deepcopy(cb.get("bejs", []))
                        st.session_state[f"orden_af_{d_idx}_{nuevo_b_idx}"] = deepcopy(cb.get("orden_af", []))
                        
                        for eid, data in cb.get("exercises_data", {}).items():
                            st.session_state[f"saf_{d_idx}_{nuevo_b_idx}_{eid}"] = data.get("saf", "")
                            st.session_state[f"raf_{d_idx}_{nuevo_b_idx}_{eid}"] = data.get("raf", "")
                            st.session_state[f"naf_{d_idx}_{nuevo_b_idx}_{eid}"] = data.get("naf", "")
                            st.session_state[f"prio_{d_idx}_{nuevo_b_idx}_{eid}"] = data.get("prio", False)
                            st.session_state.prio_dict[f"prio_{d_idx}_{nuevo_b_idx}_{eid}"] = data.get("prio", False)
                            
                        st.session_state[key_num_bloques] += 1
                        st.rerun()

                    bloques_dia = []

                    for b_idx in range(st.session_state[key_num_bloques]):
                        with st.container(border=True):
                            col_block_title, col_block_copy = st.columns([4, 1])
                            with col_block_title:
                                st.markdown(f"**Bloque {b_idx + 1}**")
                            
                            col_izq_b, col_der_b = st.columns([1, 1.8])

                            with col_izq_b:
                                if st.session_state.get(f"bcat_{d_idx}_{b_idx}", MACRO_CATEGORIAS[0]) in ("EEII", "EESS"):
                                    col_bcat, col_bsub = st.columns([1, 1])
                                    b_cat = col_bcat.selectbox("Categoría del bloque:", MACRO_CATEGORIAS, key=f"bcat_{d_idx}_{b_idx}")
                                    sub_key = f"bsub_{d_idx}_{b_idx}"
                                    if b_cat == "EEII":
                                        sub_options = ["EEII", "EEII (3FE)", "EEII (H-H)"]
                                        sub_labels = {"EEII": "EEII", "EEII (3FE)": "EEII (3FE)", "EEII (H-H)": "EEII (H-H)"}
                                        if sub_key not in st.session_state:
                                            st.session_state[sub_key] = sub_options[0]
                                        elif st.session_state[sub_key] not in sub_options:
                                            st.session_state[sub_key] = sub_options[0]
                                        b_sub = col_bsub.selectbox("Filtro de ejercicios (EEII):", sub_options, format_func=lambda x: sub_labels.get(x, x), key=sub_key)
                                    else:
                                        sub_options = ["EESS", "EESS (empuje)", "EESS (traccion)"]
                                        sub_labels = {"EESS": "EESS", "EESS (empuje)": "EESS (empuje)", "EESS (traccion)": "EESS (traccion)"}
                                        if sub_key not in st.session_state:
                                            st.session_state[sub_key] = sub_options[0]
                                        elif st.session_state[sub_key] not in sub_options:
                                            st.session_state[sub_key] = sub_options[0]
                                        b_sub = col_bsub.selectbox("Filtro de ejercicios (EESS):", sub_options, format_func=lambda x: sub_labels.get(x, x), key=sub_key)
                                else:
                                    b_cat = st.selectbox("Categoría del bloque:", MACRO_CATEGORIAS, key=f"bcat_{d_idx}_{b_idx}")
                                    b_sub = b_cat

                                b_regla = st.text_input("Regla / Indicación (opcional):", placeholder="Ej: (elegir 3)", key=f"breg_{d_idx}_{b_idx}")

                                b_nombre_completo = f"{b_cat} {b_regla}".strip()

                                key_order_af = f"orden_af_{d_idx}_{b_idx}"
                                if key_order_af not in st.session_state:
                                    st.session_state[key_order_af] = []

                                ej_options_block = get_filtered_exercises(b_sub, st.session_state[key_order_af])
                                preparar_selector_ejercicios(ej_options_block, st.session_state[key_order_af], f"bejs_{d_idx}_{b_idx}", f"bejs_map_{d_idx}_{b_idx}")
                                multiselect_ejercicios(
                                    f"Ejercicios de {b_cat}:",
                                    options=list(ej_options_block.keys()),
                                    key=f"bejs_{d_idx}_{b_idx}",
                                    on_change=sync_ejercicios_desde_selector,
                                    args=(f"bejs_{d_idx}_{b_idx}", f"bejs_map_{d_idx}_{b_idx}", key_order_af),
                                    placeholder="Selecciona ejercicios..."
                                )

                            with col_block_copy:
                                if st.button(
                                    "📋 Copiar",
                                    key=f"copyb_{d_idx}_{b_idx}",
                                    use_container_width=True,
                                    help="Copia este bloque completo para poder pegarlo en otro día."
                                ):
                                    cb_orden = deepcopy(st.session_state.get(f"orden_af_{d_idx}_{b_idx}", []))
                                    cb_ex_data = {}
                                    for copied_eid in cb_orden:
                                        cb_ex_data[copied_eid] = {
                                            "saf": st.session_state.get(f"saf_{d_idx}_{b_idx}_{copied_eid}", ""),
                                            "raf": st.session_state.get(f"raf_{d_idx}_{b_idx}_{copied_eid}", ""),
                                            "naf": st.session_state.get(f"naf_{d_idx}_{b_idx}_{copied_eid}", ""),
                                            "prio": st.session_state.get(f"prio_{d_idx}_{b_idx}_{copied_eid}", False)
                                        }

                                    st.session_state.af_block_clipboard = {
                                        "bcat": st.session_state.get(f"bcat_{d_idx}_{b_idx}", MACRO_CATEGORIAS[0]),
                                        "bsub": st.session_state.get(f"bsub_{d_idx}_{b_idx}", ""),
                                        "breg": st.session_state.get(f"breg_{d_idx}_{b_idx}", ""),
                                        "bejs": deepcopy(st.session_state.get(f"bejs_{d_idx}_{b_idx}", [])),
                                        "orden_af": cb_orden,
                                        "exercises_data": cb_ex_data
                                    }
                                    st.toast(f"✅ Bloque {b_idx + 1} copiado. Ya puedes pegarlo en otro día.", icon="📋")

                            ejs_bloque_info = []
                            with col_der_b:
                                if not st.session_state[key_order_af]:
                                    st.caption("Aún no hay ejercicios en este bloque. Los que elijas a la izquierda aparecerán aquí para configurarlos y ordenarlos.")
                                else:
                                    st.caption("Ordena y configura los ejercicios con sus series y repeticiones:")
                                    for idx_e, eid in enumerate(st.session_state[key_order_af]):
                                        ej_obj = get_exercise(eid)
                                        ename = ej_obj['name'] if ej_obj else "Ejercicio"
                                        sin_video_af = False

                                        if ej_obj and not tiene_video_valido(ej_obj.get("videoUrl", "")):
                                            sin_video_af = True
                                            falta_algun_video_af = True
                                            ename += " ⚠️ (SIN VÍDEO)"

                                        col_e_name, col_s, col_r, col_n, col_e_prio, col_e_up, col_e_dn, col_e_rm = st.columns([2.6, 1.0, 1.0, 1.9, 1.4, 0.65, 0.65, 0.65])
                                        with col_e_name:
                                            color_t = "#aa3838" if sin_video_af else "inherit"
                                            st.markdown(f"<div style='margin-top:4px; font-weight:bold; font-size:13px; line-height:1.25; color:{color_t};'>{idx_e + 1}. {ename}</div>", unsafe_allow_html=True)
                                        with col_s:
                                            s = st.text_input("S", key=f"saf_{d_idx}_{b_idx}_{eid}", placeholder="Ser", label_visibility="collapsed")
                                        with col_r:
                                            r = st.text_input("R", key=f"raf_{d_idx}_{b_idx}_{eid}", placeholder="Rep", label_visibility="collapsed")
                                        with col_n:
                                            note_key_af = f"naf_{d_idx}_{b_idx}_{eid}"
                                            if note_key_af not in st.session_state:
                                                st.session_state[note_key_af] = (ej_obj.get("defaultNote", "") if ej_obj else "")
                                            n = st.text_input("N", key=note_key_af, placeholder="Nota", label_visibility="collapsed")
                                        with col_e_prio:
                                            prio_key = f"prio_{d_idx}_{b_idx}_{eid}"
                                            if prio_key not in st.session_state:
                                                st.session_state[prio_key] = st.session_state.prio_dict.get(prio_key, False)
                                            es_prio = st.checkbox("⭐ Prio", key=prio_key, on_change=_save_prio, args=(prio_key,))
                                        with col_e_up:
                                            if st.button("⬆️", key=f"up_{d_idx}_{b_idx}_{eid}"):
                                                if idx_e > 0:
                                                    st.session_state[key_order_af][idx_e-1], st.session_state[key_order_af][idx_e] = st.session_state[key_order_af][idx_e], st.session_state[key_order_af][idx_e-1]
                                                    st.rerun()
                                        with col_e_dn:
                                            if st.button("⬇️", key=f"dn_{d_idx}_{b_idx}_{eid}"):
                                                if idx_e < len(st.session_state[key_order_af]) - 1:
                                                    st.session_state[key_order_af][idx_e+1], st.session_state[key_order_af][idx_e] = st.session_state[key_order_af][idx_e+1], st.session_state[key_order_af][idx_e]
                                                    st.rerun()
                                        with col_e_rm:
                                            if st.button("❌", key=f"rm_{d_idx}_{b_idx}_{eid}", help="Quitar este ejercicio del bloque"):
                                                st.session_state[key_order_af] = [x for x in st.session_state[key_order_af] if x != eid]
                                                st.rerun()

                                        ejs_bloque_info.append({"exerciseId": eid, "isPriority": es_prio, "series": s, "reps": r, "notes": n})

                            bloques_dia.append({
                                "blockTitle": b_nombre_completo,
                                "blockCategory": b_cat,
                                "blockRule": b_regla,
                                "exercises": ejs_bloque_info
                            })

                    dias_construidos.append({
                        "dayTitle": d_titulo,
                        "blocks": bloques_dia
                    })

                st.divider()
                
                if falta_algun_video_af:
                    st.warning("⚠️ Atención: Hay ejercicios marcados en rojo que no tienen vídeo de YouTube asignado. El paciente verá el nombre del ejercicio pero no tendrá enlace al vídeo.")
                    
                if st.button("💾 Guardar y Crear Programa de AF", type="primary", use_container_width=True):
                    if not af_titulo.strip() or not af_frecuencia.strip() or not af_duracion.strip():
                        st.warning("⚠️ Faltan campos por rellenar: Asegúrate de completar el título del programa, la frecuencia y la duración.")
                    else:
                        faltan_titulos_dias = any(not d["dayTitle"].strip() for d in dias_construidos)
                        if faltan_titulos_dias:
                            st.warning("⚠️ Faltan campos por rellenar: Comprueba que todos los Días creados tengan un 'Título del Día'.")
                        else:
                            nuevo_pin_af = generate_unique_access_code()
                            frecuencia_guardar = f"{af_frecuencia.strip()} días/semana" if af_frecuencia.strip() else ""
                            duracion_guardar = f"{af_duracion.strip()} minutos/día" if af_duracion.strip() else ""
                            
                            programs_af.append({
                                "id": str(uuid.uuid4()),
                                "patientId": af_paciente,
                                "title": af_titulo,
                                "frequency": frecuencia_guardar,
                                "duration": duracion_guardar,
                                "generalInstructionIds": selected_general_instruction_ids_af_crear,
                                "generalNote": af_nota_gen,
                                "pin": nuevo_pin_af,
                                "startDate": datetime.date.today().strftime("%d/%m/%Y"),
                                "daysData": dias_construidos
                            })
                            save_programs_af(programs_af)
                            st.session_state.prio_dict = {} 
                            st.success("¡Programa de AF creado con éxito!")
                            
                            nombre_p = get_patient_name(af_paciente)
                            mensaje_wa_gen = f"¡Hola {nombre_p}! 👋\n\nAquí tienes tu programa de entrenamiento: *{af_titulo}*.\n\n📱 Pulsa en el enlace para entrar directamente:\n{APP_URL}/?pin={nuevo_pin_af}\n\n¡A por todas!"
                            st.info("Copia el mensaje para mandarlo por WhatsApp:")
                            st.code(mensaje_wa_gen, language="markdown")

# =============================================================
# MÓDULO 2: PORTAL DEL PACIENTE / FORMULARIO LOGIN
# =============================================================
else:
    def get_youtube_embed_url(url):
        try:
            raw_url = str(url).strip()
            if not raw_url:
                return None

            normalized_url = raw_url if raw_url.lower().startswith(("http://", "https://")) else f"https://{raw_url}"
            parsed = urlparse(normalized_url)
            host = parsed.netloc.lower().split(":")[0]
            path_parts = [part for part in parsed.path.split("/") if part]
            video_id = None

            if host in {"youtube.com", "www.youtube.com", "m.youtube.com"} and parsed.path == "/watch":
                video_id = parse_qs(parsed.query).get("v", [None])[0]
            elif host in {"youtu.be", "www.youtu.be"} and path_parts:
                video_id = path_parts[0]
            elif host in {"youtube.com", "www.youtube.com", "m.youtube.com"} and len(path_parts) >= 2 and path_parts[0].lower() == "shorts":
                video_id = path_parts[1]
            elif host in {"youtube.com", "www.youtube.com", "m.youtube.com"} and len(path_parts) >= 2 and path_parts[0].lower() == "embed":
                video_id = path_parts[1]

            if not video_id:
                return None

            video_id = video_id.strip().split("?")[0].split("&")[0]
            if not video_id:
                return None

            return f"https://www.youtube-nocookie.com/embed/{video_id}?rel=0&modestbranding=1&playsinline=1"
        except Exception:
            return None

    @st.dialog("🎥 Reproductor de Vídeo", width="large")
    def modal_ver_video(url, nombre):
        st.markdown(f"<h3 style='text-align:center; color:var(--dark); margin-bottom: 20px;'>{nombre}</h3>", unsafe_allow_html=True)
        video_url = str(url or "").strip()
        youtube_embed = get_youtube_embed_url(video_url)

        if youtube_embed:
            components.iframe(youtube_embed, height=500, scrolling=False)
        elif video_url.lower().startswith(("http://", "https://")):
            st.video(video_url)
        else:
            st.error("⚠️ El ejercicio no tiene un enlace de vídeo válido.")

    if not st.session_state.logged_pin and not st.session_state.admin_mode and not login_is_temporarily_locked():
        try:
            qp_pin_raw = st.query_params.get("pin", "")
        except Exception:
            qp_pin_raw = st.experimental_get_query_params().get("pin", [""])[0]

        if qp_pin_raw:
            val_pin_auto = normalize_access_code(extract_pin_from_input(qp_pin_raw))
            session_match_auto = next((p for p in plans if p.get("isActive", True) and access_code_matches(val_pin_auto, p.get("pin", ""))), None)
            program_match_auto = next((pr for pr in programs_af if access_code_matches(val_pin_auto, pr.get("pin", ""))), None)
            if session_match_auto or program_match_auto:
                reset_login_attempts()
                st.session_state.logged_pin = val_pin_auto
                st.rerun()

    if not st.session_state.logged_pin:
        st.markdown("<div style='text-align:center; margin-top:40px;'><h1 style='font-size:27px;'>🏋️ Acceso a tu Sesión o Programa</h1><p style='color:#64756e;'>Introduce tu código de acceso</p></div>", unsafe_allow_html=True)
        
        col1, col2, col3 = st.columns([1, 2, 1])
        with col2:
            with st.form("login_form", clear_on_submit=False):
                pin_input = st.text_input("Código de acceso", type="password", label_visibility="hidden", placeholder="Ej: A7K9Q2M4NP")
                btn_login = st.form_submit_button("🔑 Acceder a mi sesión", type="primary", use_container_width=True)
                
                if login_is_temporarily_locked():
                    remaining = st.session_state.login_locked_until - datetime.datetime.now()
                    minutes = max(1, int(remaining.total_seconds() // 60) + 1)
                    st.error(f"Por seguridad, espera aproximadamente {minutes} minuto(s) antes de volver a intentarlo.")
                elif btn_login and pin_input:
                    val_pin = normalize_access_code(extract_pin_from_input(pin_input))
                    admin_access_code = get_admin_access_code()
                    session_match = next((p for p in plans if p.get("isActive", True) and access_code_matches(val_pin, p.get("pin", ""))), None)
                    program_match = next((pr for pr in programs_af if access_code_matches(val_pin, pr.get("pin", ""))), None)

                    if admin_access_code and access_code_matches(val_pin, admin_access_code):
                        reset_login_attempts()
                        st.session_state.admin_mode = True
                        st.rerun()
                    elif session_match or program_match:
                        reset_login_attempts()
                        st.session_state.logged_pin = val_pin
                        st.rerun()
                    else:
                        register_failed_login()
                        remaining_attempts = max(0, MAX_LOGIN_ATTEMPTS - st.session_state.failed_login_attempts)
                        if login_is_temporarily_locked():
                            st.error("Demasiados intentos. El acceso se ha bloqueado temporalmente por seguridad.")
                        else:
                            st.error(f"Código incorrecto o no disponible. Te quedan {remaining_attempts} intento(s).")

    else:
        pin_ingresado = st.session_state.logged_pin
        
        sesion_encontrada = next((p for p in plans if p.get("isActive", True) and access_code_matches(pin_ingresado, p.get("pin", ""))), None)
        programa_af_encontrado = next((pr for pr in programs_af if access_code_matches(pin_ingresado, pr.get("pin", ""))), None)
        
        col_exit1, col_exit2 = st.columns([4, 1])
        with col_exit2:
            if st.button("🚪 Cambiar código", key="exit_pin_btn"):
                st.session_state.logged_pin = None
                st.query_params.clear()
                st.rerun()

        if programa_af_encontrado:
            pr = programa_af_encontrado
            banner_af = f"""
            <div style='background:#e9f6f0; border: 1px solid #dce7e2; border-radius:16px; padding:25px; margin: 10px 0px 25px 0px; text-align:center;'>
                <span style='color:#13765d; font-size:13px; font-weight:700; text-transform:uppercase; letter-spacing:1px;'>PROGRAMA DE ENTRENAMIENTO</span>
                <h2 style='color:#103d33 !important; font-size:28px; font-weight:800; margin:10px 0px 5px 0px;'>{pr['title']}</h2>
                <p style='color:#64756e; font-size:14px; margin:0;'>⏱️ {pr['frequency']} | {pr['duration']}</p>
            </div>
            """
            st.markdown(banner_af, unsafe_allow_html=True)
            render_general_instructions_box(pr.get("generalInstructionIds", []))
            
            if pr['generalNote']:
                st.info(f"💡 {pr['generalNote']}")

            for d_idx, day in enumerate(pr['daysData'], start=1):
                dia_titulo_mostrado = f"Día {d_idx}: {day['dayTitle']}" if day.get('dayTitle', '').strip() else f"Día {d_idx}"
                st.markdown(f"<div style='background:#103d33; color:white; padding:12px 18px; border-radius:10px; font-weight:bold; font-size:18px; margin-top:25px; margin-bottom:15px;'>{dia_titulo_mostrado}</div>", unsafe_allow_html=True)
                
                for block in day['blocks']:
                    b_cat = block.get('blockCategory')
                    b_rule = block.get('blockRule')
                    
                    if b_cat is not None:
                        if b_rule:
                            b_regla_limpia = b_rule.replace("(", "").replace(")", "").strip()
                            html_titulo = f"<h4 style='color:#13765d !important; margin: 15px 0 10px 0;'>📌 <span style='font-weight:800;'>{b_cat}</span> <span style='font-weight:400; background-color: #ffeb3b; color: #103d33; padding: 2px 6px; border-radius: 4px; margin-left: 5px;'>({b_regla_limpia})</span></h4>"
                        else:
                            html_titulo = f"<h4 style='color:#13765d !important; margin: 15px 0 10px 0;'>📌 <span style='font-weight:800;'>{b_cat}</span></h4>"
                    else:
                        html_titulo = f"<h4 style='color:#13765d !important; margin: 15px 0 10px 0;'>📌 <span style='font-weight:800;'>{block['blockTitle']}</span></h4>"
                    
                    st.markdown(html_titulo, unsafe_allow_html=True)
                    
                    for idx, item in enumerate(block['exercises'], start=1):
                        ex_data = get_exercise(item['exerciseId'])
                        if ex_data:
                            series = item.get("series", "-")
                            reps = item.get("reps", "-")
                            notes = item.get("notes", "")
                            
                            prio_badge = "⭐ " if item.get('isPriority') else ""
                            notas_str = f" 📝 {escape(str(notes))}" if notes else ""
                            vid_url = ex_data.get('videoUrl', '').strip()
                            nombre_mostrado = nombre_para_paciente(ex_data)
                            
                            with st.container(border=True):
                                col_txt, col_btn = st.columns([4, 1])
                                with col_txt:
                                    st.markdown(f"<div style='font-size:15px; color:#103d33; padding-top:4px;'>{prio_badge}<span style='font-weight:600;'>{nombre_mostrado}</span> 🔄 {series}x{reps}{notas_str}</div>", unsafe_allow_html=True)
                                with col_btn:
                                    if tiene_video_valido(vid_url):
                                        if st.button("▶ Vídeo", key=f"v_af_{pr['id']}_{d_idx}_{block.get('blockTitle','b')}_{idx}", type="primary", use_container_width=True):
                                            modal_ver_video(vid_url, nombre_mostrado)

        elif sesion_encontrada:
            sesiones_del_pac = [pl for pl in plans if pl.get("isActive", True) and str(pl["patientId"]) == str(sesion_encontrada["patientId"])]
            sesion_actual = sesiones_del_pac[-1] if sesiones_del_pac else None
            
            if sesion_actual and str(sesion_actual["id"]) != str(sesion_encontrada["id"]):
                st.markdown("<div style='background:#fdecec; color:#aa3838; padding:11px 13px; border-radius:9px; text-align:center;'>⚠️ Esta sesión es antigua y ya no está disponible. Por favor, pídele a tu fisioterapeuta el PIN de tu nueva sesión.</div>", unsafe_allow_html=True)
            else:
                paciente_obj = next((pac for pac in patients if str(pac["id"]) == str(sesion_encontrada["patientId"])), None)
                rev_date_str = paciente_obj.get("review_date", "") if paciente_obj else ""
                
                show_warning = False
                days_left = 0
                if rev_date_str:
                    try:
                        r_date = datetime.datetime.strptime(rev_date_str, "%Y-%m-%d").date()
                        days_left = (r_date - datetime.date.today()).days
                        show_warning = True
                    except:
                        pass
                
                ack_key = f"ack_rev_{sesion_encontrada['id']}"
                
                if show_warning and not st.session_state.get(ack_key, False):
                    fecha_rev_str = r_date.strftime("%d/%m/%Y")
                    if days_left > 0:
                        texto_revision = f"Tu próxima revisión es en {days_left} días, el {fecha_rev_str}."
                    elif days_left == 0:
                        texto_revision = f"Tu revisión clínica es hoy, {fecha_rev_str}."
                    else:
                        texto_revision = f"Tu revisión clínica fue hace {abs(days_left)} días, el {fecha_rev_str}."

                    reminder_html = f"""
                    <div style='background:#fff8e1; border: 2px solid #fbc02d; border-radius:12px; padding:30px; text-align:center; margin-top:20px;'>
                        <h2 style='color:#f57f17 !important; margin:0 0 15px 0;'>⚠️ Recordatorio de Revisión</h2>
                        <p style='font-size:18px; color:#103d33; margin:0;'>{texto_revision}</p>
                    </div>
                    """
                    st.markdown(reminder_html, unsafe_allow_html=True)

                    col_btn_w1, col_btn_w2, col_btn_w3 = st.columns([1, 1, 1])
                    if col_btn_w2.button("Aceptar y ver mi sesión", type="primary", use_container_width=True):
                        st.session_state[ack_key] = True
                        st.rerun()
                
                else:
                    nombre_paciente_ses = paciente_obj.get('name', '').strip() if paciente_obj else ''
                    saludo_ses = f"Esta es tu sesión de hoy, {nombre_paciente_ses}" if nombre_paciente_ses else "Esta es tu sesión de hoy"
                    banner_html = f"""
                    <div style='background:#e9f6f0; border: 1px solid #dce7e2; border-radius:16px; padding:25px; margin: 10px 0px 35px 0px; text-align:center;'>
                        <span style='color:#13765d; font-size:14px; font-weight:600; text-transform:uppercase; letter-spacing:1px;'>{saludo_ses}</span>
                        <h2 style='color:#103d33 !important; font-size:32px; font-weight:800; margin:10px 0px 5px 0px; line-height:1.2;'>{sesion_encontrada['title']}</h2>
                    </div>
                    """
                    st.markdown(banner_html, unsafe_allow_html=True)
                    render_general_instructions_box(sesion_encontrada.get("generalInstructionIds", []))

                    # El inicio se mantiene en la sesión del navegador. Antes se
                    # leía y escribía una hoja extra aunque el paciente no podía
                    # marcar ejercicios como completados, lo que añadía latencia
                    # sin aportar información útil.
                    session_started_key = f"session_started_at_{sesion_encontrada['id']}"
                    if session_started_key not in st.session_state:
                        st.session_state[session_started_key] = datetime.datetime.now()
    
                    if not sesion_encontrada["exerciseIds"]:
                        st.info("No hay ejercicios para esta sesión.")
                    
                    st.markdown("<h3 style='margin-bottom:20px; font-size:22px; color:#103d33 !important;'>🎥 Lista de Ejercicios</h3>", unsafe_allow_html=True)
                    
                    for idx, ex_id in enumerate(sesion_encontrada["exerciseIds"], start=1):
                        ex_data = get_exercise(ex_id)
                        inst_data = sesion_encontrada["exerciseInstructions"].get(ex_id, {})
                        
                        if ex_data:
                            series = inst_data.get("series", "-")
                            reps = inst_data.get("reps", "-")
                            notes = inst_data.get("notes", "")
                            vid_url = ex_data.get("videoUrl", "").strip()

                            box_series_reps = f"""
                            <div style='display:flex; gap:10px; margin-top:4px;'>
                                <div style='flex:1; background:#f6f8f6; border:1px solid #dce7e2; border-radius:8px; padding:8px 10px; text-align:center;'>
                                    <div style='font-size:11px; color:#13765d; font-weight:700; letter-spacing:0.5px; text-transform:uppercase;'>Series</div>
                                    <div style='font-size:18px; color:#103d33; font-weight:800; margin-top:2px;'>{series}</div>
                                </div>
                                <div style='flex:1; background:#f6f8f6; border:1px solid #dce7e2; border-radius:8px; padding:8px 10px; text-align:center;'>
                                    <div style='font-size:11px; color:#13765d; font-weight:700; letter-spacing:0.5px; text-transform:uppercase;'>Repeticiones</div>
                                    <div style='font-size:18px; color:#103d33; font-weight:800; margin-top:2px;'>{reps}</div>
                                </div>
                            </div>
                            """

                            notas_html = f"""
                            <div style='display:flex; align-items:center; gap:12px; background:#f6f8f6; border:1px solid #dce7e2; border-radius:8px; padding:8px 12px; margin-top:8px;'>
                                <div style='font-size:11px; color:#13765d; font-weight:700; letter-spacing:0.5px; text-transform:uppercase; white-space:nowrap;'>Notas</div>
                                <div style='font-size:14px; color:#103d33; flex:1;'>{escape(str(notes))}</div>
                            </div>
                            """ if notes else ""

                            # Se aplana el HTML a una sola línea: si quedan líneas vacías o con sangría
                            # de 4+ espacios, Markdown lo interpreta como bloque de código y lo muestra en crudo.
                            box_series_reps = "".join(l.strip() for l in box_series_reps.splitlines())
                            notas_html = "".join(l.strip() for l in notas_html.splitlines())

                            with st.container(border=True):
                                col_txt, col_btn = st.columns([4, 1])
                                with col_txt:
                                    st.markdown(f"<div style='font-size:15px; color:#103d33; padding-top:4px;'><strong>{idx}. {nombre_para_paciente(ex_data)}</strong></div>", unsafe_allow_html=True)
                                with col_btn:
                                    if tiene_video_valido(vid_url):
                                        if st.button("▶ Vídeo", key=f"v_ses_{sesion_encontrada['id']}_{idx}", type="primary", use_container_width=False):
                                            modal_ver_video(vid_url, nombre_para_paciente(ex_data))
                                
                                st.markdown(f"<div style='margin-bottom:8px;'>{box_series_reps}{notas_html}</div>", unsafe_allow_html=True)
                    
                    st.divider()
                    st.markdown("<h3 style='margin-top:20px; color:#103d33 !important;'>✅ Sesión Terminada</h3>", unsafe_allow_html=True)
                    st.write("¿Cómo ha ido? Por favor, reporta la intensidad para tu fisioterapeuta.")
                    with st.form(f"checkin_form_{sesion_encontrada['id']}"):
                        eva = st.slider("**Dolor**: 0 (Nada) a 10 (Máximo)", 0, 10, 0)
                        borg = st.slider("**Fatiga**: 0 (Reposo) a 10 (Extenuante)", 0, 10, 0)
                        comentarios = st.text_area("¿Alguna molestia o comentario? (Opcional)")
                        
                        if st.form_submit_button("Enviar Reporte a mi Fisio", type="primary"):
                            duracion_min = None
                            opened_dt = st.session_state.get(session_started_key)
                            if opened_dt:
                                try:
                                    elapsed_sec = (datetime.datetime.now() - opened_dt).total_seconds()
                                    if elapsed_sec <= LIMITE_INACTIVIDAD_HORAS * 3600:
                                        duracion_min = round(elapsed_sec / 60, 1)
                                except Exception:
                                    duracion_min = None
                            save_checkin_item(sesion_encontrada["id"], datetime.datetime.now().strftime("%Y-%m-%d %H:%M"), eva, borg, comentarios, duracion_min)
                            st.session_state.pop(session_started_key, None)
                            st.success("¡Enviado con éxito! Tu fisio ya puede verlo.")
        else:
            st.error("PIN incorrecto o no encontrado.")
            if st.button("Intentar de nuevo"):
                st.session_state.logged_pin = None
                st.query_params.clear()
                st.rerun()
