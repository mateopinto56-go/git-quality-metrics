[English](README.md) | Español

# git-quality-metrics

Dos herramientas de git pequeñas:

- `revert-rate` mide cuántos commits recientes deshacen trabajo previo. Solo necesita Python y git.
- `install-gitleaks-hook` instala un hook que detiene un commit cuando `gitleaks` encuentra en él un posible secreto. El hook necesita además `gitleaks`.

## Pruébalo con una sola orden

```sh
uv run -q --script https://raw.githubusercontent.com/mateopinto56-go/git-quality-metrics/v0.5.0/bin/revert-rate --days 36500 requests
```

Cambia `requests` por la carpeta de tu propio clon; `--days 36500` abarca unos 100 años, es decir, todo el historial. Con menos días, como `--days 30`, muestra además los 30 días anteriores, para comparar. La grabación mide un clon de [psf/requests](https://github.com/psf/requests). También necesitas git y [uv](https://docs.astral.sh/uv/).

![Terminal: revert-rate cuenta 67 reversiones en 6741 commits de requests, 1.0 %](docs/demo.gif)

## Instalación

```sh
git clone https://github.com/mateopinto56-go/git-quality-metrics.git && cd git-quality-metrics
export PATH="$PWD/bin:$PATH"
```

Python 3.8+ y git (2.31 o posterior para instalar el hook). El hook necesita `gitleaks` 8.20.0 o posterior (las anteriores no admiten `gitleaks git --staged`, la orden que usa este hook, así que el hook bloquea el commit y lo dice; si `gitleaks` no dice su número de versión, como al instalarlo con `go install`, el hook revisa además directamente las líneas preparadas; si falta `gitleaks`, avisa y deja pasar el commit, salvo con `GITLEAKS_HOOK_REQUIRED=1`).

## Ejemplo

```sh
revert-rate --days 14 ~/code/my-app ~/code/my-library
revert-rate --config examples/repos.example.json --max-rate 15
install-gitleaks-hook ~/code/my-app
install-gitleaks-hook --uninstall ~/code/my-app
```

`~/code/my-app` y `~/code/my-library` son marcadores de tus propios repositorios. Antes de usar `--config`, edita `examples/repos.example.json` (o una copia) y cambia los valores `/path/to/...` por rutas reales de repositorios; sin cambiarlo, los marca como no repositorios git y sale con `2`. Con `--max-rate 15` sale con `1` si algún repositorio pasa del 15 %, y con `2` si uno no se puede leer.

Salida de ejemplo:

```
| Repository | Commits (14 d) | Reverts | Rate | Previous 14 d |
| --- | --- | --- | --- | --- |
| my-app | 42 | 3 | 7.1 % | 2.5 % (1 of 40) |
```

En los últimos 14 días, 3 de 42 commits deshicieron trabajo previo; en los 14 días anteriores a esos, 1 de 40.

## Lo que cuenta `revert-rate`

- La proporción de commits que **deshacen trabajo previo**: revert, rollback, back out, undo y cuatro formas en español («revertir», «revierte», «deshace» y «vuelta atrás»).
- Cuenta por repositorio, en los últimos N días y en todas las ramas: `--days`, 7 por defecto; con `--days 36500` cuenta todo el historial. Cuenta lo que hay en tu clon: haz antes `git fetch`.
- Una tasa creciente es una señal barata de cambios apresurados o de baja calidad. La última columna es la misma cuenta en los N días anteriores, `previous` en el JSON. Compara un repositorio consigo mismo, no con otro: la forma en que un equipo une sus ramas y escribe sus asuntos cambia la tasa. Mira también las cantidades: con pocos commits, una sola reversión mueve mucho la tasa.
- Solo lectura; tabla markdown o JSON; `--max-rate` la convierte en una puerta de CI, y mira solo los últimos N días.
- En GitHub Actions pon `fetch-depth: 0` en `actions/checkout`, que por defecto trae un solo commit. Un clon superficial da un aviso, y sus días anteriores salen como `unknown` (`null` en el JSON). Un repositorio sin commits en la ventana pasa, con un aviso.
- Una ruta que no es un repositorio git legible aparece en la salida y sale con 2, con o sin `--max-rate`.
- Una carpeta de dentro de un repositorio mide ese repositorio entero y muestra un aviso.

## Lo que hace `install-gitleaks-hook`

- Instala un hook `pre-commit` que ejecuta [`gitleaks git --staged`](https://github.com/gitleaks/gitleaks) y bloquea el commit si gitleaks encuentra un posible secreto en lo preparado.
- Conserva el pre-commit existente y lo corre primero si es ejecutable. No se instala encima de otro hook si ya hay un archivo `pre-commit.chained`.
- Es idempotente, respeta `core.hooksPath` y se quita con `--uninstall`.
- Si `core.hooksPath` es una carpeta de fuera del repositorio, o una ruta absoluta en tu configuración global o de sistema de Git, no cambia nada y sale con 1: el hook se ejecutaría en todos los repositorios que usan esa carpeta.
- Una ruta relativa en esa configuración se acepta si no sale del repositorio, porque así cada repositorio tiene su propia carpeta.
- Añade `--shared` para instalarlo de todos modos en una carpeta compartida; `--uninstall` lo quita entonces para todos los repositorios que la usan.
- Con Husky 9 no cambia nada, sale con 1 y muestra la línea que hay que añadir a `.husky/pre-commit`; esa línea no comprueba la versión: usa gitleaks 8.20.0 o posterior.

## Límites

`revert-rate` lee solo el **asunto** de los commits; una reversión con un asunto sin relación no se cuenta. La palabra tiene que ir al principio o detrás de un prefijo como `fix(web):`, `ABC-12` o `Automated`, así que «Add an undo button» no cuenta (en la v0.3.0 sí), y «fix: undo button is too small» sí. Un nombre con guion, como en `fix(revert-rate):` o `undo-redo:`, no cuenta, pero la unión de una rama con la palabra `revert` en el nombre sí.

Una misma reversión puede contar más de una vez: la reversión y la unión de su rama son dos commits, y también lo son una reversión y su copia en otra rama. Una rama que se unió con squash y se borró se lleva sus commits, así que los días anteriores pueden mostrar menos commits de los que hubo. Usa `--pattern` para adaptar lo que cuenta.

El hook solo analiza lo preparado y se puede saltar con `git commit --no-verify`; ejecuta también `gitleaks` en CI.

## Pruebas

```sh
bash tests/run.sh
```

## Licencia

MIT, ver [LICENSE](LICENSE).

---

¿Lo quieres montado en tu equipo o negocio? → [Lo instalamos por ti](https://github.com/mateopinto56-go/agent-ops-toolkit/blob/main/docs/lo-instalamos.md?utm_source=github&utm_medium=readme&utm_campaign=git-quality-metrics)
