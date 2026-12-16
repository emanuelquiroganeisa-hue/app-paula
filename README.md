---
title: App Paula
emoji: 💰
colorFrom: teal
colorTo: blue
sdk: streamlit
app_file: app.py
pinned: false
---

# 💰 App Paula — Control Financiero Personal

Aplicación web responsiva desarrollada con **Python + Streamlit** y conectada en vivo a **Google Sheets** (`gspread` y `google-auth`), diseñada para funcionar con fluidez en **celular, tablet o PC**.

## ✨ Funcionalidades

- **Acceso protegido por contraseña** mediante `st.secrets["app_password"]` y `st.session_state`.
- **Sincronización en vivo con Google Sheets** (sin caché agresivo en las lecturas para visualizar movimientos al instante desde cualquier dispositivo).
- **Indicadores en tiempo real**:
  - Saldo actual
  - Total de ingresos
  - Total de gastos
  - Porcentaje gastado
  - Tasa de ahorro
- **Registro rápido de movimientos** con fecha y hora exacta en zona horaria `America/Bogota`:
  - **Ingresos**: concepto, categoría y valor.
  - **Gastos**: nombre del gasto, categoría y valor (descontados automáticamente del saldo actual).
- **Filtros dinámicos** por rango de fechas, tipo (`Todos`, `Gasto`, `Ingreso`) y categoría.
- **Métricas del periodo**: promedio diario de gastos, mayor categoría de gasto y mayor gasto individual.
- **Gráficos interactivos con Plotly**:
  - Dona de gastos por categoría.
  - Barras comparativas de ingresos vs. gastos por día.
- **Historial en pestañas** (`Todos los Movimientos`, `Solo Gastos`, `Solo Ingresos`) con botón de **descarga CSV** en cada vista.

---

## 📁 Estructura del proyecto

```text
app paula/
├── app.py
├── requirements.txt
├── .gitignore
├── README.md
└── .streamlit/
    └── secrets.toml.example
```

---

## ☁️ Guía de configuración en Google Cloud y Google Sheets

### 1. Crear proyecto y habilitar APIs
1. Ingresa a [Google Cloud Console](https://console.cloud.google.com/).
2. Crea un nuevo proyecto (por ejemplo, `app-paula-finanzas`) o selecciona uno existente.
3. Ve a **APIs y servicios → Biblioteca** (`APIs & Services → Library`) y habilita:
   - **Google Sheets API**
   - **Google Drive API**

### 2. Crear la Cuenta de Servicio (Service Account)
1. Ve a **IAM y administración → Cuentas de servicio** (`IAM & Admin → Service Accounts`).
2. Haz clic en **Crear cuenta de servicio**, asigna un nombre (ej. `app-paula-sheets`) y pulsa **Crear y continuar**.
3. Opcionalmente asigna el rol básico o deja sin rol de proyecto (el acceso se dará directamente en la hoja) y finaliza con **Listo**.
4. Entra a la cuenta de servicio recién creada, abre la pestaña **Claves** (`Keys`), haz clic en **Agregar clave → Crear clave nueva → JSON** y descarga el archivo `.json`.
   > ⚠️ **Importante:** Nunca subas este archivo `.json` a GitHub o a un repositorio público. El archivo `.gitignore` ya lo bloquea.

### 3. Preparar la hoja de Google Sheets
1. Crea una hoja nueva en [Google Sheets](https://sheets.google.com/) (por ejemplo, `Finanzas App Paula`).
2. Copia la URL completa de la barra de direcciones (termina en `/edit...`).
3. Haz clic en **Compartir** (`Share`) y agrega el correo `client_email` que viene dentro del archivo `.json` (algo como `app-paula-sheets@tu-proyecto.iam.gserviceaccount.com`) con permiso de **Editor**.
4. La aplicación creará automáticamente la fila de encabezados (`Fecha`, `Hora`, `Tipo`, `Concepto`, `Categoría`, `Valor`) la primera vez que se conecte si la hoja está vacía.

---

## 💻 Ejecución en local

1. Crea y activa un entorno virtual:
   ```bash
   python -m venv venv
   # En Windows:
   venv\Scripts\activate
   # En macOS / Linux:
   source venv/bin/activate
   ```
2. Instala las dependencias:
   ```bash
   pip install -r requirements.txt
   ```
3. Crea el archivo `.streamlit/secrets.toml` tomando como base `.streamlit/secrets.toml.example` y completa:
   - `app_password`
   - `sheet_url`
   - `[gcp_service_account]` con los campos del `.json` descargado.
4. Ejecuta la aplicación:
   ```bash
   streamlit run app.py
   ```

---

## 🤗 Guía de despliegue en Hugging Face Spaces

1. Inicia sesión en [Hugging Face](https://huggingface.co/) y crea un nuevo **Space**:
   - **Space name**: `app-paula` (o el nombre que prefieras).
   - **License**: opcional (ej. `mit`).
   - **Space SDK**: selecciona **Streamlit**.
   - **Visibility**: se recomienda **Private** si solo tú usarás el Space (aunque la app ya cuenta con protección por contraseña).
2. Sube los archivos del proyecto (`app.py`, `requirements.txt`, `README.md`, `.gitignore`) al repositorio del Space.
   - **No subas** `.streamlit/secrets.toml` ni ningún archivo `.json`.
3. En tu Space, ve a **Settings → Variables and secrets**.
4. En la sección **Secrets**, haz clic en **New secret** y crea estos **3 secretos**:
   - **`app_password`**: la contraseña para ingresar a la aplicación.
   - **`sheet_url`**: la URL completa de tu hoja de Google Sheets.
   - **`gcp_service_account`**: pega todo el contenido completo del archivo `.json` de tu cuenta de servicio de Google Cloud.
5. Guarda los cambios y espera a que el Space termine de construirse (`Running`). ¡Ya podrás abrir **App Paula** desde celular, tablet o PC con sincronización en vivo!

> 💡 **Nota técnica:** En desarrollo local la aplicación lee `st.secrets` desde `.streamlit/secrets.toml`, y en Hugging Face Spaces usa respaldo automático con variables de entorno para que los secretos configurados en el panel del Space funcionen sin cambios adicionales en el código.
