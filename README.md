# MarcaViva

Estudio de publicidad con varias IAs. Mantiene el personaje y la marca iguales en cada pieza, propone ideas de tendencias y siempre pregunta antes de publicar.

- **Backend:** Python + FastAPI + SQLAlchemy 2.0 + SQLite.
- **Frontend:** React 18 + Vite 6 + Tailwind 4 (proxy `/api` → `http://127.0.0.1:8000`).
- **Idiomas:** Español / English. **Temas:** claro / oscuro / sistema. **Responsive:** 360 / 768 / 1280 px.

## Estado actual

> **V1 completo y verificado. V2 de redes preparada (sin conectar) con esqueleto OAuth real.**

- **115 pruebas** en verde (`python -m pytest tests/ -q`).
- Verificación independiente (otra IA, modo simulado, servidor real + Playwright): 11 áreas PASA, 1 menor; riesgos resueltos.
- V2 de redes: flujo completo en **modo simulado** (token cifrado, publicación idempotente, sin inventar datos) + **esqueleto OAuth real** deshabilitado hasta tener claves.
- Gasto: **$0**. Créditos de video usados: **0 de 5**.

## Qué hace

- **Núcleo (P01–P02):** 14 tablas, `/api/salud`, aislamiento por marca, idempotencia y gobernador de gasto.
- **Marca (P03):** asistente "Crear marca" en 5 pasos, bóveda de activos, ancla inmutable (SHA-256) y consentimiento de persona real.
- **Explorador (P04):** tendencias con fuente/fecha/enlace, filtros, puntaje por pesos y expiración.
- **Redactor (P05):** versiones A/B por plataforma, validación contra el Brand Kit y aviso de gancho repetido.
- **Reutilizador (P06):** imagen → 3 tamaños sin cortar al personaje, dedupe por variante, video portada+cortes.
- **Comentarios (P07):** clasificación, borrador solo donde corresponde, riesgo sin borrador, lista por prioridad.
- **Producción (P08):** brief → 4-10 tomas con puntaje por rasgo, animación gratis (ffmpeg zoom/pan + **transiciones xfade**) sin consumir créditos, video IA con gobernador.
- **Puertas (P09):** orquestador con presupuesto, aprobación en lote, rechazo con motivo, 1 recordatorio y expiración a 48 h.
- **Frontend (P10):** 10 pantallas, textos solo desde i18n ES/EN, videos embebidos en Estudio, teclado accesible.
- **Redes (P11 + V2):** conector real "Exportar a carpeta" + 4 conectores de redes en modo simulado (youtube/instagram/facebook/tiktok), tokens cifrados con `APP_SECRET`.
- **Seguridad (P12):** revisión de secretos, validación de subidas, auditoría (`GET /auditoria`), borrado de datos (`DELETE /datos`), dependencias fijadas.

## Cómo arrancar

```powershell
# 1. Configuración (una vez)
Copy-Item .env.example .env   # llena APP_SECRET; MODO_SIMULADO=true por defecto

# 2. Dependencias del backend (una vez; versiones fijadas en backend/requirements.txt)
python -m pip install -r backend/requirements.txt

# 3. Backend (puerto 8000)
python -m uvicorn backend.main:app --reload

# 4. Frontend (otra terminal, puerto 5173) - un comando por linea, sin &&
cd frontend
npm install
npm run dev
# Abrir http://localhost:5173

# 5. Pruebas
python -m pytest tests/ -q

# 6. Verificar secretos (antes de cada commit)
python scripts/verificar_secretos.py
```

> Dependencias: el **backend** usa `backend/requirements.txt` (fijadas con `==`); el **frontend** usa `frontend/package.json` + `package-lock.json`.

## Cómo probar el frontend

El frontend necesita el backend corriendo en paralelo (el proxy `/api` → `http://127.0.0.1:8000`).

```powershell
# Terminal 1: backend (puerto 8000)
python -m uvicorn backend.main:app --reload

# Terminal 2: frontend (puerto 5173)
cd frontend
npm run dev
```

- Abrir **http://localhost:5173** y recorrer las 10 pantallas.
- Si algo no carga, probar primero el backend: **http://127.0.0.1:8000/api/salud** debe responder un JSON.
- Con `MODO_SIMULADO=true` (por defecto) **no gasta dinero real**: usa respuestas de ejemplo.
- Detener cada servidor con `Ctrl+C`.

> En Windows, si `python` no está en el PATH, usar la ruta del entorno: `.venv\Scripts\python.exe` o `py`.

## Modo simulado vs real

- **`MODO_SIMULADO=true`** (por defecto): no llama a ninguna IA de pago, usa respuestas de ejemplo. Empieza siempre así.
- En modo real, si falta una clave obligatoria, el sistema **degrada a simulado** con aviso (no se inventan datos).
- Los secretos viven solo en `.env` (nunca se sube). Revisar con `scripts/verificar_secretos.py`.

## Redes sociales (V2)

| Red | Flujo simulado | Esqueleto OAuth real | Requiere claves |
|---|---|---|---|
| YouTube | ✅ | ✅ (`youtube.upload` + `youtube.force-ssl`) | Sí |
| Instagram | ✅ | ✅ (`instagram_basic` + `instagram_content_publish`) | Sí |
| Facebook | ✅ | ✅ (`pages_manage_posts` + `pages_read_engagement` + `pages_show_list` + `publish_video`) | Sí |
| TikTok | ✅ | ✅ (`video.publish` / `video.upload`) | Sí |

- El flujo en **modo simulado** conecta, publica (idempotente) y lee comentarios/metricas **sin llamar a ninguna red** ni inventar datos.
- El **esqueleto OAuth** (`backend/redes/oauth.py`) construye la URL de autorización e intercambia el código por token, pero **solo con credenciales** en `.env` + `MARCAVIVA_REDIRECT_URI`; sin ellas responde un mensaje claro.
- Permisos y límites verificados contra la documentación oficial (2026-12-22). Ver `docs_internas/v2_conectores.md` (interno).
- **Para conectar redes reales** se necesitan claves, revisión de la app por plataforma y acceso real. No está habilitado.

## Límites y seguridad

- `VIDEO_CREDITOS_MAX=5` (tope duro): la animación **gratis** (ffmpeg) no consume; el **video IA** sí consume (en simulado, para probar el tope sin gastar).
- `PRESUPUESTO_DIARIO_USD=1.00`: tope de gasto por día.
- `PUERTA_EXPIRA_HORAS=48`: las ideas/piezas caducan a las 48 h si no se aprueban.
- Textos de pantalla **solo** desde `i18n/es.json` + `en.json` (nada fijo en el código).
- Subidas: solo imagen png/jpg/webp con límite y re-nombrado; comentarios: sin inventar datos.

## Estructura

```
backend/          # FastAPI: main.py, modelos, servicios, agentes, redes
frontend/         # React + Vite + Tailwind: src/screens, src/i18n, src/components
scripts/          # verificar_secretos.py, etc.
docs_internas/    # plan, trazabilidad, verificacion (no se sube a GitHub)
tests/            # pytest (no se sube a GitHub)
dataset/          # datos de ejemplo (no se sube)
prompts/          # prompts P00-P14 (no se sube)
storage/ bovedas/ salidas/   # artefactos locales (no se suben)
```

> `.env`, `docs_internas/`, `tests/`, `dataset/`, `prompts/`, `storage/`, `bovedas/`, `salidas/` están en `.gitignore` (no se suben a GitHub).
