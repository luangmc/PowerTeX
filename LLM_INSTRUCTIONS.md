# Editing PowerTeX projects (`.slx`): instructions for AI assistants

Give this file to an AI assistant (or put it in the folder of your projects as its instruction file) so it can build
and edit PowerTeX slides by editing the `.slx` file directly.

A PowerTeX project is a **folder** with `NAME.slx` (JSON, the equivalent of a `main.tex`) and the images/PDFs it uses
(usually in a subfolder such as `figuras/` or `Imagens/`). Your job is to **build and edit slides by editing the `.slx`**.
Do not touch the program's source code.

## The program

- The user often keeps the project **open in PowerTeX**: every time you write the `.slx`, the program reloads it by
  itself in about 1 second and the slide changes on their screen. If they have unsaved changes, the program asks first;
  its automatic saving never overwrites what you wrote.
- To **check the result without the window** (always do this before saying you are done):
  ```powershell
  PowerTeX.exe --exportar "path\to\project.slx" "$env:TEMP\check\out.pdf" --png "$env:TEMP\check\png"
  # from the source code: python -m slides_tex --exportar ...
  ```
  It creates the real PDF, `slide_01.png`, `slide_02.png`… (a slide with animations gives `slide_03_0.png`,
  `slide_03_1.png`…, one per click; with `--animacoes completo`, only the complete slide), and a report
  `out.pdf.log.txt`. With `--slides 1-3,5` only those slides go into the PDF. Read the report (LaTeX errors give the
  slide number; missing images are a WARNING) and **look at the PNGs**.
  Exit code: 0 ok · 1 error in the content · 2 could not open the file.

## Workflow

1. Read the current `.slx` and list the images in the folder; find the size of each one (see below) to keep proportions.
2. Edit the `.slx` changing only what was asked; keep ids, order and everything not mentioned. New ids: 10 unique
   hexadecimal characters (e.g. `uuid.uuid4().hex[:10]`).
3. Write the **whole file at once** and check that it is still valid JSON
   (`python -c "import json,sys; json.load(open(sys.argv[1], encoding='utf-8'))" file.slx`).
4. Export with `--exportar`, read the log and look at the PNGs. Fix overlaps, cut or out-of-slide text, and repeat.
5. Only then answer, saying what changed (slide numbers) and what is left for the user to decide.

## Rules for good slides

- The slide size is in `largura` × `altura` (pt; 960 × 540 for 16:9). Keep margins of ~48 pt.
- No accidental overlaps and nothing past the edge of the slide; long text becomes a list or goes to another slide.
- Images: **keep the proportions** (width/height of the file), keep them inside the project folder and use a
  **relative** path (`figuras/x.png`). Give captions (`legenda.ativa`) to figures and tables when it makes sense; the
  "Figure n" / "Table n" numbering is automatic.
- Equations always in LaTeX (`$...$` / `$$...$$`).
- Do not invent data: values read from charts must be shown as approximate (≈) and you must tell the user.
- Keep the project's theme, master slide, layouts and numbering unless the user asks to change them. To create a slide
  in the same style as the others, copy the boxes (with their `papel`) of an existing slide with the same `layout`.

### Natural size of images (for the proportions)
```python
import re, struct
def size_png(p):
    return struct.unpack(">II", open(p, "rb").read(24)[16:24])            # (width, height) in px
def size_pdf(p):                                                           # first page, in pt
    t = open(p, "rb").read().decode("latin1")
    x0, y0, x1, y1 = map(float, re.search(r"/MediaBox\s*\[\s*([\d.\-]+)\s+([\d.\-]+)\s+([\d.\-]+)\s+([\d.\-]+)", t).groups())
    return x1 - x0, y1 - y0
```
To fit an area `W × H`: `k = min(W / width, H / height)`; use `w = width * k`, `h = height * k`.
(JPG and other formats: if Pillow is not available, convert to PNG or ask the user for the dimensions.)

---

# `.slx` format reference

The `.slx` is **JSON in UTF-8**. Many keys are Portuguese words (the program was written in Portuguese); they are
explained below.

### General rules
- Unit = **point (pt)**. `x, y` = top-left corner (without rotation); `w, h` = size; `rotacao` in degrees (clockwise,
  around the center). Colors are always `"#rrggbb"`.
- Every object needs a unique `id`; missing properties get their defaults when the file is opened.
- The **height** (`h`) of text boxes (fitting `caixa`) and of tables is **recomputed by the program**: it does not need to be exact.
- Order in `objetos` = stacking order (the last one is in front).
- Images: `props.arquivo` is a path **relative to the `.slx` folder**. Formats: png, jpg, bmp, gif (animated: moves on
  screen and when presenting; the PDF gets the first frame), webp, tiff, svg, pdf and eps.

### Structure
```json
{
 "versao": 1, "largura": 960.0, "altura": 540.0,
 "tema": {"fundo": "#ffffff", "fonte": "Montserrat", "cor_texto": "#1e293b", "tamanho": 20.0,
          "forma_preenchimento": "#dbeafe", "forma_contorno": "#2563eb", "cor_linha": "#0f172a",
          "cor_marcador": "#2563eb", "marcador": "", "idioma": "pt", "blocos": {}},
 "mestre": {"id": "m", "objetos": [ ...objects drawn behind EVERY slide... ], "fundo": null, "sem_mestre": false, "layout": ""},
 "numeracao": {"ativa": true, "posicao": "dir_baixo", "inicio": 1, "pular_capa": false, "tamanho": 12.0, "formato": "n"},
 "estilos": {},
 "slides": [ {"id": "s1", "fundo": null, "sem_mestre": false, "layout": "", "objetos": [ ... ], "animacoes": []} ],
 "colados": {}
}
```
- `tema` (theme): background `fundo`, font `fonte`, text color `cor_texto`, default text size `tamanho`, default
  shape fill/outline and line color, list bullet color `cor_marcador` and bullet kind `marcador` (`""` = dot,
  `"triangulo"` = ▶), `idioma` (`"pt"` or `"en"`: language of the automatic "Figura/Figure" captions).
- Fonts (`fonte` anywhere): a font installed in Windows, or one of the LaTeX fonts listed in
  `slides_tex/catalogo_fontes.py` (e.g. `Montserrat`, `Roboto`, `Lato`, `EB Garamond`, `Fira Sans`): the program
  asks MiKTeX to download a missing one when the project is opened or exported.
- Slide with `"oculto": true` = hidden: not presented, not in the full PDF, not counted in the numbering.
- `slide.fundo`: `null` uses the theme background; `sem_mestre: true` hides the master slide on that slide.
- `numeracao` (slide numbers): `posicao` = `dir_baixo, centro_baixo, esq_baixo, dir_cima, centro_cima, esq_cima`;
  `formato` = `"n"` or `"n_total"`; also `cor`, `fonte` (`""` = the theme's), `negrito`, `margem_x`, `margem_y` (pt).

### Slide layouts of the template (`estilos`)
A template brings its own layouts; a slide picks one in `layout` (the key). Each layout:
```json
"capa": {"nome": "Capa", "fundo": null, "numerar": false,
         "mestre": {"id": "estilo:capa", "objetos": [ ...drawn BEHIND the slide's objects, instead of the general master... ]},
         "caixas": [{"papel": "titulo", "x": 64, "y": 160, "w": 500, "h": 104, "tam": 40, "alin": "e", "negrito": true, "cor": "#0f172a"}]}
```
`mestre`: `null` = uses the general master. `fundo`: its own background color (`null` = the theme's). `numerar: false`
= no slide number. `caixas`: the boxes the layout creates (`papel` = role, position, `tam` text size, `alin`, `negrito`,
`cor`, `lista`, `reduzir`, `fonte`). When editing by hand, set `layout` on the slide and create the text boxes yourself
with the right `props.papel` (copy them from another slide with the same layout).

**PowerTeX template** (the default one) — layouts and roles: `capa` (titulo, subtitulo, autor, data),
`titulo_conteudo` (titulo, corpo), `secao` (titulo, subtitulo; blue background), `titulo` (titulo),
`encerramento` (titulo, subtitulo; dark background), `branco` (nothing). Font Montserrat; blue `#2563eb`, dark `#0f172a`.

**Ready-made blocks** (like Beamer's): a block is a `tabela` with 2 rows × 1 column (`"bloco": "<key>"`,
`bordas: "nenhuma"`, `cabecalho_negrito: false`, `margem: 4`): row 0 = title (background `cor_cabecalho`, text
`cor_texto_cabecalho`), row 1 = body (background = the table's `preenchimento`). The kinds come from `tema.blocos`
(`{"alerta": {"nome": "Bloco de alerta", "cor_titulo": "#dc2626", "cor_corpo": "#fef2f2", "italico": false}}`).
PowerTeX template: `padrao, alerta, exemplo, definicao, teorema, lema, corolario, proposicao` (theorem-like bodies in
italic). To build one by hand, copy an existing block.

### Object
```json
{"id": "t1", "tipo": "texto", "x": 80, "y": 60, "w": 600, "h": 80, "rotacao": 0, "props": { ... }}
```
`tipo`: `texto` (text box), `forma` (shape), `imagem` (image), `caminho` (line/arrow/polygon/curve) or `tabela` (table).
The same `props.grupo` value on several objects groups them.

Any type: `props.transparencia` (0–100 %; omitted = opaque), `props.travado` (true = locked in the editor).
Shape and image: `espelhar_h` / `espelhar_v` (flipped), `sombra` (true = shadow) with `sombra_cor`, `sombra_dist`
(pt, default 6), `sombra_transp` (%, default 60). Image: `mascara` = name of a closed shape (`elipse`, `estrela5`,
`coracao`…) clips the image to it. Shape: `degrade` (second gradient color, starting from `preenchimento`) and
`degrade_dir` (`v` top to bottom, `h` left to right).

### Text (also inside shapes)
```json
"props": {"fonte": "Montserrat", "tamanho": 20.0, "cor": "#1e293b", "alin": "e",
          "ajuste": "caixa",
          "paragrafos": [
            {"alin": null, "runs": [{"t": "Hello "}, {"t": "world", "b": true, "cor": "#dc2626"}, {"t": " $x^2$"}]},
            {"alin": "c", "lista": "marcador", "nivel": 1, "linha": 1.5, "antes": 6, "depois": 12, "runs": [{"t": "item"}]}
          ]}
```
- `alin` (alignment): `e` left, `c` center, `d` right, `j` justified (on a paragraph, `null` = the box's).
- `ajuste` (fitting): `caixa` (the height follows the text; default for text), `reduzir` (the text shrinks to fit `h`;
  default for shapes), `nenhum`.
- `valin` (vertical alignment): `t` top, `m` middle, `b` bottom. Only visible when the box is taller than the text.
- Runs: only `t` is required; optional `b` (bold), `i` (italic), `u` (underline), `cor`, `fonte`, `tam` (pt),
  `pos` (`"sup"` superscript / `"sub"` subscript) and `link` (address; blue, underlined and clickable in the PDF).
- Paragraph: `lista` = `marcador` (bullet) | `numero` (numbered); `nivel` 1 or 2 (sub-levels); `linha` (line spacing
  multiplier, 1 = normal); `antes`/`depois` (space before/after, pt). Consecutive items form a list.
- Indents (pt, optional): `recuo` = where the text starts, `suspenso` = width of the bullet column (the bullet sits
  at `recuo − suspenso`), `primeira` = first-line indent of a normal paragraph.
- **Math:** `$...$` inline, `$$...$$` displayed (the content goes raw to LaTeX). `\$` = a literal dollar sign. The rest
  of the text is escaped automatically (`%`, `&`, `_`, `#` work). A line break inside the same paragraph is the
  character U+2028; otherwise use another paragraph. In JSON a backslash is written `\\`.
- A box with empty text does not appear in the PDF.
- **LaTeX commands typed in a box are not interpreted** (`\begin{itemize}`, `\textbf{}` appear literally): use
  `lista`/`b`/`i`… in the JSON.

### Shape (`tipo: "forma"`)
`props`: `forma` (`retangulo, retarredondado, elipse, losango, triangulo, pentagono, hexagono, octogono, paralelogramo,
trapezio, cruz, coracao, nuvem, raio, seta_direita, seta_esquerda, seta_cima, seta_baixo, seta_dupla_h, divisa,
seta_pentagono, estrela4, estrela5, estrela6, balao`; outline only: `chave_esq, chave_dir, chaves, colchete_esq,
colchete_dir, colchetes, parentese_esq, parentese_dir, parenteses`), `raio` (corner radius), `preenchimento` (fill,
`""` = none), `contorno` (outline color), `espessura` (width), `sem_contorno` (true hides the outline), `tracejado`
(`continuo|tracejado|pontilhado`) **+ the text props above** (text centered inside, default `alin: "c"`, `ajuste: "reduzir"`).

### Line / arrow / polygon / curve (`tipo: "caminho"`)
`pontos`: list of `[fx, fy]` as **fractions (0 to 1) of the box** (`x, y, w, h`); `fechado` (true = polygon),
`curva` (true = smooth), `seta_ini` / `seta_fim` (`nenhuma|triangulo|aberta|circulo`), + style (`contorno`,
`espessura`, `preenchimento`, `tracejado`). Straight line: `"pontos": [[0,0],[1,1]]`.
Connector: a 2-point line with `props.liga_ini` / `props.liga_fim` = `{"obj": id, "ponto": "n"|"e"|"s"|"o"}`
(north, east, south, west side of the target object); the program recomputes its geometry.

### Image (`tipo: "imagem"`)
`props`: `arquivo` (relative path), `pagina` (PDF page, from 1), `legenda` (caption, optional):
`{"ativa": true, "texto": "Results $\\alpha$", "posicao": "abaixo|acima", "numerar": true, "tamanho": 0, "cor": "", "negrito": false}`
(`numerar` adds "Figure 1:" automatically in slide order; `tamanho 0` and `cor ""` = automatic). Also valid for `tabela`.
The image stays linked to the file: if the file changes on disk, the slide updates.
**Crop**: `props.recorte = [left, top, right, bottom]` = fraction of the whole image left out on each side (0 to 1).

### Table (`tipo: "tabela"`)
```json
"props": {"linhas": 2, "colunas": 3, "larg_col": [0.4, 0.3, 0.3], "alt_min": 32.0,
          "celulas": [ {cell 0,0}, {0,1}, {0,2}, {1,0}, ... ],
          "cabecalho": true, "cor_cabecalho": "#e8eaed", "cor_texto_cabecalho": "",
          "listrado": false, "cor_listra": "#f1f3f4", "bordas": "tudo",
          "preenchimento": "", "contorno": "#444444", "espessura": 1.0, "sem_contorno": false,
          "mesclas": [[0, 0, 1, 2]], "legenda": {...}}
```
- `celulas`: `linhas × colunas` items, row by row; each one has the text props (`fonte, tamanho, cor, alin, paragrafos`).
- `larg_col`: fractions that add up to 1. `bordas`: `tudo|horizontais|externas|livro|nenhuma` (`livro` = booktabs
  style; `"regras": [4]` adds a rule before row 4). `margem` (pt, default 6); `cabecalho_negrito` (default true).
- `mesclas` (merged cells): `[row, column, n_rows, n_columns]`; the top-left cell keeps the text.
- Optional `alt_lin`: minimum height per row (pt). Leave it out so the height follows the text.

### Animations (`slide.animacoes`)
Optional. List, **in the order they play**, of objects that appear or disappear on each click:
```json
"animacoes": [
  {"obj": "object_id", "tipo": "entrada", "efeito": "esmaecer", "direcao": "esquerda", "inicio": "clique", "duracao": 0.5}
]
```
- `tipo`: `entrada` (appears) or `saida` (disappears). An object whose **first** animation is `entrada` starts hidden.
- `efeito`: `aparecer` (instant), `esmaecer` (fade), `deslizar` (slides in from outside; `direcao`:
  `esquerda|direita|cima|baixo`), `zoom`.
- `inicio`: `clique` (waits for a click), `com` (same click, together with the previous one), `depois` (same click,
  after the previous one ends). If the **first** one is not `clique`, it plays on arriving at the slide.
- `duracao`: seconds (ignored for `aparecer`).
- In the PDF each click becomes a page (like Beamer overlays); `--animacoes completo` exports only the complete slide.

### Recipes
- **Items one by one (like `\pause`):** each item in its own box, each box with an `entrada` animation, `inicio: "clique"`.
- **New slide:** append `{"id": "...", "fundo": null, "sem_mestre": false, "layout": "titulo_conteudo", "objetos": [...]}` to `slides`.
- **Displayed equation:** paragraph `{"alin": "c", "runs": [{"t": "$$\\int_0^1 x^2\\,dx$$"}]}`.
- After editing: export with `--exportar … --png …` and look at the PNGs; if there is an error, the log gives the slide.
