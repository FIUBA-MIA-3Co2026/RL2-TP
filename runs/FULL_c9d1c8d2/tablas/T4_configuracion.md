**T4 · Configuración**

| Parámetro | Valor |
| --- | --- |
| Versión y hash de la configuración | v0-borrador · `c9d1c8d25f2649f89c839a03d7f015c4aedc17e7e294dc379f8d8a34c46e8a2d` |
| Algoritmo | MaskablePPO (sb3-contrib), actor y crítico separados 64-64, tanh |
| Entornos × pasos por actualización | 1024 × 64 = 65,536 |
| Lote, pasadas | 8192, 4 |
| Tasa de aprendizaje | 0.0003 con caída lineal |
| γ, λ de GAE, recorte | 0.99, 0.95, 0.2 |
| Coeficientes de entropía y del crítico; norma máxima del gradiente | 0.005, 0.5; 0.5 |
| Pasos por corrida | 10,000,000 |
| Curriculum (millones de pasos por nivel) | 0.5, 1.0, 2.0, 3.0, 3.5 |
| Semillas | E1: [0, 1, 2, 3, 4]; resto: [0, 1, 2] |
| Semillas de validación y evaluación | 2001, 2002 |
| Banco de entrenamiento (sha256) | `e27a8d9e13fe79325a748fc600e0441b9a437276f20643c71956bff8d306338d` |
| Banco de validacion (sha256) | `cf9da85e75a260daa3fc00570e0de705ed9e5b8370c94346cca0a14fec805d5e` |
| Banco de evaluacion (sha256) | `9e1c43c176dfd57c0e8a597d56e83c253c7cc9f60f91d5ae903476e3f32633a2` |
