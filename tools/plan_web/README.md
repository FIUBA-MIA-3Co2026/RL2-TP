# Diagramas y página web del plan del robot

- `gen_svgs_v2.py`: genera los 11 diagramas de `plan_robot_img/` (revisión 3 del plan: cámara cenital, sin servo). Reutiliza los ayudantes de `gen_svgs.py`; el nombre del archivo quedó de la revisión 2.
- `gen_svgs_notebook.py`: genera los 2 diagramas de `plan_notebook_img/`, que usa `plan_notebook_entrenamiento.md`.
- `construir_artefacto.py` + `plantilla.html`: arman la página del artefacto a partir de `plan_robot_navegacion.md` (necesita `pandoc`). La plantilla incluye el simulador de juguete.

```
cd tools/plan_web
python3 gen_svgs_v2.py ../../plan_robot_img
python3 gen_svgs_notebook.py ../../plan_notebook_img
python3 construir_artefacto.py ../../plan_robot_navegacion.md ../../plan_robot_img /ruta/de/salida/plan_robot_navegacion.html
```

El md es la fuente. Si cambia, se regenera la página y se vuelve a publicar en el mismo artefacto.
