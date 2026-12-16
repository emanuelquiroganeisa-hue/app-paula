import hmac
import json
import os
from datetime import date, datetime
from typing import Any

import gspread
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import pytz
import streamlit as st
from google.oauth2.service_account import Credentials

# ---------------------------------------------------------------------------
# Configuración general de la página
# ---------------------------------------------------------------------------
st.set_page_config(
    page_title="App Paula | Finanzas Personales",
    page_icon="💰",
    layout="wide",
    initial_sidebar_state="collapsed",
)

BOGOTA_TZ = pytz.timezone("America/Bogota")
SHEET_HEADERS = ["Fecha", "Hora", "Tipo", "Concepto", "Categoría", "Valor"]
SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/drive",
]

CATEGORIAS_INGRESO = [
    "Salario",
    "Freelance / Extra",
    "Ventas",
    "Regalo / Apoyo",
    "Inversiones",
    "Reembolso",
    "Otros Ingresos",
]

CATEGORIAS_GASTO = [
    "Alimentación",
    "Transporte",
    "Vivienda / Servicios",
    "Salud",
    "Entretenimiento",
    "Ropa / Personal",
    "Educación",
    "Compras",
    "Otros Gastos",
]


# ---------------------------------------------------------------------------
# Estilos responsivos (PC, tablet y celular)
# ---------------------------------------------------------------------------
def inject_custom_css() -> None:
    st.markdown(
        """
        <style>
        .block-container {
            padding-top: 1.2rem;
            padding-bottom: 2.5rem;
            max-width: 1200px;
        }
        .app-header {
            background: linear-gradient(135deg, #0f766e 0%, #0ea5e9 100%);
            padding: 1.25rem 1.5rem;
            border-radius: 16px;
            color: #ffffff;
            margin-bottom: 1.2rem;
            box-shadow: 0 8px 24px rgba(15, 118, 110, 0.16);
        }
        .app-header h1 {
            margin: 0;
            font-size: 1.75rem;
            font-weight: 700;
            letter-spacing: -0.02em;
        }
        .app-header p {
            margin: 0.25rem 0 0 0;
            opacity: 0.92;
            font-size: 0.95rem;
        }
        .kpi-card {
            background: rgba(255, 255, 255, 0.04);
            border: 1px solid rgba(148, 163, 184, 0.25);
            border-radius: 14px;
            padding: 0.95rem 1rem;
            margin-bottom: 0.6rem;
        }
        .kpi-label {
            font-size: 0.82rem;
            color: #64748b;
            font-weight: 600;
            margin-bottom: 0.25rem;
            text-transform: uppercase;
            letter-spacing: 0.03em;
        }
        .kpi-value {
            font-size: 1.45rem;
            font-weight: 700;
            line-height: 1.2;
        }
        .kpi-positive { color: #10b981; }
        .kpi-negative { color: #ef4444; }
        .kpi-neutral { color: #0ea5e9; }
        .kpi-warning { color: #f59e0b; }

        .login-box {
            max-width: 420px;
            margin: 2rem auto 0 auto;
            padding: 1.5rem;
            border-radius: 16px;
            border: 1px solid rgba(148, 163, 184, 0.25);
            box-shadow: 0 10px 30px rgba(15, 23, 42, 0.08);
        }

        @media (max-width: 768px) {
            .block-container {
                padding-left: 0.85rem;
                padding-right: 0.85rem;
                padding-top: 0.8rem;
            }
            .app-header {
                padding: 1rem 1.1rem;
                border-radius: 12px;
            }
            .app-header h1 {
                font-size: 1.4rem;
            }
            .kpi-value {
                font-size: 1.22rem;
            }
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


# ---------------------------------------------------------------------------
# Utilidades de formato y tiempo
# ---------------------------------------------------------------------------
def format_currency(value: float) -> str:
    """Formatea valores numéricos en pesos con separador de miles."""
    sign = "-" if value < 0 else ""
    return f"{sign}${abs(value):,.0f}".replace(",", ".")


def get_bogota_now() -> datetime:
    """Retorna fecha y hora actual exacta en zona America/Bogota."""
    return datetime.now(BOGOTA_TZ)


def parse_numeric_value(raw: Any) -> float:
    """Convierte cadenas o números de Google Sheets a float seguro."""
    if raw is None:
        return 0.0
    if isinstance(raw, (int, float)):
        return float(raw)

    text = str(raw).strip()
    if not text:
        return 0.0

    # Quitar símbolos de moneda y espacios
    cleaned = text.replace("$", "").replace(" ", "")

    # Manejo de separadores de miles/decimales comunes en Sheets
    if "," in cleaned and "." in cleaned:
        if cleaned.rfind(",") > cleaned.rfind("."):
            cleaned = cleaned.replace(".", "").replace(",", ".")
        else:
            cleaned = cleaned.replace(",", "")
    elif "." in cleaned:
        parts = cleaned.split(".")
        if len(parts) > 1 and all(len(p) == 3 for p in parts[1:]):
            cleaned = "".join(parts)
    elif "," in cleaned:
        parts = cleaned.split(",")
        if len(parts) > 1 and all(len(p) == 3 for p in parts[1:]):
            cleaned = "".join(parts)
        else:
            cleaned = cleaned.replace(",", ".")

    try:
        return float(cleaned)
    except ValueError:
        return 0.0


# ---------------------------------------------------------------------------
# Lectura segura de secretos (st.secrets y respaldo en variables de entorno)
# ---------------------------------------------------------------------------
def get_secret(key: str) -> Any:
    """Obtiene un secreto desde st.secrets o desde os.environ (Hugging Face Spaces)."""
    try:
        if key in st.secrets:
            return st.secrets[key]
    except Exception:
        pass
    return os.environ.get(key)


# ---------------------------------------------------------------------------
# Autenticación por contraseña con st.session_state
# ---------------------------------------------------------------------------
def check_secrets_configured() -> bool:
    """Verifica que existan los secretos mínimos requeridos."""
    missing = [
        key
        for key in ("app_password", "gcp_service_account", "sheet_url")
        if not get_secret(key)
    ]
    if missing:
        st.error(
            "Faltan secretos en la configuración: "
            + ", ".join(f"`{m}`" for m in missing)
            + ". Configúralos en `.streamlit/secrets.toml` (local) o en "
            "`Settings → Variables and secrets` de Hugging Face Spaces."
        )
        return False
    return True


def render_login() -> bool:
    """Gestiona el acceso protegido por contraseña mediante st.session_state."""
    if "authenticated" not in st.session_state:
        st.session_state["authenticated"] = False

    if st.session_state["authenticated"]:
        return True

    st.markdown(
        """
        <div class="app-header" style="max-width: 460px; margin: 1.5rem auto 1rem auto; text-align: center;">
            <h1>💰 App Paula</h1>
            <p>Control financiero personal en tiempo real</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    col_left, col_center, col_right = st.columns([1, 2, 1])
    with col_center:
        with st.form("login_form", clear_on_submit=False):
            st.subheader("Iniciar sesión")
            password_input = st.text_input(
                "Contraseña",
                type="password",
                placeholder="Ingresa tu contraseña de acceso",
            )
            submitted = st.form_submit_button(
                "Entrar",
                type="primary",
                use_container_width=True,
            )

            if submitted:
                expected = str(get_secret("app_password") or "")
                if hmac.compare_digest(password_input, expected):
                    st.session_state["authenticated"] = True
                    st.rerun()
                else:
                    st.error("Contraseña incorrecta. Inténtalo nuevamente.")

    return False


# ---------------------------------------------------------------------------
# Conexión en vivo a Google Sheets (sin caché agresivo)
# ---------------------------------------------------------------------------
def _build_credentials() -> Credentials:
    raw_sa = get_secret("gcp_service_account")
    if isinstance(raw_sa, str):
        sa_info = json.loads(raw_sa)
    else:
        sa_info = dict(raw_sa)
    return Credentials.from_service_account_info(sa_info, scopes=SCOPES)


def get_worksheet() -> gspread.Worksheet:
    """Abre la hoja principal en vivo sin cachear filas para sincronización inmediata."""
    creds = _build_credentials()
    client = gspread.authorize(creds)
    spreadsheet = client.open_by_url(str(get_secret("sheet_url")).strip())
    worksheet = spreadsheet.sheet1

    # Garantiza encabezados si la hoja está vacía
    first_row = worksheet.row_values(1)
    if not first_row:
        worksheet.append_row(SHEET_HEADERS, value_input_option="USER_ENTERED")

    return worksheet


def load_movements(worksheet: gspread.Worksheet) -> pd.DataFrame:
    """Lee todos los registros directamente desde Google Sheets en cada recarga."""
    rows = worksheet.get_all_values()
    if len(rows) <= 1:
        return pd.DataFrame(columns=SHEET_HEADERS + ["Fecha_DT", "Fecha_Date"])

    headers = [h.strip() for h in rows[0]]
    data_rows = [r for r in rows[1:] if any(str(cell).strip() for cell in r)]
    if not data_rows:
        return pd.DataFrame(columns=SHEET_HEADERS + ["Fecha_DT", "Fecha_Date"])

    # Normaliza longitud de filas respecto al encabezado
    normalized_rows = []
    for r in data_rows:
        padded = r[: len(headers)] + [""] * max(0, len(headers) - len(r))
        normalized_rows.append(padded)

    df = pd.DataFrame(normalized_rows, columns=headers)

    # Mapeo flexible por si la hoja tiene variaciones menores de nombres
    rename_map = {}
    for col in df.columns:
        low = col.lower()
        if low in ("fecha", "date"):
            rename_map[col] = "Fecha"
        elif low in ("hora", "time"):
            rename_map[col] = "Hora"
        elif low in ("tipo", "type"):
            rename_map[col] = "Tipo"
        elif low in ("concepto", "nombre", "nombre del gasto", "descripcion", "descripción"):
            rename_map[col] = "Concepto"
        elif low in ("categoria", "categoría", "category"):
            rename_map[col] = "Categoría"
        elif low in ("valor", "monto", "amount"):
            rename_map[col] = "Valor"
    df = df.rename(columns=rename_map)

    for required in SHEET_HEADERS:
        if required not in df.columns:
            df[required] = ""

    df = df[SHEET_HEADERS].copy()
    df["Tipo"] = df["Tipo"].astype(str).str.strip().str.capitalize()
    df["Concepto"] = df["Concepto"].astype(str).str.strip()
    df["Categoría"] = df["Categoría"].astype(str).str.strip()
    df["Valor"] = df["Valor"].apply(parse_numeric_value).abs()

    dt_series = pd.to_datetime(
        df["Fecha"].astype(str).str.strip() + " " + df["Hora"].astype(str).str.strip(),
        errors="coerce",
    )
    fallback_dt = pd.to_datetime(df["Fecha"].astype(str).str.strip(), errors="coerce")
    df["Fecha_DT"] = dt_series.fillna(fallback_dt)
    df["Fecha_Date"] = df["Fecha_DT"].dt.date

    # Ordenar del más reciente al más antiguo
    df = df.sort_values(by=["Fecha_DT", "Hora"], ascending=[False, False], na_position="last")
    df = df.reset_index(drop=True)
    return df


def append_movement(
    worksheet: gspread.Worksheet,
    tipo: str,
    concepto: str,
    categoria: str,
    valor: float,
) -> tuple[str, str]:
    """Registra un ingreso o gasto con fecha y hora exacta en zona America/Bogota."""
    now_bogota = get_bogota_now()
    fecha_str = now_bogota.strftime("%Y-%m-%d")
    hora_str = now_bogota.strftime("%H:%M:%S")
    row = [
        fecha_str,
        hora_str,
        tipo,
        concepto.strip(),
        categoria.strip(),
        round(float(valor), 2),
    ]
    worksheet.append_row(row, value_input_option="USER_ENTERED")
    return fecha_str, hora_str


# ---------------------------------------------------------------------------
# Componentes de interfaz
# ---------------------------------------------------------------------------
def render_kpi_cards(df: pd.DataFrame) -> None:
    """Calcula y muestra en tiempo real los indicadores financieros globales."""
    total_ingresos = float(df.loc[df["Tipo"] == "Ingreso", "Valor"].sum()) if not df.empty else 0.0
    total_gastos = float(df.loc[df["Tipo"] == "Gasto", "Valor"].sum()) if not df.empty else 0.0
    saldo_actual = total_ingresos - total_gastos

    if total_ingresos > 0:
        pct_gastado = (total_gastos / total_ingresos) * 100
        tasa_ahorro = (saldo_actual / total_ingresos) * 100
    else:
        pct_gastado = 0.0
        tasa_ahorro = 0.0

    saldo_cls = "kpi-positive" if saldo_actual >= 0 else "kpi-negative"
    ahorro_cls = "kpi-positive" if tasa_ahorro >= 0 else "kpi-negative"

    cols = st.columns(5)
    cards = [
        ("Saldo Actual", format_currency(saldo_actual), saldo_cls),
        ("Total Ingresos", format_currency(total_ingresos), "kpi-positive"),
        ("Total Gastos", format_currency(total_gastos), "kpi-negative"),
        ("Porcentaje Gastado", f"{pct_gastado:.1f}%", "kpi-warning"),
        ("Tasa de Ahorro", f"{tasa_ahorro:.1f}%", ahorro_cls),
    ]

    for col, (label, val_str, color_cls) in zip(cols, cards):
        with col:
            st.markdown(
                f"""
                <div class="kpi-card">
                    <div class="kpi-label">{label}</div>
                    <div class="kpi-value {color_cls}">{val_str}</div>
                </div>
                """,
                unsafe_allow_html=True,
            )


def render_registration_section(worksheet: gspread.Worksheet) -> None:
    """Formularios responsivos para registrar gastos e ingresos en vivo."""
    st.subheader("📝 Registrar movimiento")
    tab_gasto, tab_ingreso = st.tabs(["➖ Registrar Gasto", "➕ Registrar Ingreso"])

    with tab_gasto:
        with st.form("form_gasto", clear_on_submit=True):
            c1, c2, c3 = st.columns([2, 1.5, 1.2])
            with c1:
                nombre_gasto = st.text_input(
                    "Nombre del gasto",
                    placeholder="Ej. Almuerzo, Transporte, Mercado",
                )
            with c2:
                categoria_gasto = st.selectbox("Categoría del gasto", CATEGORIAS_GASTO)
            with c3:
                valor_gasto = st.number_input(
                    "Valor ($)",
                    min_value=0.0,
                    step=1000.0,
                    format="%.0f",
                )

            submit_gasto = st.form_submit_button(
                "Guardar gasto y descontar del saldo",
                type="primary",
                use_container_width=True,
            )

            if submit_gasto:
                if not nombre_gasto.strip():
                    st.warning("Por favor escribe el nombre del gasto.")
                elif valor_gasto <= 0:
                    st.warning("El valor del gasto debe ser mayor a 0.")
                else:
                    fecha_s, hora_s = append_movement(
                        worksheet,
                        tipo="Gasto",
                        concepto=nombre_gasto,
                        categoria=categoria_gasto,
                        valor=valor_gasto,
                    )
                    st.session_state["flash_message"] = (
                        f"Gasto '{nombre_gasto.strip()}' por {format_currency(valor_gasto)} "
                        f"registrado el {fecha_s} a las {hora_s} (Bogotá)."
                    )
                    st.rerun()

    with tab_ingreso:
        with st.form("form_ingreso", clear_on_submit=True):
            c1, c2, c3 = st.columns([2, 1.5, 1.2])
            with c1:
                concepto_ingreso = st.text_input(
                    "Concepto del ingreso",
                    placeholder="Ej. Quincena, Pago proyecto, Venta",
                )
            with c2:
                categoria_ingreso = st.selectbox("Categoría del ingreso", CATEGORIAS_INGRESO)
            with c3:
                valor_ingreso = st.number_input(
                    "Valor ($)",
                    min_value=0.0,
                    step=1000.0,
                    format="%.0f",
                    key="valor_ingreso_input",
                )

            submit_ingreso = st.form_submit_button(
                "Guardar ingreso",
                type="primary",
                use_container_width=True,
            )

            if submit_ingreso:
                if not concepto_ingreso.strip():
                    st.warning("Por favor escribe el concepto del ingreso.")
                elif valor_ingreso <= 0:
                    st.warning("El valor del ingreso debe ser mayor a 0.")
                else:
                    fecha_s, hora_s = append_movement(
                        worksheet,
                        tipo="Ingreso",
                        concepto=concepto_ingreso,
                        categoria=categoria_ingreso,
                        valor=valor_ingreso,
                    )
                    st.session_state["flash_message"] = (
                        f"Ingreso '{concepto_ingreso.strip()}' por {format_currency(valor_ingreso)} "
                        f"registrado el {fecha_s} a las {hora_s} (Bogotá)."
                    )
                    st.rerun()


def render_filters(df: pd.DataFrame) -> tuple[pd.DataFrame, date, date]:
    """Filtros por fecha, tipo y categoría."""
    st.subheader("🔎 Filtros y análisis del periodo")

    today_bogota = get_bogota_now().date()
    valid_dates = df["Fecha_Date"].dropna()
    min_date = valid_dates.min() if not valid_dates.empty else today_bogota
    max_date = max(valid_dates.max(), today_bogota) if not valid_dates.empty else today_bogota

    f1, f2, f3, f4 = st.columns([1.2, 1.2, 1.1, 1.8])
    with f1:
        fecha_inicio = st.date_input(
            "Desde",
            value=min_date,
            min_value=min_date,
            max_value=max_date,
        )
    with f2:
        fecha_fin = st.date_input(
            "Hasta",
            value=max_date,
            min_value=min_date,
            max_value=max_date,
        )
    with f3:
        tipo_filtro = st.selectbox("Tipo", ["Todos", "Gasto", "Ingreso"])
    with f4:
        categorias_disponibles = sorted(
            [c for c in df["Categoría"].dropna().unique().tolist() if str(c).strip()]
        )
        categorias_filtro = st.multiselect(
            "Categoría",
            options=categorias_disponibles,
            default=categorias_disponibles,
            placeholder="Selecciona una o más categorías",
        )

    if fecha_inicio > fecha_fin:
        st.warning("La fecha 'Desde' no puede ser mayor que la fecha 'Hasta'. Mostrando rango ajustado.")
        fecha_inicio, fecha_fin = fecha_fin, fecha_inicio

    filtered = df.copy()
    if not filtered.empty:
        mask_fecha = filtered["Fecha_Date"].notna() & (
            (filtered["Fecha_Date"] >= fecha_inicio) & (filtered["Fecha_Date"] <= fecha_fin)
        )
        filtered = filtered[mask_fecha]

        if tipo_filtro != "Todos":
            filtered = filtered[filtered["Tipo"] == tipo_filtro]

        if categorias_disponibles:
            if categorias_filtro:
                filtered = filtered[filtered["Categoría"].isin(categorias_filtro)]
            else:
                filtered = filtered.iloc[0:0]

    return filtered, fecha_inicio, fecha_fin


def render_period_metrics(filtered: pd.DataFrame, fecha_inicio: date, fecha_fin: date) -> None:
    """Métricas del periodo: promedio diario, mayor categoría y mayor gasto."""
    gastos_df = filtered[filtered["Tipo"] == "Gasto"] if not filtered.empty else pd.DataFrame()
    num_dias = max(1, (fecha_fin - fecha_inicio).days + 1)

    if gastos_df.empty:
        promedio_diario_str = format_currency(0)
        mayor_cat_label = "Sin gastos"
        mayor_cat_val = format_currency(0)
        mayor_gasto_label = "Sin gastos"
        mayor_gasto_val = format_currency(0)
    else:
        total_gastos_periodo = float(gastos_df["Valor"].sum())
        promedio_diario = total_gastos_periodo / num_dias
        promedio_diario_str = format_currency(promedio_diario)

        por_cat = gastos_df.groupby("Categoría")["Valor"].sum().sort_values(ascending=False)
        mayor_cat_label = str(por_cat.index[0])
        mayor_cat_val = format_currency(float(por_cat.iloc[0]))

        idx_max = gastos_df["Valor"].idxmax()
        row_max = gastos_df.loc[idx_max]
        mayor_gasto_label = str(row_max["Concepto"])
        mayor_gasto_val = format_currency(float(row_max["Valor"]))

    m1, m2, m3 = st.columns(3)
    with m1:
        st.metric(
            label=f"Promedio diario de gastos ({num_dias} días)",
            value=promedio_diario_str,
        )
    with m2:
        st.metric(
            label="Mayor categoría de gasto",
            value=mayor_cat_val,
            delta=mayor_cat_label,
            delta_color="off",
        )
    with m3:
        st.metric(
            label="Mayor gasto individual",
            value=mayor_gasto_val,
            delta=mayor_gasto_label,
            delta_color="off",
        )


def render_charts(filtered: pd.DataFrame) -> None:
    """Gráficos interactivos con Plotly: dona por categoría y barras diarias."""
    col_donut, col_bars = st.columns(2)

    with col_donut:
        st.markdown("#### 🍩 Gastos por categoría")
        gastos_df = filtered[filtered["Tipo"] == "Gasto"] if not filtered.empty else pd.DataFrame()
        if gastos_df.empty:
            st.info("No hay gastos en el periodo o filtros seleccionados.")
        else:
            cat_summary = (
                gastos_df.groupby("Categoría", as_index=False)["Valor"]
                .sum()
                .sort_values("Valor", ascending=False)
            )
            fig_donut = px.pie(
                cat_summary,
                names="Categoría",
                values="Valor",
                hole=0.55,
                color_discrete_sequence=px.colors.qualitative.Set2,
            )
            fig_donut.update_traces(
                textposition="inside",
                textinfo="percent+label",
                hovertemplate="<b>%{label}</b><br>Valor: $%{value:,.0f}<br>Participación: %{percent}<extra></extra>",
            )
            fig_donut.update_layout(
                margin=dict(t=20, b=20, l=10, r=10),
                legend=dict(orientation="h", yanchor="bottom", y=-0.25, xanchor="center", x=0.5),
                height=380,
            )
            st.plotly_chart(fig_donut, use_container_width=True)

    with col_bars:
        st.markdown("#### 📊 Ingresos vs. Gastos por día")
        if filtered.empty:
            st.info("No hay movimientos en el periodo o filtros seleccionados.")
        else:
            daily = (
                filtered.dropna(subset=["Fecha_Date"])
                .groupby(["Fecha_Date", "Tipo"], as_index=False)["Valor"]
                .sum()
                .sort_values("Fecha_Date")
            )
            daily["Fecha_Str"] = daily["Fecha_Date"].astype(str)
            fig_bar = go.Figure()
            for tipo, color in [("Ingreso", "#10b981"), ("Gasto", "#ef4444")]:
                subset = daily[daily["Tipo"] == tipo]
                if not subset.empty:
                    fig_bar.add_trace(
                        go.Bar(
                            x=subset["Fecha_Str"],
                            y=subset["Valor"],
                            name=tipo,
                            marker_color=color,
                            hovertemplate=f"<b>{tipo}</b><br>Fecha: %{{x}}<br>Valor: $%{{y:,.0f}}<extra></extra>",
                        )
                    )
            fig_bar.update_layout(
                barmode="group",
                xaxis_title="Fecha",
                xaxis_type="category",
                yaxis_title="Valor ($)",
                margin=dict(t=20, b=20, l=10, r=10),
                legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
                height=380,
            )
            st.plotly_chart(fig_bar, use_container_width=True)


def _render_history_tab(df_subset: pd.DataFrame, file_prefix: str) -> None:
    """Muestra tabla limpia de movimientos y botón de descarga CSV."""
    if df_subset.empty:
        st.info("No hay registros para mostrar con los filtros actuales.")
        return

    display_df = df_subset[SHEET_HEADERS].copy()
    display_df["Valor ($)"] = display_df["Valor"].apply(format_currency)
    table_df = display_df[["Fecha", "Hora", "Tipo", "Concepto", "Categoría", "Valor ($)"]]

    st.dataframe(
        table_df,
        use_container_width=True,
        hide_index=True,
    )

    csv_bytes = df_subset[SHEET_HEADERS].to_csv(index=False).encode("utf-8-sig")
    today_str = get_bogota_now().strftime("%Y%m%d_%H%M")
    st.download_button(
        label="⬇️ Descargar CSV",
        data=csv_bytes,
        file_name=f"{file_prefix}_{today_str}.csv",
        mime="text/csv",
        key=f"dl_{file_prefix}",
    )


def render_history_tabs(filtered: pd.DataFrame) -> None:
    """Pestañas de historial con descarga CSV."""
    st.subheader("📋 Historial de movimientos")
    tab_all, tab_gastos, tab_ingresos = st.tabs(
        ["Todos los Movimientos", "Solo Gastos", "Solo Ingresos"]
    )

    with tab_all:
        _render_history_tab(filtered, "app_paula_todos")

    with tab_gastos:
        gastos_only = filtered[filtered["Tipo"] == "Gasto"] if not filtered.empty else filtered
        _render_history_tab(gastos_only, "app_paula_gastos")

    with tab_ingresos:
        ingresos_only = filtered[filtered["Tipo"] == "Ingreso"] if not filtered.empty else filtered
        _render_history_tab(ingresos_only, "app_paula_ingresos")


# ---------------------------------------------------------------------------
# Flujo principal
# ---------------------------------------------------------------------------
def main() -> None:
    inject_custom_css()

    if not check_secrets_configured():
        st.stop()

    if not render_login():
        st.stop()

    # Barra superior con acciones rápidas
    top_col1, top_col2, top_col3 = st.columns([6, 1.4, 1.4])
    with top_col1:
        now_str = get_bogota_now().strftime("%Y-%m-%d %H:%M")
        st.markdown(
            f"""
            <div class="app-header">
                <h1>💰 App Paula</h1>
                <p>Sincronizada en vivo con Google Sheets · Hora Bogotá: {now_str}</p>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with top_col2:
        st.write("")
        if st.button("🔄 Actualizar", use_container_width=True):
            st.rerun()
    with top_col3:
        st.write("")
        if st.button("🔒 Salir", use_container_width=True):
            st.session_state["authenticated"] = False
            st.rerun()

    if "flash_message" in st.session_state:
        st.success(st.session_state.pop("flash_message"))

    try:
        worksheet = get_worksheet()
        df = load_movements(worksheet)
    except Exception as exc:
        st.error(
            "No fue posible conectar con Google Sheets. Verifica `gcp_service_account`, "
            "`sheet_url` y que la hoja esté compartida con el correo de la cuenta de servicio.\n\n"
            f"Detalle técnico: {exc}"
        )
        st.stop()

    # 1. Indicadores globales en tiempo real
    render_kpi_cards(df)

    st.divider()

    # 2. Registro de ingresos y gastos
    render_registration_section(worksheet)

    st.divider()

    # 3. Filtros por fecha, tipo y categoría
    filtered_df, fecha_inicio, fecha_fin = render_filters(df)

    # 4. Métricas del periodo
    render_period_metrics(filtered_df, fecha_inicio, fecha_fin)

    st.write("")

    # 5. Gráficos Plotly
    render_charts(filtered_df)

    st.divider()

    # 6. Historial por pestañas + descarga CSV
    render_history_tabs(filtered_df)


if __name__ == "__main__":
    main()
