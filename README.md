# TC PROSPECTS — Dashboard de Sponsors

Dashboard comercial de prospectos para sponsors del Turismo Carretera (TC) y Turismo Nacional (TN).

---

## Ver el dashboard

El dashboard necesita un servidor local para cargar los datos. Abrí una terminal en la carpeta del proyecto y ejecutá:

```bash
python -m http.server 8080
```

Luego abrí el navegador en: **http://localhost:8080**

> Si querés usar un puerto diferente: `python -m http.server 9000` → http://localhost:9000

---

## Scraper Python — Buscar contactos automáticamente

El scraper busca en **Google, LinkedIn (via Google), sitios web, Instagram y Facebook** para completar emails, teléfonos y perfiles de cada marca.

### Instalación

```bash
pip install -r requirements.txt
```

### Uso

```bash
# Buscar solo las marcas que no tienen email aún (recomendado para empezar)
python scraper.py --missing

# Scrape de todas las marcas (75) — puede tardar 30-60 minutos
python scraper.py --all

# Scrape de una marca específica por ID
python scraper.py --id 5

# Buscar por nombre
python scraper.py --name "Loma Negra"

# Modo test (no guarda cambios, solo muestra qué encontraría)
python scraper.py --test --name "Bridgestone"

# Delay extra entre marcas para evitar bloqueos (default: 5s)
python scraper.py --missing --delay 10
```

### Qué busca el scraper

| Fuente | Qué extrae |
|---|---|
| **Sitio web** | Emails y teléfonos de la página de contacto |
| **Google SERP** | Emails mencionados públicamente |
| **LinkedIn (via Google)** | Perfiles de directores/gerentes de marketing |
| **Instagram (via Google)** | Handle oficial de la marca |
| **Facebook (via Google)** | URL de la página oficial |

### Limitaciones

- **LinkedIn**: No se puede hacer scraping directo (requiere login). Se buscan perfiles via Google con `site:linkedin.com/in/`.
- **Google CAPTCHA**: Si hacés muchas búsquedas seguidas, Google puede pedir un CAPTCHA. El scraper te lo notifica y espera.
- **Emails**: Solo se capturan emails publicados públicamente. No se inventan ni se adivinan.

---

## Actualizar datos manualmente

Editá `sponsors_data.json` con cualquier editor de texto (VS Code, Notepad++).

---

## Agregar una nueva marca

Abrí `sponsors_data.json` y agregá un nuevo objeto al array `brands`:

```json
{
  "id": 76,
  "name": "Nombre de la Marca",
  "category": "auto",
  "industry": "Rubro / Industria",
  "website": "https://www.empresa.com.ar",
  "linkedin_company": null,
  "instagram": null,
  "contacts": [
    {
      "name": "Nombre Apellido",
      "title": "Director de Marketing",
      "email": "nombre@empresa.com.ar",
      "phone": "+54 11 XXXX-XXXX",
      "whatsapp": null,
      "linkedin": "https://linkedin.com/in/nombreapellido",
      "instagram": null,
      "score": 5,
      "score_reason": "Director de Marketing con poder de decisión",
      "data_sources": ["LinkedIn", "Sitio web"]
    }
  ],
  "notes": "Notas sobre la empresa."
}
```

### Valores válidos

**category:** `"auto"` | `"pista"` | `"ambos"`

**score:**
- **5** — Director/a de Marketing (decisor directo de sponsors)
- **4** — Gerente de Marketing o Brand Manager
- **3** — Director Comercial o Gerente General
- **2** — Contacto de prensa o RRPP
- **1** — Email genérico o sin cargo confirmado

---

## Estructura de archivos

```
/
├── index.html          ← Dashboard web (abrir vía http://localhost:8080)
├── sponsors_data.json  ← Base de datos de contactos (75 marcas)
├── scraper.py          ← Scraper Python para completar datos
├── requirements.txt    ← Dependencias Python
└── README.md           ← Este archivo
```

---

## Fuentes de datos

- LinkedIn (via Google search)
- Sitios web oficiales de cada empresa
- Google Search
- Marketers by Adlatina (directorio de marketing argentino)
- InfoNegocios
- Notas de prensa y comunicados oficiales
- Directorio ACTC

**Política de emails**: Solo se incluyen emails confirmados públicamente. Nunca se inventan direcciones. Los campos vacíos (`null`) indican datos no encontrados.
